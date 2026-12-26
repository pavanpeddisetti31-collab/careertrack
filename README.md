# CareerTrack

**Smart Job Application Management System** — a private workspace that turns a scattered job search into a clear, manageable pipeline.

Built with **Flask, SQLAlchemy, Flask-Login, HTML5, CSS3, Bootstrap 5, Vanilla JavaScript, and Chart.js**. SQLite works locally; PostgreSQL and Gunicorn are configured for production. No frontend build tool or JavaScript framework is required.

![CareerTrack overview with fictional data](screenshots/dashboard-light.jpg)

## What you can do

- Register, sign in/out, update your profile, and change your password. Password changes revoke other sessions.
- Track company, title, location, work mode, salary expectations, job description, URL, dates, recruiter contact, status, notes, and the resume version used.
- Manage all eight stages: Saved, Applied, Shortlisted, Assessment, Interview, Offer Received, Rejected, Withdrawn.
- Search, filter by status/location/mode/date, sort, paginate, and export the filtered result to CSV.
- See database-driven totals, submitted/shortlisted/rejected counts, upcoming interviews, offers, success rate, weekly/monthly trends, and status distribution.
- Move Kanban cards with drag and drop or the keyboard/touch-friendly status menu. Changes save to the database.
- Schedule and edit multiple interviews per application, keep preparation notes, mark completion, and explore a calendar in your device’s timezone.
- Receive deduplicated in-app reminders for interviews within 48 hours and saved application deadlines within 3 days.
- Upload, view, download, attach, and delete private PDF resumes. Files are validated and never served from a public folder.
- Review audit history and printable monthly summaries. Switch between light and dark themes on desktop or mobile.

## Start locally

Use Python 3.13 (tested locally on 3.13.1), Git, and a terminal in the repository root. The folder can have any name; use **careertrack** for the GitHub repository.

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/init_env.py
.\.venv\Scripts\python.exe -m flask --app wsgi db upgrade
.\.venv\Scripts\python.exe -m flask --app wsgi run --host=127.0.0.1 --port=5000
```

If `py` is unavailable or the Windows Store `python` alias fails, use the full path to your installed Python for the first command. In the supplied workspace, `.venv` is already installed, `.env` is generated, and the local database has been migrated.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/init_env.py
flask --app wsgi db upgrade
flask --app wsgi run --host=127.0.0.1 --port=5000
```

