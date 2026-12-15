"""Asks for your settings and writes the .env file:  python setup_env.py
Secrets stay on this computer. Passwords are not shown while you type."""
import secrets
from getpass import getpass
from pathlib import Path

from werkzeug.security import generate_password_hash

ENV = Path(__file__).resolve().parent / ".env"


def ask(label, default="", secret=False, check=None, error="Invalid value."):
    while True:
        hint = f" [{default}]" if default else ""
        reader = getpass if secret else input
        value = reader(f"{label}{hint}: ").strip() or default
        if label.startswith("Manager password") and check(value):
            return value  # only its hash is stored
        if not set(value) & set("'\"#$") and (check is None or check(value)):
            return value
        print("  " + error + " Do not use quotes, # or $ (except in the manager password).")


def is_email(value):
    name, _, domain = value.partition("@")
    return bool(name) and "." in domain and " " not in value


def main():
    if ENV.exists() and input(".env already exists. Replace it? (y/N): ").lower() != "y":
        return
    values = {"COMPANY_NAME": ask("Company name", "Company")}
    print("\n-- Manager login --")
    values["COMPANY_EMAIL"] = ask("Manager login email", check=is_email, error="Enter an email address.").lower()
    while True:
        password = ask("Manager password (10+ characters)", secret=True,
                       check=lambda v: len(v) >= 10, error="Use at least 10 characters.")
        if password == getpass("Type it again: ").strip():
            break
        print("  Passwords do not match.")
    values["COMPANY_PASSWORD_HASH"] = generate_password_hash(password)

    print("\n-- Email --")
    live = input("Send real emails now? (y/N): ").strip().lower() == "y"
    values["DRY_RUN"] = "false" if live else "true"
    values["MAIL_ADDRESS"] = values["MAIL_APP_PASSWORD"] = ""
    values["INBOX_ENABLED"] = "false"
    if live:
        values["MAIL_ADDRESS"] = ask("Gmail / Workspace address", check=is_email, error="Enter an email address.")
        values["MAIL_APP_PASSWORD"] = ask(
            "16-character App Password", secret=True,
            check=lambda v: len(v.replace(" ", "")) == 16, error="It has 16 characters.").replace(" ", "")
        answer = input("Also accept applications sent to this inbox? (y/N): ").strip().lower()
        values["INBOX_ENABLED"] = "true" if answer == "y" else "false"
    values["HIRING_MANAGER_EMAIL"] = ask("Send shortlisted resumes to", values["COMPANY_EMAIL"],
                                         check=is_email, error="Enter an email address.")
    values["PRIVACY_EMAIL"] = ask("Email for privacy requests", values["HIRING_MANAGER_EMAIL"],
                                  check=is_email, error="Enter an email address.")

    print("\n-- Screening --")

    def number(value):
        return value.isdigit() and int(value) <= 100

    values["MATCH_THRESHOLD"] = ask("ATS pass mark", "75", check=number, error="0 to 100.")
    values["DECISION_DELAY_MINUTES"] = ask(
        "Minutes before the result email (0 = immediately)", "0", check=str.isdigit, error="Whole number.")
    answer = input("Approve every rejection yourself before it is sent? (y/N): ").strip().lower()
    values["REVIEW_REJECTIONS"] = "true" if answer == "y" else "false"
    values["SECRET_KEY"] = secrets.token_hex(32)

    ENV.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
    try:
        ENV.chmod(0o600)
    except OSError:
        pass
    print(f"\nSaved {ENV}. Next: " + ("python check_mail.py" if live else "python app.py"))


if __name__ == "__main__":
    main()
