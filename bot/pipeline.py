"""The application workflow: receive -> acknowledge -> score -> decide -> notify."""
import json
import logging
import re
import threading
import uuid
from datetime import timedelta
from pathlib import Path

from . import mailer as templates
from .db import now
from .resume_parser import ALLOWED, MAX_BYTES, extract_text
from .scorer import ats_score

log = logging.getLogger("hiring-bot")
MAX_ATTEMPTS = 3
MAX_PER_EMAIL_PER_DAY = 3


class ApplicationError(ValueError):
    pass


def find_phone(text):
    for match in re.finditer(r"\+?\d[\d ()-]{8,16}\d", text):
        if 10 <= sum(c.isdigit() for c in match.group()) <= 13:
            return match.group().strip()
    return ""


class Pipeline:
    def __init__(self, cfg, db, mailer):
        self.cfg, self.db, self.mailer = cfg, db, mailer
        # One send at a time: the web request and the worker must not both mail.
        self.lock = threading.RLock()
        self.resume_dir = cfg["DATA_DIR"] / "resumes"
        self.resume_dir.mkdir(parents=True, exist_ok=True)

    # ---- step 1: receive ----
    def submit(self, job_id, name, email, filename, content, source, phone="", years=None):
        name = " ".join(name.split())[:100]
        email = email.strip().lower()
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED:
            raise ApplicationError("Resume must be a PDF, DOCX or TXT file.")
        if not content or len(content) > MAX_BYTES:
            raise ApplicationError("Resume must be between 1 byte and 5 MB.")
        if not self.db.one("SELECT 1 FROM jobs WHERE id=? AND active=1", job_id):
            raise ApplicationError("That job is not open.")
        if self.db.one("SELECT 1 FROM applications WHERE job_id=? AND email=?", job_id, email):
            raise ApplicationError("You have already applied for this role.")
        since = (now() - timedelta(days=1)).isoformat()
        count = self.db.one(
            "SELECT COUNT(*) FROM applications WHERE email=? AND created_at>?", email, since
        )[0]
        if count >= MAX_PER_EMAIL_PER_DAY:
            raise ApplicationError("Daily application limit reached for this email.")

        stored = f"{uuid.uuid4().hex}{ext}"
        (self.resume_dir / stored).write_bytes(content)
        created = now()
        decide_after = created + timedelta(minutes=self.cfg["DECISION_DELAY_MINUTES"])
        app_id = self.db.run(
            "INSERT INTO applications (job_id,name,email,phone,years,resume_file,resume_name,source,created_at,decide_after)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            job_id, name, email, phone.strip()[:25], years, stored, Path(filename).name[:120], source,
            created.isoformat(), decide_after.isoformat(),
        )
        self.analyse(app_id)
        self.send_ack(app_id)
        return app_id

    def get(self, app_id):
        return self.db.one(
            "SELECT a.*, j.title, j.level, j.min_years, j.required_skills, j.nice_skills FROM applications a"
            " JOIN jobs j ON j.id=a.job_id WHERE a.id=?",
            app_id,
        )

    # ---- step 2: acknowledge ----
    def send_ack(self, app_id):
        with self.lock:
            return self._send_ack(app_id)

    def _send_ack(self, app_id):
        a = self.get(app_id)
        if a["ack_sent"]:
            return True
        try:
            subject, body = templates.acknowledgement(self.cfg["COMPANY_NAME"], a["name"], a["title"])
            self.mailer.send(a["email"], subject, body)
        except Exception as exc:
            log.exception("Acknowledgement failed for application %s", app_id)
            self.db.run("UPDATE applications SET note=? WHERE id=?", f"Ack mail failed: {exc}", app_id)
            return False
        self.db.run("UPDATE applications SET ack_sent=1,"
            " note=CASE WHEN note LIKE 'Ack mail failed%' THEN '' ELSE note END WHERE id=?", app_id)
        return True

    # ---- step 3: score ----
    def analyse(self, app_id):
        a = self.get(app_id)
        try:
            text = extract_text(self.resume_dir / a["resume_file"])
        except Exception:
            log.exception("Could not read resume of application %s", app_id)
            text = ""
        if not a["phone"]:
            self.db.run("UPDATE applications SET phone=? WHERE id=?", find_phone(text), app_id)
        if len(text.strip()) < 30:
            # Scanned / broken files are never auto-rejected.
            self.db.run(
                "UPDATE applications SET status='needs_review', note=? WHERE id=?",
                "Could not read text from the resume. Please check it manually.", app_id,
            )
            return
        result = ats_score(text, a["required_skills"], a["nice_skills"], a["min_years"], a["years"])
        self.db.run(
            "UPDATE applications SET score=?, matched=?, missing=?, breakdown=? WHERE id=?",
            result["score"], ", ".join(result["matched"]), ", ".join(result["missing"]),
            json.dumps(result["breakdown"]), app_id,
        )

    # ---- step 4: decide ----
    def process_due(self):
        for row in self.db.all("SELECT id FROM applications WHERE ack_sent=0 AND status='needs_review'"):
            self.send_ack(row["id"])
        rows = self.db.all(
            "SELECT id FROM applications WHERE status IN ('received','shortlisting','rejecting')"
            " AND decide_after<=? AND attempts<?",
            now().isoformat(), MAX_ATTEMPTS,
        )
        for row in rows:
            self.decide(row["id"])
        return len(rows)

    def decide(self, app_id, force=None):
        """force = 'shortlist' | 'reject' for a manual decision."""
        with self.lock:
            return self._decide(app_id, force)

    def _decide(self, app_id, force):
        a = self.get(app_id)
        if a["status"] in ("shortlisted", "rejected"):
            return a["status"]
        if a["status"] == "shortlisting":
            action = "shortlist"  # finish a half-done send
        elif a["status"] == "rejecting":
            action = "reject"
        elif force:
            action = force
        elif a["status"] != "received" or a["score"] is None:
            return a["status"]
        else:
            skills_ok = a["score"] >= self.cfg["MATCH_THRESHOLD"]
            short_of_years = a["years"] is not None and a["years"] < a["min_years"]
            if skills_ok and a["min_years"] and a["years"] is None:
                return self._hold(a, "Skills match, but years of experience are unknown. Please check the resume.")
            if skills_ok and not short_of_years:
                action = "shortlist"
            elif self.cfg["REVIEW_REJECTIONS"]:
                return self._hold(a, "Does not meet the criteria. Waiting for your decision.")
            else:
                action = "reject"

        busy = "shortlisting" if action == "shortlist" else "rejecting"
        # Claim the row so the worker and a button click cannot both send.
        claimed = self.db.run(
            "UPDATE applications SET status=?, note='sending' WHERE id=? AND status=? AND note!='sending'",
            busy, app_id, a["status"],
        )
        if not claimed:
            return a["status"]
        if a["status"] not in ("shortlisting", "rejecting"):  # keep the reason on retries
            self.db.run("UPDATE applications SET reason=? WHERE id=?",
                        self.explain(a, action, manual=bool(force)), app_id)
        if not self.send_ack(app_id):
            return self._failed(app_id, "acknowledgement not sent yet")
        try:
            return self._shortlist(app_id) if action == "shortlist" else self._reject(app_id)
        except Exception as exc:
            log.exception("Sending failed for application %s", app_id)
            return self._failed(app_id, str(exc))

    def explain(self, a, action, manual=False):
        """Plain-language reason shown in the company portal."""
        lines = ["Selected." if action == "shortlist" else "Not selected."]
        if manual:
            lines.append("Decided manually by the company.")
        if a["score"] is None:
            lines.append("The resume text could not be scored.")
        else:
            lines.append(f'ATS score {a["score"]:g}% (pass mark {self.cfg["MATCH_THRESHOLD"]:g}%).')
            lines.append(f'Matched: {a["matched"] or "none"}.')
            lines.append(f'Missing: {a["missing"] or "none"}.')
        if a["min_years"]:
            have = "not stated" if a["years"] is None else f'{a["years"]:g}'
            lines.append(f'Experience: {have} years (role needs {a["min_years"]:g}).')
        return " ".join(lines)

    def _hold(self, a, why):
        self.db.run("UPDATE applications SET status='needs_review', note=?, reason=? WHERE id=?",
                    why, why, a["id"])
        return "needs_review"

    def _failed(self, app_id, reason):
        self.db.run(
            "UPDATE applications SET attempts=attempts+1, note=?, decide_after=? WHERE id=?",
            f"Send failed: {reason}", (now() + timedelta(minutes=5)).isoformat(), app_id,
        )
        return self.get(app_id)["status"]

    def _shortlist(self, app_id):
        a = self.get(app_id)
        if not a["manager_sent"]:
            manager = self.cfg["HIRING_MANAGER_EMAIL"]
            if not manager:
                raise RuntimeError("HIRING_MANAGER_EMAIL is not set")
            subject, body = templates.manager_forward(
                a["name"], a["email"], a["title"], a["score"] or 0, a["matched"], a["missing"]
            )
            self.mailer.send(
                manager, subject, body,
                attachment=self.resume_dir / a["resume_file"],
                attachment_name=a["resume_name"], auto=False,
            )
            self.db.run("UPDATE applications SET manager_sent=1 WHERE id=?", app_id)
        return self._notify(a, templates.shortlisted, "shortlisted")

    def _reject(self, app_id):
        return self._notify(self.get(app_id), templates.rejection, "rejected")

    def _notify(self, a, template, status):
        subject, body = template(self.cfg["COMPANY_NAME"], a["name"], a["title"])
        self.mailer.send(a["email"], subject, body)
        self.db.run(
            "UPDATE applications SET status=?, result_sent=1, note='' WHERE id=?", status, a["id"]
        )
        return status

    def delete(self, app_id):
        """Erase a candidate and the stored resume (for data deletion requests)."""
        with self.lock:
            a = self.get(app_id)
            if a:
                (self.resume_dir / a["resume_file"]).unlink(missing_ok=True)
                self.db.run("DELETE FROM applications WHERE id=?", app_id)

    def recover(self):
        """Release rows left mid-send if the app was stopped."""
        self.db.run("UPDATE applications SET note='' WHERE note='sending'")
