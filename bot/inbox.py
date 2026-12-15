"""Reads job applications from the mailbox over IMAP.

It never deletes mail or marks it as read, ignores mail older than the first
run, and only acts on mail that names an open job and has a resume attached.
"""
import email
import imaplib
import logging
import re
import ssl
from datetime import datetime, timedelta
from email import policy
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

from .db import now
from .pipeline import ApplicationError
from .resume_parser import ALLOWED
from .scorer import has_term

log = logging.getLogger("hiring-bot")


def is_automated(msg, own_address):
    sender = parseaddr(msg.get("From", ""))[1].lower()
    if not sender or "@" not in sender or sender == own_address.lower():
        return True
    if re.match(r"(no-?reply|do-?not-?reply|mailer-daemon|postmaster)", sender):
        return True
    if str(msg.get("Auto-Submitted", "no")).lower() != "no":
        return True
    if str(msg.get("Precedence", "")).lower() in ("bulk", "junk", "list"):
        return True
    return bool(msg.get("List-Id") or msg.get("List-Unsubscribe"))


def find_job(msg, jobs):
    """The job title must appear in the subject or body."""
    body = msg.get_body(preferencelist=("plain",))
    text = f'{msg.get("Subject", "")}\n{body.get_content() if body else ""}'
    text = " ".join(text.split())
    for job in sorted(jobs, key=lambda j: len(j["title"]), reverse=True):
        if has_term(text, job["title"]):
            return job
    return None


def find_resume(msg):
    for part in msg.iter_attachments():
        name = part.get_filename() or ""
        if Path(name).suffix.lower() in ALLOWED:
            return name, part.get_payload(decode=True)
    return None


def handle_message(msg, pipeline, own_address):
    """Returns the new application id, or None if the mail was ignored."""
    if is_automated(msg, own_address):
        return None
    jobs = pipeline.db.all("SELECT * FROM jobs WHERE active=1")
    job, resume = find_job(msg, jobs), find_resume(msg)
    if not job or not resume:
        return None
    display, address = parseaddr(msg.get("From", ""))
    try:
        return pipeline.submit(
            job["id"], display or address.split("@")[0], address, resume[0], resume[1], "email"
        )
    except ApplicationError as exc:
        log.info("Ignored mail from %s: %s", address, exc)
        return None


def poll_inbox(cfg, pipeline):
    db = pipeline.db
    db.run("INSERT OR IGNORE INTO meta VALUES ('inbox_since', ?)", now().isoformat())
    since = datetime.fromisoformat(db.one("SELECT value FROM meta WHERE key='inbox_since'")[0])
    imap = imaplib.IMAP4_SSL(
        cfg["IMAP_HOST"], cfg["IMAP_PORT"], ssl_context=ssl.create_default_context(), timeout=30
    )
    try:
        imap.login(cfg["MAIL_ADDRESS"], cfg["MAIL_APP_PASSWORD"])
        imap.select("INBOX", readonly=True)
        # IMAP dates are day-only; one day of slack covers time zones.
        day = (since - timedelta(days=1)).strftime("%d-%b-%Y")
        _, data = imap.uid("search", None, "SINCE", day)
        for uid in data[0].split():
            _, head = imap.uid("fetch", uid, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID DATE)])")
            headers = email.message_from_bytes(head[0][1], policy=policy.default)
            message_id = str(headers.get("Message-ID") or f"uid-{uid.decode()}").strip()
            if db.one("SELECT 1 FROM processed_mail WHERE message_id=?", message_id):
                continue
            try:
                sent = parsedate_to_datetime(str(headers.get("Date")))
                if sent < since - timedelta(minutes=5):
                    continue
            except (TypeError, ValueError):
                continue
            _, full = imap.uid("fetch", uid, "(BODY.PEEK[])")
            msg = email.message_from_bytes(full[0][1], policy=policy.default)
            try:
                handle_message(msg, pipeline, cfg["MAIL_ADDRESS"])
            except Exception:
                log.exception("Could not process mail %s", message_id)
            db.run("INSERT OR IGNORE INTO processed_mail VALUES (?)", message_id)
    finally:
        try:
            imap.logout()
        except Exception:
            pass
