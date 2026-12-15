"""Test your mail connection:  python check_mail.py"""
import imaplib
import smtplib
import ssl

from config import load_config

cfg = load_config()
if not cfg["MAIL_ADDRESS"] or not cfg["MAIL_APP_PASSWORD"]:
    raise SystemExit("Set MAIL_ADDRESS and MAIL_APP_PASSWORD in .env first.")

context = ssl.create_default_context()
try:
    with smtplib.SMTP_SSL(cfg["SMTP_HOST"], cfg["SMTP_PORT"], context=context, timeout=30) as smtp:
        smtp.login(cfg["MAIL_ADDRESS"], cfg["MAIL_APP_PASSWORD"])
    print("SMTP (sending): OK")
    imap = imaplib.IMAP4_SSL(cfg["IMAP_HOST"], cfg["IMAP_PORT"], ssl_context=context, timeout=30)
    imap.login(cfg["MAIL_ADDRESS"], cfg["MAIL_APP_PASSWORD"])
    imap.logout()
    print("IMAP (reading): OK")
except Exception as exc:
    raise SystemExit(f"Connection failed: {exc}")
