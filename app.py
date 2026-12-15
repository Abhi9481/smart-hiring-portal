"""Web app: company site, careers portal and manager portal."""
import csv
import hmac
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from functools import wraps

from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash
from waitress import serve

from flask import (Flask, Response, abort, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)

from bot.db import Database
from bot.jobs_data import add_sample_jobs
from bot.mailer import Mailer
from bot.pipeline import ApplicationError, Pipeline
from bot.resume_parser import MAX_BYTES, extract_text
from bot.scorer import parse_skills
from bot.worker import start_worker
from config import BASE_DIR, load_config

EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
PHONE_RE = re.compile(r"^\+?[\d ()-]{7,20}$")


def create_app(**overrides):
    cfg = load_config(**overrides)
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=cfg["SECRET_KEY"],
        MAX_CONTENT_LENGTH=MAX_BYTES + 100_000,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=cfg["HTTPS"],
    )
    if cfg["HTTPS"]:  # behind one HTTPS reverse proxy
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    db = Database(cfg["DATA_DIR"] / "company.db")
    pipeline = Pipeline(cfg, db, Mailer(cfg))
    app.extensions["pipeline"] = pipeline
    app.extensions["cfg"] = cfg
    hits = {}

    def limited(key, limit, window=3600):
        recent = [t for t in hits.get(key, []) if t > time.time() - window]
        hits[key] = recent + [time.time()]
        return len(recent) >= limit

    def csrf_token():
        session.setdefault("csrf", secrets.token_hex(16))
        return session["csrf"]

    app.jinja_env.globals.update(csrf_token=csrf_token, company=cfg["COMPANY_NAME"], cfg=cfg)

    @app.after_request
    def secure_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
        )
        if session.get("admin"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.route("/health")
    def health():
        return "ok"

    @app.route("/privacy")
    def privacy():
        return render_template("privacy.html")

    @app.before_request
    def check_csrf():
        if request.method == "POST" and not hmac.compare_digest(
            request.form.get("csrf", "").encode(), session.get("csrf", "-").encode()
        ):
            abort(400, "Form expired. Reload the page and try again.")

    def admin(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("admin"):
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def open_jobs(level=None):
        sql = "SELECT * FROM jobs WHERE active=1"
        if level in ("fresher", "experienced"):
            return db.all(sql + " AND level=? ORDER BY title", level)
        return db.all(sql + " ORDER BY level DESC, title")

    # ---- public company website ----
    @app.route("/")
    def home():
        jobs = open_jobs()
        return render_template(
            "home.html",
            fresher=sum(j["level"] == "fresher" for j in jobs),
            experienced=sum(j["level"] == "experienced" for j in jobs),
        )

    @app.route("/careers")
    def careers():
        level = request.args.get("level", "")
        return render_template("careers.html", jobs=open_jobs(level), level=level)

    @app.route("/careers/<int:job_id>", methods=["GET", "POST"])
    def job(job_id):
        row = db.one("SELECT * FROM jobs WHERE id=? AND active=1", job_id) or abort(404)
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip()
            phone = request.form.get("phone", "").strip()
            years = request.form.get("years", type=float) if row["min_years"] else 0.0
            resume = request.files.get("resume")
            if request.form.get("website"):  # hidden field that only bots fill in
                abort(400)
            if not name or not EMAIL_RE.match(email) or not resume or not resume.filename:
                flash("Please enter your name, a valid email and attach a resume.", "error")
            elif not request.form.get("consent"):
                flash("Please accept the privacy notice to apply.", "error")
            elif not PHONE_RE.match(phone):
                flash("Please enter a valid phone number.", "error")
            elif years is None or not 0 <= years <= 50:
                flash("Please enter your years of experience (0 to 50).", "error")
            elif limited(f"apply:{request.remote_addr}", 10):
                flash("Too many applications from this network. Try again later.", "error")
            else:
                try:
                    pipeline.submit(job_id, name, email, resume.filename, resume.read(),
                                    "website", phone=phone, years=years)
                    return render_template("thanks.html", name=name, title=row["title"])
                except ApplicationError as exc:
                    flash(str(exc), "error")
        return render_template("job.html", job=row, skills=parse_skills(row["required_skills"]),
                               form=request.form)

    @app.errorhandler(413)
    def too_large(_):
        return render_template("message.html", title="File too large", text="Maximum resume size is 5 MB."), 413

    # ---- company (manager) portal ----
    @app.route("/company/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if limited(f"login:{request.remote_addr}", 10, 600):
                flash("Too many attempts. Wait 10 minutes.", "error")
            elif (cfg["COMPANY_PASSWORD_HASH"]
                  and hmac.compare_digest(email.encode(), cfg["COMPANY_EMAIL"].encode())
                  and check_password_hash(cfg["COMPANY_PASSWORD_HASH"], password)):
                session.clear()
                session["admin"] = True
                return redirect(url_for("dashboard"))
            else:
                flash("Wrong email or password.", "error")
        return render_template("login.html")

    @app.post("/company/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    @app.route("/company")
    @admin
    def dashboard():
        rows = db.all(
            "SELECT a.*, j.title, j.level FROM applications a JOIN jobs j ON j.id=a.job_id ORDER BY a.id DESC"
        )
        groups = {
            "all": ("All applied", None),
            "selected": ("Selected", ("shortlisted",)),
            "rejected": ("Rejected", ("rejected",)),
            "pending": ("In progress", ("received", "needs_review", "shortlisting", "rejecting")),
        }
        tabs = {k: (label, sum(not st or r["status"] in st for r in rows)) for k, (label, st) in groups.items()}
        tab = request.args.get("tab", "all")
        tab = tab if tab in groups else "all"
        level, job_id = request.args.get("level", ""), request.args.get("job", type=int)
        wanted = groups[tab][1]
        shown = [r for r in rows
                 if (not wanted or r["status"] in wanted)
                 and (not level or r["level"] == level)
                 and (not job_id or r["job_id"] == job_id)]
        return render_template("dashboard.html", rows=shown, tabs=tabs, tab=tab, level=level,
                               job_id=job_id, jobs=db.all("SELECT id, title FROM jobs ORDER BY title"))

    @app.route("/company/application/<int:app_id>", methods=["GET", "POST"])
    @admin
    def application(app_id):
        a = pipeline.get(app_id) or abort(404)
        if request.method == "POST":
            action = request.form.get("action")
            if action in ("shortlist", "reject"):
                db.run("UPDATE applications SET attempts=0 WHERE id=?", app_id)
                pipeline.decide(app_id, force=action)
            elif action == "auto":
                pipeline.decide(app_id)
            return redirect(url_for("application", app_id=app_id))
        try:
            text = extract_text(pipeline.resume_dir / a["resume_file"])[:6000]
        except Exception:
            text = ""
        return render_template("application.html", a=a, resume_text=text,
                               breakdown=json.loads(a["breakdown"] or "[]"))

    @app.post("/company/application/<int:app_id>/delete")
    @admin
    def delete_application(app_id):
        pipeline.delete(app_id)
        flash("Candidate and resume deleted.", "ok")
        return redirect(url_for("dashboard"))

    @app.route("/company/version")
    @admin
    def version():
        """The dashboard polls this and reloads when something changes."""
        rows = db.all("SELECT id, status FROM applications ORDER BY id")
        return Response(",".join(f'{r["id"]}:{r["status"]}' for r in rows), mimetype="text/plain")

    @app.route("/company/export.csv")
    @admin
    def export():
        def safe(value):  # stop spreadsheet formula injection
            text = "" if value is None else str(value)
            return "'" + text if text.startswith(("=", "+", "-", "@")) else text

        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Name", "Email", "Phone", "Job", "ATS score", "Status", "Reason", "Applied"])
        for r in db.all("SELECT a.*, j.title FROM applications a JOIN jobs j ON j.id=a.job_id ORDER BY a.id"):
            writer.writerow([safe(r[k]) for k in
                             ("name", "email", "phone", "title", "score", "status", "reason", "created_at")])
        return Response(buffer.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=candidates.csv"})

    @app.route("/company/application/<int:app_id>/resume")
    @admin
    def resume(app_id):
        a = pipeline.get(app_id) or abort(404)
        return send_from_directory(
            pipeline.resume_dir.resolve(), a["resume_file"],
            as_attachment=not a["resume_file"].endswith(".pdf"),  # PDFs open in the browser
            download_name=a["resume_name"],
        )

    @app.route("/company/jobs", methods=["GET", "POST"])
    @admin
    def jobs():
        if request.method == "POST":
            form = request.form
            job_id = form.get("id", type=int)
            title = " ".join(form.get("title", "").split())
            required = form.get("required_skills", "").replace("\r", "").strip()
            level = "experienced" if form.get("level") == "experienced" else "fresher"
            years = max(0.0, form.get("min_years", 0, type=float)) if level == "experienced" else 0.0
            values = (title, level, years, form.get("location", "").strip(),
                      form.get("description", "").strip(), required,
                      form.get("nice_skills", "").replace("\r", "").strip(),
                      1 if form.get("active") else 0)
            if not title or not parse_skills(required):
                flash("A job needs a title and at least one required skill.", "error")
            else:
                try:
                    if job_id:
                        db.run("UPDATE jobs SET title=?,level=?,min_years=?,location=?,description=?,"
                               "required_skills=?,nice_skills=?,active=? WHERE id=?", *values, job_id)
                    else:
                        db.run("INSERT INTO jobs (title,level,min_years,location,description,"
                               "required_skills,nice_skills,active) VALUES (?,?,?,?,?,?,?,?)", *values)
                    flash("Job saved.", "ok")
                except sqlite3.IntegrityError:
                    flash("A job with that title already exists.", "error")
            return redirect(url_for("jobs"))
        return render_template("jobs.html", jobs=db.all("SELECT * FROM jobs ORDER BY level DESC, title"))

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # A missing .env means nobody could log in, so say so clearly.
    if not (BASE_DIR / ".env").exists() and not os.getenv("COMPANY_PASSWORD_HASH"):
        raise SystemExit("No settings found. Run:  python setup_env.py")
    application = create_app()
    cfg = application.extensions["cfg"]
    add_sample_jobs(application.extensions["pipeline"].db)
    start_worker(cfg, application.extensions["pipeline"])
    mode = "TEST MODE (no real mail)" if cfg["DRY_RUN"] else "LIVE (real mail is sent)"
    url = f'http://127.0.0.1:{cfg["PORT"]}'
    print(f"\n  {cfg['COMPANY_NAME']} hiring portal - {mode}\n  Careers : {url}/careers\n  Company : {url}/company\n")
    serve(application, host=cfg["HOST"], port=cfg["PORT"], threads=8)
