# CareerTrack interview guide

## 1. Project overview

CareerTrack is a full-stack web application for managing a personal job search. A user can save opportunities, record applications, move them through a pipeline, prepare for interviews, keep resume versions, and review progress. Everything belongs to the signed-in account.

The frontend uses HTML, CSS, Bootstrap 5, Jinja templates, and Vanilla JavaScript. Flask handles HTTP requests. SQLAlchemy works with SQLite locally and PostgreSQL in production. Flask-Login manages authentication. Chart.js displays actual database aggregates. Alembic tracks schema changes, Pytest verifies behavior, and Render/Gunicorn configuration prepares the deployment.

## 2. The real-world problem

A job search often spreads across spreadsheets, bookmarks, email, calendar entries, and several resume files. People forget whether they applied, which resume they sent, when to follow up, or what an interview requires. CareerTrack gives that information one organized home.

The goal is useful coordination, not automated job submissions. It does not scrape job sites, send applications, claim that a user has been hired, or invent success statistics. The user owns and updates their records.

## 3. Explain it in 60 seconds

> I built CareerTrack to organize the entire job-search workflow. It uses Flask with an application factory and blueprints, SQLAlchemy models, and a Bootstrap/Vanilla JavaScript frontend. Users can manage applications through eight stages, schedule multiple interview rounds, attach private PDF resume versions, and review real analytics. Every database query is scoped to the signed-in user, and composite foreign keys prevent cross-user associations. I added CSRF protection, scrypt password hashing, session revocation, input validation, rate limiting, migrations, CSV protection, and automated tests. The final local suite passed 91 tests with 96.95% backend coverage. PostgreSQL CI passed after publication; I would still validate the Render deployment in staging before calling the hosted service production-ready.

Say this naturally. Be ready to demonstrate each claim rather than memorizing a script.

## 4. Architecture in beginner-friendly terms

A browser is the client. Flask is the server. The database stores structured information, while a private folder stores PDF bytes.

The browser requests a page. Flask verifies the session and renders an HTML template. JavaScript sends JSON requests for interactive actions such as changing a status. The API checks permission and input, updates SQLAlchemy models, and commits a transaction. A response tells the browser what actually saved.

An **application factory** is a function that builds a configured Flask app. It lets tests build an isolated instance with its own database. A **blueprint** groups related routes: authentication, pages, or API endpoints. A **service function** holds reusable validation/query logic so endpoints do not duplicate rules.

This is a modular monolith. One service is appropriate for a personal tracker and easier to operate than many services. Its internal boundaries make later changes manageable without introducing microservices prematurely.

## 5. Frontend explanation

Jinja templates render the sidebar, header, forms, initial dashboard numbers, and report tables. Shared macros render icons, status badges, and empty states. This avoids copying repeated markup into every page.

Bootstrap provides layout helpers, form styles, collapse controls, and toasts. Custom CSS adds CareerTrack’s violet color system, spacing, panels, mobile navigation, dark mode, and print styles. There is no React or frontend build pipeline.

Vanilla JavaScript uses `fetch()` for JSON APIs. A shared helper adds the session’s CSRF token and handles common errors. Every request that saves a change shows progress or disables its submit button. Errors are visible instead of silently failing.

Dynamic strings are escaped before insertion into HTML. The theme preference is stored locally; application data and passwords are not stored in browser localStorage. Charts have accessible labels, text summaries, and a status legend. Mobile users can change a Kanban status using a normal select menu without dragging.

## 6. Backend explanation

The factory reads environment variables, initializes extensions, and registers blueprints. Auth routes handle registration, login, logout, profile edits, and password changes. API routes handle resources and return JSON with appropriate HTTP codes. Page routes render Jinja and export reports.

Validation lives in `services.py`: required text, lengths, types, allowed statuses, modes, dates, timestamp timezones, URLs, integer IDs, and ownership. SQLAlchemy builds parameterized queries. It commits updates and their activity entries together.

