# Verification

## Automated tests

Run from the repository root after installing `requirements.txt`:

```bash
python -m pytest --cov=careertrack --cov-report=term-missing --cov-report=xml --cov-fail-under=85
python -m ruff check careertrack tests migrations scripts wsgi.py gunicorn.conf.py
python -m ruff format --check careertrack tests migrations scripts wsgi.py gunicorn.conf.py
node --check careertrack/static/app.js
python -m pip check
```

On Windows without an activated environment, replace `python` with `.\.venv\Scripts\python.exe`. Node is optional for runtime and used only for the JavaScript syntax check.

Tests create and drop a separate database and use temporary upload directories. Flask-WTF CSRF is enabled; helpers retrieve and submit real tokens. Passwords and signing secrets are generated for tests. Login rate limiting is disabled in most test fixtures so tests do not throttle one another; its dedicated test enables it and checks the sixth login attempt returns 429.

Coverage includes registration validation and duplicates, password hashing, authentication/logout, profile/password changes, cross-session revocation, CSRF, CRUD, every status transition, search/filter/pagination/sort, JSON validation, XSS escaping, URL validation, unauthorized reads/mutations, cross-user applications/interviews/resumes/notifications/reports, real analytics, PDF parsing/type/size/encryption/page validation, download authorization, resume detachment, interview cascades and completion, reminders, CSV formula escaping, monthly reports, all authenticated page routes, migrations up/down/up, DB constraints, production configuration/cookies/headers, demo generation, and failed health checks.

The `TEST_DATABASE_URL` environment variable switches the main suite to a disposable PostgreSQL database. **The fixture creates/drops tables; never point it at real data.** The migration round-trip test still uses its own temporary SQLite database. GitHub Actions supplies PostgreSQL separately; the first remote run passed both SQLite and PostgreSQL jobs on the original published code. [View the successful run](https://github.com/pavanpeddisetti31-collab/careertrack/actions/runs/52108915587).

## Actual local results

The final expanded local run on Windows/Python 3.13.1 passed **91 tests in 128.13 seconds, with 96.95% backend statement coverage and no warnings**. An earlier run passed 85 tests with 92% coverage. Six migration deprecation warnings in that intermediate run led to updating the generated Alembic environment to use the current SQLAlchemy engine API. Database test engines are now explicitly disposed.

Defects found and corrected during verification:

- CSRF lifetime must be configured as seconds for the installed Flask-WTF/ItsDangerous combination; using a timedelta blocked valid submissions.
- Deferred application JavaScript could request analytics before the later Chart.js script executed. Chart.js now appears first in script order.
- The PDF delivery sandbox CSP must survive the generic security-header hook. The hook now preserves the stricter file-specific CSP.
- Closed mobile navigation was visually offscreen but still keyboard-accessible. It now also uses visibility hiding when closed.
- Tests must close streaming file responses before verifying physical deletion on Windows, where open files cannot be removed.
- Large parameterized test values need compact case IDs on Windows to avoid temporary path length failures.

## Browser and HTTP checks performed

The application ran through Waitress on loopback port 5002. `/health` returned 200 with `{"status":"ok"}`. Browser verification used fictional data only:

- Signed in to the demo workspace and reviewed light/dark dashboard layouts.
- Confirmed real weekly/monthly chart summaries and visible line/doughnut rendering.
- Searched Northstar and observed four matching opportunities.
- Changed an application from Saved to Applied using the board status menu; reloaded and confirmed it remained Applied.
- Created an application through the HTML form and confirmed its saved detail page and notes.
- Dragged that fictional card from Saved to Applied and confirmed its column and selected status changed after the server response.
- Opened the interview editor and checked local-time conversion.
- Checked a 390×844 mobile viewport, no horizontal document overflow, and mobile navigation.
- Captured actual screenshots in `screenshots/`; no browser console errors were reported in the inspected session.

The native drag path and keyboard/touch status-menu path were both exercised in the browser; the persistence endpoint is also covered for every status. PDF workflows are tested through HTTP; a manual browser PDF viewer and printer acceptance check are still advisable on the target browser. There is no automated WCAG audit, load test, or security penetration test in this delivery.

## Future browser regression cases

Create/edit/delete an application using its HTML forms; drag a card between columns; verify keyboard status changes; create and complete an interview; upload/view/download/delete a PDF; test error toasts after network failure; filter a report and print; open the mobile sidebar using only keyboard; exercise an expired session; and review visible focus/contrast with assistive technologies.
