"""Builds and sends every outgoing mail."""
import mimetypes
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from email.utils import formataddr, make_msgid


class Mailer:
    def __init__(self, cfg):
        self.cfg = cfg

    def send(self, to, subject, body, attachment=None, attachment_name=None, auto=True):
        cfg = self.cfg
        sender = cfg["MAIL_ADDRESS"] or "bot@localhost"
        msg = EmailMessage()
        msg["From"] = formataddr((f'{cfg["COMPANY_NAME"]} Hiring Team', sender))
        msg["To"] = to
        msg["Subject"] = " ".join(subject.split())
        msg["Message-ID"] = make_msgid()
        if auto:
            msg["Auto-Submitted"] = "auto-replied"  # stops mail loops
        msg.set_content(body)
        if attachment:
            ctype = mimetypes.guess_type(attachment_name)[0] or "application/octet-stream"
            main, sub = ctype.split("/", 1)
            with open(attachment, "rb") as fh:
                msg.add_attachment(fh.read(), maintype=main, subtype=sub, filename=attachment_name)

        if cfg["DRY_RUN"]:
            outbox = cfg["DATA_DIR"] / "outbox"
            outbox.mkdir(parents=True, exist_ok=True)
            (outbox / f"{uuid.uuid4().hex}.eml").write_bytes(bytes(msg))
            return
        with smtplib.SMTP_SSL(
            cfg["SMTP_HOST"], cfg["SMTP_PORT"], context=ssl.create_default_context(), timeout=30
        ) as smtp:
            smtp.login(cfg["MAIL_ADDRESS"], cfg["MAIL_APP_PASSWORD"])
            smtp.send_message(msg)


def acknowledgement(company, name, title):
    return (
        f"Thank you for applying to {company} - {title}",
        f"""Dear {name},

Thank you for applying for the role of {title} at {company}.

We have received your application and resume. Our Hiring Team will review it,
and you will receive another email from us after some time.

Best regards,
Hiring Team, {company}
""",
    )


def shortlisted(company, name, title):
    return (
        f"Your application for {title} has been shortlisted",
        f"""Dear {name},

Good news! Your profile for the role of {title} has been shortlisted and
forwarded to our Hiring Manager. We will contact you about the next steps.

Best regards,
Hiring Team, {company}
""",
    )


def rejection(company, name, title):
    return (
        f"Update on your application for {title}",
        f"""Dear {name},

Thank you for your interest in the role of {title} at {company}.

We regret to inform you that your candidature has not been shortlisted for the
next stage of the selection process.

We wish you the very best in your job search.

Best regards,
Hiring Team, {company}
""",
    )


def manager_forward(name, email, title, score, matched, missing):
    return (
        f"Shortlisted candidate: {name} - {title} ({score:g}%)",
        f"""Hello,

A candidate has passed the resume screening.

Name    : {name}
Email   : {email}
Role    : {title}
ATS     : {score:g}%
Matched : {matched or "-"}
Missing : {missing or "-"}

The resume is attached. This is a keyword screen, so please verify the skills.
""",
    )
