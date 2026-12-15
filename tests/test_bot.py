import email
import io
import re
from email import policy
from email.message import EmailMessage

import pytest

from werkzeug.security import generate_password_hash

from app import create_app
from bot.inbox import handle_message
from bot.jobs_data import add_sample_jobs
from bot.scorer import ats_score, has_term, score_resume

STRONG = "Python Flask HTML CSS JavaScript SQL Git REST API Docker AWS React Linux developer"
WEAK = "Experienced sales executive with Excel, communication and teamwork skills."


def add_job(app, title, required, min_years=0):
    app.extensions["pipeline"].db.run(
        "INSERT INTO jobs (title,required_skills,nice_skills,level,min_years) VALUES (?,?,?,?,?)",
        title, required, "Docker", "experienced" if min_years else "fresher", min_years)


@pytest.fixture
def app(tmp_path):
    application = create_app(
        DATA_DIR=tmp_path, DRY_RUN=True, DECISION_DELAY_MINUTES=0, REVIEW_REJECTIONS=False,
        MATCH_THRESHOLD=75, HIRING_MANAGER_EMAIL="boss@example.com",
        MAIL_ADDRESS="hr@example.com", COMPANY_EMAIL="boss@example.com", COMPANY_PASSWORD_HASH=generate_password_hash("secret"), SECRET_KEY="test",
    )
    add_job(application, "Associate Full Stack Developer", "Python\nFlask\nHTML\nJavaScript\nSQL")
    add_job(application, "Senior Python Developer", "Python\nFlask\nSQL\nREST API\nGit", 4)
    return application


def outbox(app):
    folder = app.extensions["cfg"]["DATA_DIR"] / "outbox"
    return [email.message_from_bytes(f.read_bytes(), policy=policy.default) for f in folder.glob("*.eml")]


TITLE = "Associate Full Stack Developer"


def job_id(app, title=TITLE):
    return app.extensions["pipeline"].db.one("SELECT id FROM jobs WHERE title=?", title)[0]


def submit(app, text, who="cand@example.com", title=TITLE, years=0):
    return app.extensions["pipeline"].submit(
        job_id(app, title), "Cand", who, "cv.txt", text.encode(), "website", years=years)


def test_scoring():
    assert not has_term("JavaScript", "Java")
    assert has_term("I know C++.", "C++")
    assert score_resume("python sql", "Python\nSQL\nGit\nCSS")["score"] == 50
    assert score_resume("python sql git", "Python\nSQL\nGit\nCSS")["score"] == 75


def test_shortlisted_flow(app):
    app_id = submit(app, STRONG)
    pipeline = app.extensions["pipeline"]
    pipeline.process_due()
    pipeline.process_due()  # must not send twice
    assert pipeline.get(app_id)["status"] == "shortlisted"
    mails = outbox(app)
    assert sorted(m["To"] for m in mails) == ["boss@example.com", "cand@example.com", "cand@example.com"]
    boss = next(m for m in mails if m["To"] == "boss@example.com")
    assert [a.get_filename() for a in boss.iter_attachments()] == ["cv.txt"]


def test_rejected_flow(app):
    app_id = submit(app, WEAK)
    app.extensions["pipeline"].process_due()
    assert app.extensions["pipeline"].get(app_id)["status"] == "rejected"
    bodies = " ".join(m.get_content() for m in outbox(app))
    assert "We regret to inform you" in bodies
    assert all(m["To"] == "cand@example.com" for m in outbox(app))


def test_review_mode_and_unreadable_resume(app):
    pipeline = app.extensions["pipeline"]
    app.extensions["cfg"]["REVIEW_REJECTIONS"] = True
    low = submit(app, WEAK)
    blank = submit(app, "  ", "blank@example.com")
    pipeline.process_due()
    assert pipeline.get(low)["status"] == "needs_review"
    assert pipeline.get(blank)["status"] == "needs_review"
    assert len(outbox(app)) == 2  # acknowledgements only


def test_failed_send_is_retried_without_duplicates(app):
    pipeline = app.extensions["pipeline"]
    app_id = submit(app, STRONG)
    real = pipeline.mailer.send

    def flaky(to, *args, **kwargs):
        if to == "cand@example.com":
            raise OSError("network down")
        real(to, *args, **kwargs)

    pipeline.mailer.send = flaky
    pipeline.process_due()
    assert pipeline.get(app_id)["status"] == "shortlisting"
    pipeline.mailer.send = real
    pipeline.decide(app_id)
    assert pipeline.get(app_id)["status"] == "shortlisted"
    assert sum(m["To"] == "boss@example.com" for m in outbox(app)) == 1