Central error handling returns safe JSON for API failures or an HTML error page for page requests. Internal details are logged privately. A database exception triggers rollback so the connection is usable for the next request.

## 7. Database relationships

- A user has many applications, resumes, interview rounds, activity entries, and notifications.
- An application has many interviews and one optional resume version.
- A resume can be attached to multiple applications.
- An activity entry belongs to a user and remains after an application is deleted.
- A notification belongs to a user and has a unique event key within that account.

An interview is a separate table because one application may involve a screening call, assessment discussion, technical round, and final conversation. A single interview date on the application would lose this structure.

The database also enforces ownership links. An application’s `(resume_id,user_id)` must match a resume with that owner. An interview’s `(application_id,user_id)` must match an application with that owner. These are **composite foreign keys**: two columns together identify a valid relationship.

Indexes support common filters, such as owner/status/application date and owner/interview time. An index speeds suitable reads but uses storage and adds write overhead. I indexed common access patterns rather than every column.

## 8. REST API explanation

REST organizes actions around resources. `/api/applications` is a collection, while `/api/applications/42` is one record.

| Method | Meaning | CareerTrack example |
| --- | --- | --- |
| GET | Read without changing the resource | List owned applications |
| POST | Create | Add an application |
| PATCH | Change supplied fields | Move a card to Interview |
| DELETE | Remove | Delete an owned application |

Creation returns 201, a successful read/update returns 200, and deletion returns 204. Invalid input returns 422. A missing or foreign record returns 404. An unauthenticated API read returns 401. Rate limiting returns 429. Missing CSRF returns 400 before a mutation is allowed.

Search/filter/sort/page parameters are explicit and validated. The paginated response includes `items`, `total`, `page`, `pages`, and `per_page`, so the frontend can render correct pagination controls.

## 9. Authentication flow

1. Registration validates the name, normalized email, and password length.
2. Werkzeug creates a salted scrypt password hash. The original password is not stored.
3. Login verifies the supplied password against the hash. Unknown emails also perform expensive dummy verification to reduce obvious timing differences.
4. The session is cleared before issuing a new authenticated session.
5. Flask-Login stores a revocable user session identifier in Flask’s signed, HTTP-only cookie.
6. Protected requests load the user by that identifier and apply ownership checks.
7. Logout clears the session. A password change rotates the identifier, so cookies from other sessions no longer resolve to a user.

Session cookies are signed, not a place to store secret personal data. A strong environment secret prevents forgery. Production cookies are Secure and SameSite=Lax, with an 8-hour lifetime. No “remember me” credential is issued.

## 10. Security implementation

**Authentication versus authorization:** Authentication asks “Who are you?” Authorization asks “May you access this particular record?” A logged-in user still cannot access another person’s data. The `owned()` query includes both record ID and current user ID.

**CSRF:** A malicious website might try to submit a request using someone’s existing session cookie. Flask-WTF requires an additional token tied to the session. Forms use a hidden input, and JavaScript uses `X-CSRFToken`. SameSite cookies provide another layer but do not replace the token.

**SQL injection:** Input is passed as values through SQLAlchemy rather than string-concatenated SQL. Sort choices are selected from an allowlist. Search wildcards are escaped so a literal percent sign is treated as text.

**XSS:** Jinja autoescapes text. Dynamic JavaScript rendering escapes user strings. Application URLs permit only HTTP(S). The app does not accept rich HTML, and its CSP restricts scripts and styles to same-origin assets.

**Uploads:** A filename ending in `.pdf` alone proves nothing. The server checks size, signature, real parsing, encryption, and page count. It sanitizes the display filename, uses a UUID storage name, and checks ownership before view/download. The PDF response uses a sandbox policy. Malware scanning is future work, so I would not describe parsing as complete upload threat protection.

