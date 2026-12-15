"""poll_inbox against a fake IMAP server."""
from email.utils import format_datetime
from datetime import timedelta

from bot import inbox
from bot.db import now
from test_bot import app, make_mail  # noqa: F401


def test_poll_reads_new_mail_once_and_skips_old(app, monkeypatch):  # noqa: F811
    old = make_mail("Application for Associate Full Stack Developer", sender="old@example.com")
    old["Date"], old["Message-ID"] = format_datetime(now() - timedelta(days=3)), "<old@x>"
    new = make_mail("Application for Associate Full Stack Developer")
    new["Date"], new["Message-ID"] = format_datetime(now()), "<new@x>"
    mails = {b"1": bytes(old), b"2": bytes(new)}

    class FakeIMAP:
        def __init__(self, *a, **k): pass
        def login(self, *a): pass
        def logout(self): pass
        def select(self, box, readonly):
            assert readonly
        def uid(self, cmd, *args):
            if cmd == "search":
                return "OK", [b"1 2"]
            return "OK", [(b"", mails[args[0]])]

    monkeypatch.setattr(inbox.imaplib, "IMAP4_SSL", FakeIMAP)
    pipeline = app.extensions["pipeline"]
    inbox.poll_inbox(app.extensions["cfg"], pipeline)
    inbox.poll_inbox(app.extensions["cfg"], pipeline)
    rows = pipeline.db.all("SELECT email FROM applications")
    assert [r["email"] for r in rows] == ["ravi@example.com"]