def make_mail(subject, sender="Ravi <ravi@example.com>", resume=True, **headers):
    msg = EmailMessage()
    msg["From"], msg["Subject"] = sender, subject
    for key, value in headers.items():
        msg[key.replace("_", "-")] = value
    msg.set_content("Please find my resume.")
    if resume:
        msg.add_attachment(STRONG.encode(), maintype="application", subtype="octet-stream", filename="cv.txt")
    return email.message_from_bytes(bytes(msg), policy=policy.default)


def test_inbox_rules(app):
    pipeline = app.extensions["pipeline"]
    own = "hr@example.com"
    title = "Application for Associate Full Stack Developer"
    assert handle_message(make_mail("Lunch tomorrow?"), pipeline, own) is None
    assert handle_message(make_mail(title, resume=False), pipeline, own) is None
    assert handle_message(make_mail(title, sender="no-reply@jobs.com"), pipeline, own) is None
    assert handle_message(make_mail(title, Auto_Submitted="auto-replied"), pipeline, own) is None
    assert handle_message(make_mail(title), pipeline, own)
    assert handle_message(make_mail(title), pipeline, own) is None  # duplicate


def test_ats_breakdown():
    full = ats_score("a@b.com 9876543210 education experience projects skills python", "Python", "")
    assert full["score"] == 100
    assert ats_score("python", "Python", "", min_years=4, years=2)["breakdown"][1] == ("Experience", 7.5, 15)


def test_experience_rule(app):
    pipeline = app.extensions["pipeline"]
    skills = "Python Flask SQL PostgreSQL REST API Git Docker AWS developer"
    senior = dict(title="Senior Python Developer")
    ok = submit(app, skills, "a@example.com", years=5, **senior)
    junior = submit(app, skills, "b@example.com", years=1, **senior)
    unknown = submit(app, skills + " +91 98765 43210", "c@example.com", years=None, **senior)
    pipeline.process_due()
    assert pipeline.get(ok)["status"] == "shortlisted"
    assert "Selected." in pipeline.get(ok)["reason"]
    assert pipeline.get(junior)["status"] == "rejected"
    assert "1 years (role needs 4)" in pipeline.get(junior)["reason"]
    assert pipeline.get(unknown)["status"] == "needs_review"
    assert pipeline.get(unknown)["phone"] == "+91 98765 43210"


def token(client, url):
    return re.search(r'name="csrf" value="(\w+)"', client.get(url).text).group(1)


def test_sample_jobs_added_once(app):
    db = app.extensions["pipeline"].db
    add_sample_jobs(db)
    total = db.one("SELECT COUNT(*) FROM jobs")[0]
    db.run("DELETE FROM jobs WHERE title='AI ML Trainee'")
    add_sample_jobs(db)
    assert db.one("SELECT COUNT(*) FROM jobs")[0] == total - 1
    levels = dict(tuple(r) for r in db.all("SELECT level, COUNT(*) FROM jobs GROUP BY level"))
    assert levels["experienced"] >= 10 and levels["fresher"] >= 9


def test_website_and_company_portal(app):
    client = app.test_client()
    url = f"/careers/{job_id(app)}"
    assert client.get("/").status_code == 200
    assert client.get("/careers?level=fresher").text.count("View &amp; apply") == 1
    assert client.get("/company").status_code == 302
    assert client.post(url, data={}).status_code == 400  # no CSRF token
    res = client.post(url, data={
        "csrf": token(client, url), "name": "<script>x</script>", "email": "a@b.com",
        "phone": "+91 00000 00000", "consent": "on", "resume": (io.BytesIO(STRONG.encode()), "cv.txt"),
    })
    assert "Thank you" in res.text
    client.post("/company/login", data={"csrf": token(client, "/company/login"),
                                        "email": "boss@example.com", "password": "wrong"})
    assert client.get("/company").status_code == 302
    client.post("/company/login", data={"csrf": token(client, "/company/login"),
                                        "email": "boss@example.com", "password": "secret"})
    app.extensions["pipeline"].process_due()
    page = client.get("/company?tab=selected").text
    assert "<script>x" not in page and "a@b.com" in page and "ATS score" in page
    assert "a@b.com" not in client.get("/company?tab=rejected").text
    assert "Preview resume text" in client.get("/company/application/1").text
    assert client.get("/company/application/1/resume").status_code == 200
    assert client.get("/company/jobs").status_code == 200
    assert "a@b.com" in client.get("/company/export.csv").text
    assert client.get("/company/version").text.startswith("1:")
    csrf = token(client, "/company/jobs")
    client.post("/company/jobs", data={"csrf": csrf, "title": "Data Analyst", "level": "fresher",
                                       "required_skills": "SQL", "active": "on"})
    assert "Data Analyst" in client.get("/careers").text
    client.post("/company/application/1/delete", data={"csrf": csrf})
    assert "a@b.com" not in client.get("/company").text
    assert not list(app.extensions["pipeline"].resume_dir.iterdir())
