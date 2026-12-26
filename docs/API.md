# REST API

Base URL: `/api`. Responses are JSON except successful deletes (empty 204) and authenticated PDF file delivery. The API is same-origin and session-authenticated. It does not use API keys or JWTs and does not enable cross-origin requests.

## Authentication and CSRF

Register at `GET/POST /register` and sign in at `GET/POST /login` using HTML forms. Both require a valid CSRF token. All `/api` routes require a signed-in session. Logout is `POST /logout`, never GET.

Every POST, PATCH, or DELETE requires `X-CSRFToken`, copied from `<meta name="csrf-token">` on a page in the signed-in session. Send cookies with the request. A new login/password change replaces session state; reload the page to get its new token. Tokens and sessions expire after 8 hours.

Example from the application page context:

```javascript
const response = await fetch('/api/applications', {
  method: 'POST',
  credentials: 'same-origin',
  headers: {
    'Content-Type': 'application/json',
    'X-CSRFToken': document.querySelector('meta[name="csrf-token"]').content
  },
  body: JSON.stringify({
    company: 'Orbit Example',
    job_title: 'Software Engineer',
    application_date: '2026-12-26',
    status: 'Applied',
    work_mode: 'Hybrid',
    location: 'Hyderabad'
  })
});
const application = await response.json();
```

## Endpoints

| Method | Path | Behavior | Success |
| --- | --- | --- | --- |
| GET | `/applications` | Filtered, sorted, paginated list | 200 |
| POST | `/applications` | Create application | 201 + Location header |
| GET | `/applications/{id}` | Read owned application | 200 |
| PATCH | `/applications/{id}` | Partial update, including status | 200 |
| DELETE | `/applications/{id}` | Delete application and interview rounds | 204 |
| GET | `/analytics` | Current user’s aggregates and trend buckets | 200 |
| GET | `/board` | All owned applications for the board | 200 |
| GET | `/interviews` | All owned interview rounds, chronological | 200 |
| POST | `/interviews` | Create interview for owned application | 201 |
| PATCH | `/interviews/{id}` | Update schedule/notes/completion | 200 |
| DELETE | `/interviews/{id}` | Delete interview | 204 |
| GET | `/resumes` | Resume metadata; no filesystem paths | 200 |
| POST | `/resumes` | Multipart upload under `file` | 201 |
| GET | `/resumes/{id}/file` | Authorized inline PDF; `?download=1` downloads | 200 binary |
| DELETE | `/resumes/{id}` | Detach from applications and delete | 204 |
| GET | `/activity?page=1` | Audit entries, 25 per page | 200 |
| GET | `/notifications` | Generate due reminders, return latest 100 | 200 |
| PATCH | `/notifications/{id}` | Set `{"read": true}` or false | 200 |

Additional protected routes: `GET /reports/export.csv` accepts the application filters; `GET /reports?month=YYYY-MM` renders a printable summary. Public `GET /health` checks database connectivity and returns `{"status":"ok"}` (200) or `{"status":"unavailable"}` (503).

## Application representation

```json
{
  "id": 42,
  "company": "Orbit Example",
  "job_title": "Software Engineer",
  "location": "Hyderabad",
  "work_mode": "Hybrid",
  "expected_salary": "₹6–10 LPA",
  "description": "Build maintainable APIs and work with a product team.",
  "application_url": "https://example.test/careers",
  "application_date": "2026-12-26",
  "deadline": null,
  "recruiter_contact": "recruiter@example.test",
  "status": "Applied",
  "notes": "Follow up next week.",
  "resume_id": null,
  "created_at": "2026-12-26T10:00:00Z",
  "updated_at": "2026-12-26T10:00:00Z"
}
```

Required on create: `company` (1–120 characters), `job_title` (1–160), `application_date` (valid ISO date). Defaults: Saved status, On-site work mode, blank optional text, no deadline/resume.