**Rate limiting and configuration:** Login attempts are limited. Local development uses memory; production requires a shared Redis store so separate workers share the limit. Secrets come from environment variables. Production requires trusted hosts and enables secure cookie settings and HSTS.

**CSV export:** Spreadsheet programs can evaluate cells beginning with formula characters. Formula-like values are prefixed with an apostrophe before export. This is different from SQL injection or HTML escaping: each output context needs its own protection.

## 11. How CRUD works

For creation, the server validates the request, assigns ownership from the session, creates the model, inserts an audit event, and commits. The client never supplies its own trusted `user_id`.

For reading, the server scopes the query to the signed-in user and applies search/filters/sort/pagination.

For updating, the server loads the owned record, merges supplied fields, validates the resulting record, records a status change or edit event, then commits. A Kanban movement is simply a PATCH with a new status.

For deletion, the server verifies ownership and deletes the application and its interview rounds. Resume files remain available for other applications. Deleting a resume detaches its associations before deleting the metadata, then removes the physical file after the transaction succeeds.

## 12. Technical decisions and tradeoffs

| Decision | Reason | Tradeoff |
| --- | --- | --- |
| Server-rendered pages + Vanilla JS | Small stack; fast setup; easy to explain/debug | Manual DOM/state handling grows with UI complexity |
| SQLAlchemy + migrations | Shared models and explicit schema history | ORM does not remove the need to understand SQL and indexes |
| SQLite locally, PostgreSQL production | Low local setup; managed relational database in deployment | Both engines must be tested; SQL behavior can differ |
| Files outside public/static | Every download remains authorized | Local storage complicates horizontal scaling |
| Session cookies | Straightforward same-origin browser authentication | CSRF protection and a shared signing secret are required |
| Composite owner foreign keys | Database guards private associations | More careful relationship configuration and migrations |
| Visit-triggered reminders | Useful MVP without a worker | No emails or alerts while the app is closed |
| Current-state analytics | Accurate, explainable counts from real records | Not a historical funnel or event-time snapshot |

## 13. Common interview questions and sample answers

### Why Flask?

Flask gives routing, request handling, templating, and extension support without a large imposed project structure. I used a factory and blueprints so a small framework still has clear boundaries.

### How do you stop one user opening another user’s application ID?

Every owned-resource query filters by the authenticated user ID as well as the record ID. A foreign ID returns 404. I test reads, edits, deletion, resume download, interview associations, reports, and notifications from a second account. Composite foreign keys add protection for associations.

### How is a status change made persistent?

The card sends PATCH with the desired status. The server validates it, updates the SQLAlchemy object, writes an audit entry, and commits. The board refreshes from the database; reloading the browser preserves the status. I verified both dragging and the menu path in the browser, plus all status values in tests.

### What is a database transaction?

A transaction groups changes that should succeed together. An application change and its activity record are committed together. If an error occurs, rollback prevents a half-finished operation. Filesystem actions cannot join a SQL transaction, so resume cleanup needs a separate failure policy.

### Why use migrations instead of create_all?

`create_all()` creates missing tables but does not reliably evolve existing schemas. Migrations record explicit changes and can be reviewed, applied in order, and tested. I committed the initial Alembic revision and tested an upgrade/downgrade/upgrade on a disposable database.

### Does an ORM automatically prevent every security issue?

No. Parameterized ORM queries help with SQL injection, but authorization, CSRF, XSS, file access, safe URLs, rate limits, and operational configuration require separate controls. A secure query can still return the wrong user’s data if its ownership filter is missing.

### Why hash passwords instead of encrypting them?

The app only needs to verify a candidate password, not recover the original. A salted, deliberately expensive password hash supports verification without storing a recoverable password. Werkzeug provides established hashing and checking functions.

### How are interview timezones handled?

The browser converts a locally entered time into an ISO timestamp with a timezone. The server normalizes it to UTC, and the browser converts UTC back for display. Date-only application/deadline fields stay as dates. A saved named timezone is a possible future improvement.

