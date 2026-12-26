# Database schema

The six domain tables use integer primary keys. Ownership is explicit with non-null `user_id` foreign keys. The separate `alembic_version` table tracks migrations. SQLite enables foreign-key enforcement on every connection; PostgreSQL enforces it natively.

```mermaid
erDiagram
    USERS ||--o{ JOB_APPLICATIONS : owns
    USERS ||--o{ RESUMES : uploads
    USERS ||--o{ INTERVIEWS : owns
    USERS ||--o{ ACTIVITY_LOGS : generates
    USERS ||--o{ NOTIFICATIONS : receives
    RESUMES o|--o{ JOB_APPLICATIONS : attached_to
    JOB_APPLICATIONS ||--o{ INTERVIEWS : schedules
```

| Table | Main columns | Rules / indexes |
| --- | --- | --- |
| `users` | id, email, name, headline, password_hash, session_id, created_at | Unique normalized email; unique revocable login session ID |
| `job_applications` | id, user_id, company, job_title, location, work_mode, expected_salary, description, application_url, application_date, deadline, recruiter_contact, status, notes, resume_id, created_at, updated_at | Required company/title/date; status and mode check constraints; composite `(user_id, status, application_date)` index; unique `(id,user_id)` |
| `interviews` | id, user_id, application_id, title, scheduled_at, duration_minutes, location, preparation_notes, completed, created_at | Composite application/owner FK; duration 5–480 minutes; `(user_id,scheduled_at)` index; application deletion cascades |
| `resumes` | id, user_id, original_name, storage_name, size, created_at | Unique UUID storage_name; indexed owner; unique `(id,user_id)`; binary content outside database |
| `activity_logs` | id, user_id, action, message, created_at | Indexed owner and created_at; survives individual application deletion |
| `notifications` | id, user_id, event_key, message, link, read, created_at | Indexed owner; unique `(user_id,event_key)` deduplicates reminders |

## Normalization and ownership

An application can have many interview rounds and one optional resume version. A resume may serve many applications. Interview dates belong to interviews rather than a duplicated application column; application details list the related dates.

Composite foreign keys enforce that `(resume_id,user_id)` references a resume with the same owner and `(application_id,user_id)` references an application with the same owner. This stops accidental cross-account associations even if a future endpoint forgets validation. Application records also have a direct owner foreign key. Application creation, editing, status changes, and deletion commit their activity logs atomically.

Users do not share records. Ownership-scoped queries are mandatory for reads, updates, deletion, reports, counts, interviews, notifications, and file download. Returning 404 for an unknown or foreign record avoids confirming that another person owns it.

Company and job title remain application snapshot fields. A separate global company table would add complexity and could incorrectly couple users’ private notes to shared organizations. Salary is display text because job seekers use different currencies and ranges; it is not used in numeric analytics. Statuses and modes are stable constrained values, not additional lookup tables.

## Dates and deletion

- `application_date`/`deadline`: date-only values with no timezone.
- Interview and event timestamps: UTC stored as timezone-naive database values by convention; API timestamps include `Z`.
- The browser converts interview times using the device timezone; named IANA timezone preferences are future work.
- Deleting an application deletes its interview rounds, retains audit entries, and does not delete its resume.
- Deleting a resume first detaches related applications in the same transaction, then removes the stored file after commit.
- Deleting a user through the ORM is not exposed in the product. A future account deletion flow must also remove physical PDF files and define retention rules.

## Migrations

```bash
flask --app wsgi db upgrade
flask --app wsgi db current
# After editing a model during development:
flask --app wsgi db migrate -m "describe the schema change"
# Review the generated Python before applying it.
flask --app wsgi db upgrade
```

The committed migration is `2d23716865d4`. Tests apply it, downgrade an empty test database to base, and apply it again. Never downgrade a real database casually: it deletes data. Back up production before migrations. Run migrations once as part of a controlled release before serving the new schema.

Use `DATABASE_URL=postgresql+psycopg://...` for PostgreSQL. `postgres://` and `postgresql://` prefixes are normalized automatically. Do not copy a SQLite database file into PostgreSQL; migrate the schema and use an explicit data import if needed. The current application has no cross-engine data import tool.
