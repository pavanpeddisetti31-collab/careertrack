# Architecture

CareerTrack is a modular monolith: one Flask service owns pages, JSON APIs, domain logic, and database access. This keeps deployment and debugging approachable while separating responsibilities in the code.

```mermaid
flowchart LR
    Browser[HTML + Bootstrap + Vanilla JS] -->|GET pages| Pages[Page and auth blueprints]
    Browser -->|fetch JSON + CSRF token| API[API blueprint]
    Pages --> Services[Validation / queries / analytics / reminders]
    API --> Services
    Services --> ORM[SQLAlchemy models]
    ORM --> DB[(SQLite or PostgreSQL)]
    API --> Files[Private PDF filesystem]
    Migrations[Alembic migrations] --> DB
```

## Application factory

`create_app()` loads environment configuration, checks production prerequisites, initializes reusable extension objects, registers blueprints and CLI commands, then installs centralized errors and security headers. Tests create independent app instances with temporary state. Importing a model never starts a server.

## Responsibilities

| Module | Responsibility |
| --- | --- |
| `auth.py` | HTML registration/login, profile, password verification and changes, logout |
| `views.py` | Protected Jinja pages, CSV export, monthly report selection |
| `api.py` | HTTP/JSON endpoints, transactions, protected file delivery |
| `services.py` | Type/length/date/URL validation, ownership queries, aggregation, reminders |
| `models.py` | Relational structure, constraints, password methods, safe serialization |
| `static/app.js` | Fetch helper, CSRF header, dialogs/toasts, forms, board, calendar, charts |
| `static/app.css` | Responsive design tokens, navigation, components, print styles, dark theme |
| `cli.py` | Fictional sample records without embedded credentials |

## Typical application update

1. The browser sends `PATCH /api/applications/42` with a JSON object and `X-CSRFToken`.
2. Flask-WTF validates the CSRF token. Flask-Login resolves the signed-in user using a revocable session identifier.
3. `owned()` searches for both the record ID and current user ID. A different user’s record returns 404.
4. The shared validator rejects invalid fields/types, unsafe URL schemes, invalid statuses, and foreign resumes.
5. The API updates the model and inserts an activity record in the same database transaction.
6. SQLAlchemy commits parameterized SQL. Constraints provide a second layer of protection.
7. JSON returns the saved record. The UI refreshes from the database and shows a toast. On failure, a specific error is shown and the UI reloads its authoritative state.

The CSV and report routes use the same ownership scope. Files have UUID storage names, live outside static assets, and require authorization on every view/download.

## Frontend approach

Jinja renders navigation, page structure, forms, and initial dashboard totals. JavaScript enhances interactions and requests fresh JSON data. Bootstrap supplies responsive controls and toasts; custom CSS supplies the visual system. Chart.js loads before the application script to prevent chart initialization races. Dynamic user content is escaped before inserting HTML, and server templates autoescape by default.

Theme preference is the only data stored in `localStorage`; credentials and application data are not stored there. Dates without times use ISO dates. Interviews use UTC timestamps in the API and database, converted to local time by the browser.

## Security and deployment boundary

- Session cookies are signed, HTTP-only, SameSite=Lax, and Secure in production; the absolute session lifetime is 8 hours.
- Passwords use Werkzeug scrypt hashes. Unknown-email login also performs expensive dummy verification. Login and registration are rate-limited.
- A password change rotates the login identifier, revoking earlier sessions. The current session is reissued.
- Mutations require CSRF. GET is read-only for domain records; page visits can generate deduplicated reminder inbox entries.
- CSP allows only same-origin scripts/styles/assets; inline scripts and arbitrary HTML are not accepted.
- Production requires PostgreSQL, a shared Redis limiter, a configured trusted-host list, and a strong signing secret.
- `TRUST_PROXY_COUNT=1` is for an ingress that overwrites/appends forwarding headers through exactly one trusted proxy. Keep it 0 for direct local connections.
- Gunicorn handles production HTTP behind Render TLS. Waitress runs the local Windows preview.

## Tradeoffs

A single private filesystem is simple but prevents horizontally scaling uploads across machines. Use private object storage before adding multiple replicas. Data uses last-write-wins updates; simultaneous editing is not versioned. Audit logs record an event description, not a full immutable forensic history. Browser verification was manual through the provided browser tool; the shipped test suite focuses on backend behavior. Operational monitoring, email delivery, backups and restores need configured production services.
