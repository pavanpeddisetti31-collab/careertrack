# CareerTrack implementation progress

## Plan
1. Project setup: app factory, blueprints, environment configuration, dependencies.
2. Database/authentication: six relational models, migrations, login, profile, password changes.
3. Applications: ownership-scoped CRUD, validation, JSON API, search/filter/pagination.
4. Interface: responsive SaaS shell, dashboard, database-driven charts, themes.
5. Workflow: Kanban, interviews/calendar/reminders, protected PDF resumes, reports, history.
6. Verification: security review, automated tests, runtime smoke checks, fixes.
7. Delivery: portfolio documentation, sample generator, CI, Render configuration, local commits.

## Initial inspection
- Workspace is empty; no unrelated files or existing Git repository were found.
- Windows PowerShell and Git are available. The installed Python 3.13.1 executable was found directly; the `python`/`py` aliases are broken.
- Initial delivery created no remote or hosted resources. Subsequently, the user explicitly approved GitHub publication; see publication status below. No hosting resources have been provisioned.

## Technical decisions
- Flask factory + separate auth, API, and page blueprints; SQLAlchemy and Alembic migrations.
- JSON APIs share one validation/service layer with ownership checks.
- Local SQLite; production PostgreSQL with psycopg. User files stay outside public/static paths.
- In-app reminders are derived from upcoming interviews and deadlines when the user opens the app; no email delivery or scheduler dependency.
- Bootstrap 5.3.8 and Chart.js 4.5.1 are vendored locally with their licenses for a consistent CSP and offline UI assets.
- Password changes rotate a revocable login identifier, invalidating existing sessions elsewhere.
- API timestamps use UTC; interview forms/display use the device timezone. Application/deadline fields are date-only.
- The reference production configuration requires PostgreSQL, a shared Redis limiter, trusted hosts, HTTPS, and persistent private PDF storage.
- Application changes and activity entries share a transaction. File deletion occurs after metadata commits, with logged orphan cleanup if removal fails.
- Analytics/report definitions use current status and application date, not historical status snapshots.

## Completed
- Workspace inspection and implementation plan.
- Phase 1: Flask factory, environment config, local virtual environment, pinned dependencies, local Git initialization.
- Phase 2: six relational models, composite ownership constraints, generated Alembic migration applied to SQLite; registration/login/logout/profile/password-change implementation.
- Phase 3: ownership-scoped application REST API, shared validation, SQL search/filter/sort/pagination; analytics aggregates and audit events.
- Phase 4: responsive sidebar/header, forms/tables/detail pages, real dashboard cards and weekly/monthly/status charts, themes, accessible labels/focus, loading/error/empty states, toasts and confirmation dialog.
- Phase 5: drag-and-drop Kanban with touch/keyboard status menus, interview CRUD/calendar/preparation/completion, visit-triggered reminders, private PDF upload/view/download/delete/association, filtered CSV, printable monthly reports, activity history.
- Phase 6: security review, CSRF-enabled tests, ownership/database constraints, validation, upload bounds, secure headers/cookies, login throttling and production config checks; bugs found were corrected and the expanded suite passed.
- Phase 7: README, MIT license, API/schema/architecture/testing/deployment docs, beginner interview guide, safe environment/sample scripts, screenshots, GitHub Actions SQLite/PostgreSQL configuration, Gunicorn/Render configuration, and local phase commits.

## Pending external actions (not blockers to local use)
- Hosted resource provisioning still requires user approval. GitHub publication was approved and completed.
- GitHub Actions SQLite/PostgreSQL checks both passed after publication; hosted deployment acceptance remains pending.
- Provision approved PostgreSQL/Redis/storage in staging, verify migrations and workflow acceptance on Render, and perform backup/restore checks before a public launch.

