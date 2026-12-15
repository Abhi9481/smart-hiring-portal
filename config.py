"""All settings, read from environment variables / .env."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def load_config(**overrides):
    cfg = {
        "DRY_RUN": _bool("DRY_RUN", True),
        "MAIL_ADDRESS": os.getenv("MAIL_ADDRESS", "").strip(),
        "MAIL_APP_PASSWORD": os.getenv("MAIL_APP_PASSWORD", "").replace(" ", ""),
        "HIRING_MANAGER_EMAIL": os.getenv("HIRING_MANAGER_EMAIL", "").strip(),
        "COMPANY_NAME": os.getenv("COMPANY_NAME", "Company"),
        "MATCH_THRESHOLD": float(os.getenv("MATCH_THRESHOLD", "75")),
        "DECISION_DELAY_MINUTES": float(os.getenv("DECISION_DELAY_MINUTES", "0")),
        "REVIEW_REJECTIONS": _bool("REVIEW_REJECTIONS", False),
        "INBOX_ENABLED": _bool("INBOX_ENABLED", False),
        "POLL_SECONDS": max(15, int(os.getenv("POLL_SECONDS", "30"))),
        "COMPANY_EMAIL": os.getenv("COMPANY_EMAIL", "").strip().lower(),
        "COMPANY_PASSWORD_HASH": os.getenv("COMPANY_PASSWORD_HASH", ""),
        "PRIVACY_EMAIL": os.getenv("PRIVACY_EMAIL", "").strip(),
        "HOST": os.getenv("HOST", "127.0.0.1"),
        "PORT": int(os.getenv("PORT", "5000")),
        "HTTPS": _bool("HTTPS", False),
        "SECRET_KEY": os.getenv("SECRET_KEY") or secrets.token_hex(32),
        "SMTP_HOST": os.getenv("SMTP_HOST", "smtp.gmail.com"),
        "SMTP_PORT": int(os.getenv("SMTP_PORT", "465")),
        "IMAP_HOST": os.getenv("IMAP_HOST", "imap.gmail.com"),
        "IMAP_PORT": int(os.getenv("IMAP_PORT", "993")),
        "DATA_DIR": Path(os.getenv("DATA_DIR", BASE_DIR / "data")),
    }
    cfg.update(overrides)
    cfg["DATA_DIR"] = Path(cfg["DATA_DIR"])
    return cfg