### What does success rate mean?

It is the number of applications currently at Offer Received divided by all applications currently beyond Saved. With no submissions, it is zero. This is a defined metric, not proof that the user accepted an offer. The interface explains the denominator.

### How would you scale it?

I would first measure slow queries, add appropriate database indexes and monitoring, paginate/virtualize large board and interview lists, move resumes to private object storage, and use background workers for reminders. Then I could add more stateless web instances sharing PostgreSQL, Redis, and storage. I would also prevent lost updates with version checks.

### What tests did you actually run?

The final local Pytest run passed 91 tests with 96.95% backend statement coverage on Windows/Python 3.13.1. I also ran Ruff lint/format checks, JavaScript syntax checks, dependency consistency checks, migrations, and a local HTTP health check. Browser review covered sign-in, charts, search, persistent board status changes, interview editing, themes, and mobile navigation. The published code also passed GitHub Actions SQLite and PostgreSQL jobs. The hosted Render deployment remains unverified.

### What would you improve before a large public launch?

Email verification and password recovery, malware scanning, storage quotas enforced under concurrency, private object storage, background notifications, operational monitoring, backups/restore drills, broader browser/accessibility tests, and concurrent-edit protection. I would validate PostgreSQL/Redis/Gunicorn in staging before production.

## 14. Challenges and solutions encountered

- Valid form submissions initially failed because the configured CSRF lifetime type was incompatible with the installed token serializer. Real token-based tests caught it; the configuration now uses seconds.
- The first browser run exposed a race between analytics loading and the Chart.js deferred script. Loading Chart.js earlier resolved the missing charts.
- A generic response header hook could replace the stricter PDF sandbox policy. It now preserves the PDF-specific policy.
- Windows prevents deleting an open streaming file. Tests now close their file responses before verifying removal, matching the WSGI server’s response lifecycle.
- Cross-user links require more than filtering a list page. Shared ownership checks and composite constraints protect direct endpoints and related records.
- A hidden-by-transform mobile sidebar remained keyboard-focusable. The closed mobile sidebar now also uses visibility hiding.

These are useful interview stories because they connect a concrete failure, the evidence that revealed it, and the change that fixed it.

## 15. Resume-ready project description

**CareerTrack — Smart Job Application Management System**

Built a full-stack Flask and SQLAlchemy application with a responsive Bootstrap/Vanilla JavaScript interface for tracking applications, persistent Kanban stages, interview scheduling, private PDF resume versions, and database-driven Chart.js analytics. Implemented session authentication, CSRF protection, ownership-scoped APIs, relational constraints, audit history, CSV/print reports, Alembic migrations, and a Pytest suite with 91 passing tests and 96.95% backend coverage; prepared PostgreSQL CI and Render deployment configuration.

Short resume bullet options:

- Developed ownership-scoped REST APIs and a normalized six-entity schema for applications, interviews, resumes, activity history, notifications, and users.
- Implemented persistent Kanban workflows, UTC interview scheduling, private PDF uploads, real analytics, and CSV/print reporting in a responsive Flask application.
- Validated authentication, CSRF, cross-user isolation, CRUD, uploads, migrations, and configuration with 91 passing Pytest tests and 96.95% backend coverage.

Do not describe this as a deployed service until you deploy and verify it. Do not claim active users, performance numbers, or business impact without evidence.

## 16. A practical demonstration order

Create a fictional demo account, show its overview, search an application, edit its details, move it on the pipeline, reload to demonstrate persistence, inspect an interview and its preparation notes, upload a fictional PDF, attach it to an application, export a filtered CSV, print a monthly report, and finish with the activity history and tests. Keep all real recruiter details and personal resumes out of the demo.

Before an interview, read `services.py`, `models.py`, one API handler, one ownership test, and the initial migration. Understand why each exists. If you cannot yet explain a feature, walk through its request from the browser to the database and back.