## Test results
- `flask db init`, `flask db migrate`, and `flask db upgrade` completed successfully against local SQLite.
- Final expanded Pytest run: **91 passed in 128.13 seconds; 96.95% backend statement coverage; no warnings**. The configured coverage floor is 85%.
- Intermediate run: 85 passed, 92% coverage; migration warnings led to updating the Alembic engine access and disposing test engines explicitly.
- Ruff lint: passed. Ruff format check: 21 Python files already formatted. JavaScript `node --check`: passed. `pip check`: no broken requirements.
- `flask db check`: no new upgrade operations. `flask db current`: `2d23716865d4 (head)`.
- Migration upgrade/downgrade/upgrade executed on a disposable SQLite database in tests.
- Actual Waitress HTTP `/health`: 200 with `{"status":"ok"}` on loopback port 5002.
- Browser: sign-in, weekly/monthly charts, light/dark themes, search with four matching records, persisted status-menu change after reload, native drag Saved→Applied, application form save/detail, interview editor/local time, 390×844 layout without horizontal document overflow, and mobile navigation verified.
- Browser console: no errors in the inspected session. Actual fictional-data screenshots saved in `screenshots/`.
- Sample generator CLI exercised by automated tests; repeated execution correctly refuses to overwrite the existing demo account.

## Bugs found and fixed
- CSRF lifetime used an incompatible timedelta; changed to seconds.
- Chart initialization could race ahead of Chart.js execution; fixed script ordering.
- Generic security headers could replace the PDF-specific sandbox policy; preserve stricter existing CSP.
- Mobile sidebar hidden only by transform remained focusable; add visibility hiding when closed.
- Windows upload deletion tests held streaming responses open; explicitly close them before deletion.
- Large parametrized payload IDs exceeded Windows path limits; use compact case names.
- Added proxy configuration and the Redis adapter needed for shared production throttling.

## Known limitations
- Production deployment and PostgreSQL integration require external infrastructure; neither will be claimed as verified without running it.
- System `python`/`py` aliases are broken; use the project `.venv/Scripts/python.exe`. Runtime found at the existing Python313 installation.
- No email verification, password recovery, email/push notifications, or background reminder worker. Reminder inbox entries can remain as history after the source event changes/deletes.
- PDF format validation is implemented; malware scanning and isolated document processing are not. The 20-version limit can be exceeded by simultaneous uploads because quota checks are not serialized.
- Uploads use a single filesystem; implement private object storage before horizontal scaling. Operators must manage disk backups and orphan cleanup.
- Kanban/interview list endpoints load all owned records; large accounts need pagination/virtualization. Updates use last-write-wins without conflict detection.
- Backend tests and targeted browser review are complete; no load test, formal accessibility audit, automated browser regression suite, external penetration test, printer check, or hosted acceptance was performed.
- A current snapshot report is not a historical event-time funnel. Audit descriptions are useful history, not a tamper-proof compliance log.

## Local handoff
- Running preview: `http://127.0.0.1:5002` (hidden background Waitress process started during verification).
- `.env`, local database, demo credentials, logs, `.venv`, and uploaded content are excluded from Git. Register your own account or generate a new isolated demo account using `seed-demo --email another@example.test`.
- Commits follow setup, schema/auth, API, frontend, workflow, verification, and documentation/deployment phases. `origin` now points to the approved public GitHub repository.

## GitHub publication
- User explicitly authorized publication on 2026-12-27.
- Public repository: https://github.com/pavanpeddisetti31-collab/careertrack
- Seven original phase commits pushed to `main`; remote head verified against local commit `f0ccea658ab394a171c900d587b48b9bbed9a6b8`.
- Pre-publication history scan checked every reachable blob for ignored data paths, the actual local signing secret, GitHub token patterns, and private-key markers: passed.
- No `.env`, local database, uploaded resumes, logs, virtual environment, or local credential was published.
- Remote CI completed successfully for both SQLite and PostgreSQL on the original published code (f0ccea6): https://github.com/pavanpeddisetti31-collab/careertrack/actions/runs/52108915587. Documentation-only follow-ups use [skip ci]. Publication does not deploy the application or provision paid services.
