# Company Hiring Portal

A full-stack recruitment web app: careers website, manager dashboard, automatic
ATS resume scoring and applicant emails.

**Built by Abhishek T** · Python · Flask · SQLite · HTML · CSS · JavaScript

![Home page](docs/screenshots/home.png)

## Features

- Careers portal with 10 fresher and 10 experienced sample jobs
- Online applications with PDF, DOCX or TXT resumes
- ATS score out of 100 with matched and missing skills
- Thank-you, shortlisted and regret emails sent automatically
- Shortlisted resumes forwarded to the hiring manager
- Optional reading of applications from a Gmail inbox
- Manager dashboard: instant search, filters, job posting, CSV export, candidate deletion
- Live dashboard updates, 3D effects and animated transitions
- Hashed manager password, CSRF protection, upload limits and rate limiting

## Screenshots

| Careers portal | After applying |
|---|---|
| ![Careers](docs/screenshots/careers.png) | ![Thank you](docs/screenshots/thank-you.png) |

![Manager dashboard](docs/screenshots/manager.png)

## How it works

```
Apply -> Thank-you email -> Resume scored
                              |-- passes --> manager gets resume, candidate is told
                              |-- fails  --> regret email
```

ATS score: required skills 60, nice-to-have 15, experience 15, resume quality 10.
Jobs without nice-to-have skills give 75 to required skills. The default pass mark
is 75, and experienced roles also need the minimum years.

## Run it on your computer

You need [Python 3.10+](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads).

**1. Download**

```bash
git clone https://github.com/YOUR-USERNAME/company-hiring.git
cd company-hiring
```

**2. Install**

Windows (PowerShell):
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
If PowerShell blocks activation, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and try again.

Mac / Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**3. Configure**

```bash
python setup_env.py
```
Choose your own manager email and password. Answer `n` to "Send real emails now?"
to try the app without any email account. Mails are then saved in `data/outbox/`.

**4. Start**

```bash
python app.py
```

| Page | Address |
|---|---|
| Website | http://127.0.0.1:5000 |
| Careers portal | http://127.0.0.1:5000/careers |
| Manager dashboard | http://127.0.0.1:5000/company |

## Send real emails (optional)

1. Turn on 2-Step Verification for the Gmail account that will send mail.
2. Create an [App Password](https://myaccount.google.com/apppasswords).
3. Run `python setup_env.py` again and answer `y` to real emails.
4. Run `python check_mail.py`; both lines should say OK.
5. Start the app. Use a different email address when applying as a candidate.

Inbox applications must name the job title and attach a resume.

## Docker

```bash
python setup_env.py
docker build -t hiring .
docker run -d --env-file .env -v hiring-data:/app/data -p 127.0.0.1:5000:5000 hiring
```

For public hosting, add an HTTPS reverse proxy, set `HTTPS=true` and run one copy only.

## Tests

```bash
python -m pytest -q
```

## Project structure

```
app.py            web routes
config.py         settings
setup_env.py      creates .env
bot/              database, scoring, email, inbox, workflow
templates/        HTML pages
static/           CSS and JavaScript
tests/            automated tests
```

## Limitations

Scoring is keyword matching, so a person should review important decisions.
The app has one manager login and uses SQLite. It has not had a security audit.
`.env` and `data/` hold private information and are excluded from Git.