Open [CareerTrack locally](http://127.0.0.1:5000), then register an account. The Flask development server is for local work. For a Windows WSGI server, use `.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:5000 wsgi:app`.

### Fictional demo data

```powershell
.\.venv\Scripts\python.exe -m flask --app wsgi seed-demo
# Equivalent: .\.venv\Scripts\python.exe scripts/seed_demo.py
```

The command creates `demo@example.test`, 28 fictional applications, and 3 interviews, then prints a random password once. Save it privately. It refuses to replace an existing account. Use `--email another@example.test` for another isolated demo workspace. You may supply a password using the private `DEMO_PASSWORD` environment variable. No passwords or data files belong in Git.

## Project structure

```text
careertrack/                 Flask package
  __init__.py               Factory, configuration, errors, security headers
  extensions.py             SQLAlchemy, login, CSRF, rate limiting, migrations
  models.py                 Six relational entities and serialization
  auth.py                   Registration, sessions, profile, password changes
  services.py               Validation, scoped queries, analytics, reminders
  api.py                    JSON APIs and protected PDF file delivery
  views.py                  Page routes, monthly reports, CSV export
  cli.py                    Fictional demo generator
  templates/                Jinja pages, shared shell, reusable macros
  static/                   CSS, vanilla JavaScript, local vendor assets
migrations/                 Alembic schema history
tests/                      Pytest auth, CRUD, security, workflow, operations tests
scripts/                    Safe environment setup and demo wrappers
docs/                       API, schema, architecture, testing, deployment
screenshots/                Actual browser captures using fictional records
.github/workflows/ci.yml     SQLite checks and PostgreSQL service tests
wsgi.py                     WSGI entry point
gunicorn.conf.py            Linux production server settings
render.yaml                 Reviewed/manual deployment template
INTERVIEW_GUIDE.md          Beginner-friendly technical walkthrough and Q&A
PROGRESS.md                 Decisions, verification results, remaining limitations
```

Local state lives in ignored `instance/` (SQLite database, upload files, optional logs). `.env`, `.venv`, test reports, and uploads are ignored. Bootstrap and Chart.js assets and their licenses are vendored locally, so runtime does not depend on a CDN.

## Verify the project

```powershell
.\.venv\Scripts\python.exe -m pytest --cov=careertrack --cov-report=term-missing --cov-fail-under=85
.\.venv\Scripts\python.exe -m ruff check careertrack tests migrations scripts wsgi.py gunicorn.conf.py
.\.venv\Scripts\python.exe -m ruff format --check careertrack tests migrations scripts wsgi.py gunicorn.conf.py
node --check careertrack/static/app.js
```

Tests use a separate temporary database and upload directory, with **CSRF enabled**. Never set `TEST_DATABASE_URL` to a database containing real data: the test fixture creates and drops its tables. See [testing and actual results](docs/TESTING.md).

## Engineering details

- [Architecture and request flow](docs/ARCHITECTURE.md)
- [Database schema and relationships](docs/DATABASE.md)
- [REST API contract and examples](docs/API.md)
- [Render deployment, secrets, storage, and operations](docs/DEPLOYMENT.md)
- [Interview guide and resume description](INTERVIEW_GUIDE.md)

Success rate means **current offers ÷ all applications currently beyond Saved**. Trends count applications currently beyond Saved, grouped by their application date. Monthly reports show **current statuses of applications dated within that month**, not historical snapshots. These definitions are visible in the product and avoid overstating progress.

## Publish to GitHub when you are ready

Local phase commits are prepared. No remote was created and nothing was pushed.

1. Review `git status`, `git log --oneline`, and `git ls-files`. Confirm no secrets, `.env`, database, resumes, logs, or personal screenshots are tracked.
2. Create an empty GitHub repository named `careertrack`. Do not initialize it with an extra README.
3. Run these commands yourself after approving publication:

```bash
git remote add origin https://github.com/YOUR_USERNAME/careertrack.git
git push -u origin main
```

GitHub Actions is configured but has not been run remotely. Add the repository description, screenshots, and topics such as `flask`, `python`, `sqlalchemy`, `job-tracker`, and `portfolio-project`. Use only fictional data for public demos.

## Deployment and practical limits

Render configuration is ready for review; no cloud resources have been created. Production startup requires a strong secret, PostgreSQL, a shared Redis rate-limit store, trusted hosts, HTTPS, and persistent upload storage. Render filesystems are ephemeral by default; the reference blueprint uses a persistent disk and a service plan that may cost money. Review [deployment instructions](docs/DEPLOYMENT.md) before applying it.

Email verification, password recovery, email/push reminders, object storage, antivirus scanning, optimistic concurrency, and account deletion are future work. Reminders refresh on visits; no worker runs while the app is closed. The board/interview API loads all of a user’s records, appropriate for a personal tracker but requiring pagination or virtualization at larger scale. Production PostgreSQL/Redis/Render integration has not been exercised locally; CI is prepared for PostgreSQL. See [progress and limitations](PROGRESS.md) for the latest verification scope.

## Resume-ready description

**CareerTrack — Full-Stack Job Application Management System:** Built a responsive Flask and SQLAlchemy application with secure session authentication, ownership-scoped REST APIs, persistent Kanban workflows, interview scheduling, private PDF resume management, database-driven analytics, CSV/print reports, migrations, Pytest coverage, GitHub Actions, and Render deployment configuration.

## Next improvements

Add verified email and password recovery, background reminders, S3-compatible private storage with malware scanning, PostgreSQL deployment monitoring, concurrent-edit protection, and broader automated browser/accessibility tests.

MIT licensed. Third-party assets retain their own licenses in `careertrack/static/vendor/`.