Limits: location 120, salary 80, URL 2048, recruiter contact 254, notes/description 15,000 characters each. Text is trimmed at the edges. Only `http://` or `https://` application URLs with a hostname and no embedded credentials are accepted. No server-side URL fetching occurs.

`status`: Saved, Applied, Shortlisted, Assessment, Interview, Offer Received, Rejected, Withdrawn.

`work_mode`: Remote, Hybrid, On-site.

`resume_id`: owned integer ID or null. Dates: `YYYY-MM-DD`; `deadline` also permits null. Unknown fields are rejected. Never send `user_id`, `id`, or timestamps as write fields. PATCH uses the same validation after merging supplied fields into the current record.

## Searching and pagination

`GET /applications?q=python&status=Applied&location=Pune&work_mode=Hybrid&from=2026-12-01&to=2026-12-31&sort=newest&page=1&per_page=12`

| Parameter | Meaning |
| --- | --- |
| `q` | Case-insensitive company or job-title substring; SQL wildcard characters are literal |
| `status` | Exact status |
| `location` | Case-insensitive location substring |
| `work_mode` | Exact mode |
| `from`, `to` | Inclusive application-date bounds |
| `sort` | newest (default), oldest, company, updated |
| `page` | Positive integer; out-of-range pages return an empty list |
| `per_page` | 1–100; default 12 |

```json
{"items": [], "total": 0, "page": 1, "pages": 0, "per_page": 12}
```

CSV export applies all filters but exports the complete matching result, ignoring pagination. Cells with formula-like prefixes are escaped to reduce spreadsheet formula injection risk.

## Interview writes

```json
{
  "application_id": 42,
  "title": "Technical round",
  "scheduled_at": "2027-01-04T14:30:00+05:30",
  "duration_minutes": 60,
  "location": "Video call link or office address",
  "preparation_notes": "Review Python, SQL joins, and two project tradeoffs.",
  "completed": false
}
```

Required: owned application ID, nonblank title (up to 120), timezone-aware ISO timestamp. Duration: integer 5–480, default 60. Location: up to 500; preparation notes: up to 15,000. `completed` must be a JSON boolean. Timestamps are returned as UTC with `Z`. An application’s status is independent from the completion of any single round.

## Resume validation

Send `multipart/form-data` with one `file` field; let the browser set its boundary. The filename is sanitized and the storage name is random. The server checks extension, PDF signature, actual PDF parsing, encryption, page count (1–100), and size (up to 5 MB). The request body limit is 6 MB, including multipart overhead. A user can store at most 20 versions. Uploads are rate-limited to 20/hour. Viewing/downloading requires ownership each time and uses a sandbox CSP.

This is format validation, not malware scanning. Treat PDFs as untrusted. Deletion commits metadata/detachment first; if physical removal fails, an orphan-file cleanup message is logged for the operator.

## Analytics definitions

`total`, `submitted`, `shortlisted`, `upcoming_interviews`, `offers`, `rejected`, `success_rate`, `status_distribution`, `weekly`, `monthly`.

Submitted means status is not Saved. Upcoming interviews are incomplete rounds with a future timestamp. Offer success rate is offers/submitted, rounded to one decimal, or zero with no submissions. Weekly buckets cover eight Monday-based weeks; monthly buckets cover six calendar months. These are counts based on application dates and current statuses, not a funnel of historical status transitions.

## Errors

Errors return `{"error":"Human-readable explanation."}`. Do not depend on exact wording as an error code.

| Status | Meaning |
| --- | --- |
| 400 | Malformed/missing JSON object, missing/invalid/expired CSRF |
| 401 | Not authenticated (API GET requests; CSRF may reject a mutation first) |
| 404 | Missing record or record owned by someone else |
| 405 | Unsupported method |
| 413 | Request body exceeds 6 MB |
| 422 | Invalid fields, dates, statuses, uploads, or query parameters |
| 429 | Rate limit reached |
| 500 | Generic server failure; details logged privately |

The HTML frontend redirects unauthenticated page requests to sign-in, while APIs return JSON. Missing PDF files return 404 with a re-upload explanation.
