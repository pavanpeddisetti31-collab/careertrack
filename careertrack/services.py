from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

from flask import abort, request
from flask_login import current_user
from sqlalchemy import func, or_

from .extensions import db
from .models import (
    STATUSES,
    WORK_MODES,
    ActivityLog,
    Interview,
    JobApplication,
    Notification,
    Resume,
    utcnow,
)


def owned(model, identifier):
    item = db.session.scalar(
        db.select(model).where(model.id == identifier, model.user_id == current_user.id)
    )
    if item is None:
        abort(404, description="Record not found.")
    return item


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, description="A JSON object is required.")
    return data


def string(data, field, max_length, required=False, default=""):
    value = data.get(field, default)
    if not isinstance(value, str):
        abort(422, description=f"{field} must be text.")
    value = value.strip()
    if (required and not value) or len(value) > max_length:
        abort(
            422,
            description=f"{field} is required and must be at most {max_length} characters."
            if required
            else f"{field} must be at most {max_length} characters.",
        )
    return value


def parse_date(value, field, required=False):
    if value in (None, "") and not required:
        return None
    try:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        abort(422, description=f"{field} must be a valid YYYY-MM-DD date.")


def integer(value, field, minimum=1, maximum=2147483647):
    try:
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError
        result = int(value)
        if not minimum <= result <= maximum:
            raise ValueError
        return result
    except (ValueError, TypeError):
        abort(422, description=f"{field} must be an integer between {minimum} and {maximum}.")


def application_data(data, existing=None):
    allowed = {
        "company",
        "job_title",
        "location",
        "work_mode",
        "expected_salary",
        "description",
        "application_url",
        "application_date",
        "deadline",
        "recruiter_contact",
        "status",
        "notes",
        "resume_id",
    }
    if set(data) - allowed:
        abort(
            422, description="Unknown application fields: " + ", ".join(sorted(set(data) - allowed))
        )
    merged = existing.to_dict() if existing else {}
    merged.update(data)
    values = {}
    for field, length in {
        "company": 120,
        "job_title": 160,
        "location": 120,
        "expected_salary": 80,
        "description": 15000,
        "application_url": 2048,
        "recruiter_contact": 254,
        "notes": 15000,
    }.items():
        values[field] = string(merged, field, length, required=field in ("company", "job_title"))
    values["status"] = string(merged, "status", 30, default="Saved")
    values["work_mode"] = string(merged, "work_mode", 20, default="On-site")
    if values["status"] not in STATUSES or values["work_mode"] not in WORK_MODES:
        abort(422, description="Choose a valid status and work mode.")
    url = values["application_url"]
    try:
        parts = urlsplit(url)
        valid_url = (
            parts.scheme in ("http", "https")
            and bool(parts.hostname)
            and not parts.username
            and not parts.password
        )
    except ValueError:
        valid_url = False
    if url and not valid_url:
        abort(
            422,
            description="Application URL must be an http:// or https:// URL without credentials.",
        )
    values["application_date"] = parse_date(
        merged.get("application_date"), "application_date", True
    )
    values["deadline"] = parse_date(merged.get("deadline"), "deadline")
    resume_id = merged.get("resume_id")
    values["resume_id"] = (
        None if resume_id in (None, "") else owned(Resume, integer(resume_id, "resume_id")).id
    )
    return values


def interview_data(data, existing=None):
    allowed = {
        "application_id",
        "title",
        "scheduled_at",
        "duration_minutes",
        "location",
        "preparation_notes",
        "completed",
    }
    if set(data) - allowed:
        abort(422, description="Unknown interview fields.")
    merged = existing.to_dict() if existing else {}
    merged.update(data)
    application = owned(JobApplication, integer(merged.get("application_id"), "application_id"))
    timestamp = merged.get("scheduled_at")
    try:
        if not isinstance(timestamp, str):
            raise ValueError
        scheduled = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if scheduled.tzinfo is None:
            raise ValueError
        scheduled = scheduled.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, TypeError, OverflowError):
        abort(422, description="scheduled_at must be an ISO 8601 timestamp with timezone.")
    completed = merged.get("completed", False)
    if not isinstance(completed, bool):
        abort(422, description="completed must be true or false.")
    return {
        "application_id": application.id,
        "title": string(merged, "title", 120, True),
        "scheduled_at": scheduled,
        "duration_minutes": integer(merged.get("duration_minutes", 60), "duration_minutes", 5, 480),
        "location": string(merged, "location", 500),
        "preparation_notes": string(merged, "preparation_notes", 15000),
        "completed": completed,
    }


def log(action, message):
    db.session.add(ActivityLog(user_id=current_user.id, action=action, message=message[:500]))


def application_query(args):
    query = db.select(JobApplication).where(JobApplication.user_id == current_user.id)
    search = args.get("q", "").strip()[:160]
    if search:
        query = query.where(
            or_(
                JobApplication.company.icontains(search, autoescape=True),
                JobApplication.job_title.icontains(search, autoescape=True),
            )
        )
    for field, choices in (("status", STATUSES), ("work_mode", WORK_MODES)):
        value = args.get(field)
        if value:
            if value not in choices:
                abort(422, description=f"Invalid {field} filter.")
            query = query.where(getattr(JobApplication, field) == value)
    if args.get("location"):
        query = query.where(
            JobApplication.location.icontains(args["location"][:120], autoescape=True)
        )
    for field, operator in (("from", "ge"), ("to", "le")):
        if args.get(field):
            bound = parse_date(args[field], field, True)
            column = JobApplication.application_date
            query = query.where(column >= bound if operator == "ge" else column <= bound)
    if args.get("from") and args.get("to") and args["from"] > args["to"]:
        abort(422, description="Start date must be before end date.")
    sorts = {
        "newest": JobApplication.application_date.desc(),
        "oldest": JobApplication.application_date.asc(),
        "company": JobApplication.company.asc(),
        "updated": JobApplication.updated_at.desc(),
    }
    if args.get("sort", "newest") not in sorts:
        abort(422, description="Invalid sort order.")
    return query.order_by(sorts[args.get("sort", "newest")], JobApplication.id.desc())


def analytics():
    # Aggregate in SQL; only the small set of trend buckets is assembled in Python.
    owner = JobApplication.user_id == current_user.id
    counts = dict(
        db.session.execute(
            db.select(JobApplication.status, func.count())
            .where(owner)
            .group_by(JobApplication.status)
        ).all()
    )
    total = sum(counts.values())
    submitted = total - counts.get("Saved", 0)
    now = utcnow()
    upcoming = db.session.scalar(
        db.select(func.count())
        .select_from(Interview)
        .where(
            Interview.user_id == current_user.id,
            Interview.completed.is_(False),
            Interview.scheduled_at >= now,
        )
    )
    today = date.today()
    week_start = today - timedelta(days=today.weekday(), weeks=7)
    month_start = (today.replace(day=1) - timedelta(days=150)).replace(day=1)
    dates = db.session.execute(
        db.select(JobApplication.application_date, func.count())
        .where(
            owner,
            JobApplication.status != "Saved",
            JobApplication.application_date >= min(week_start, month_start),
        )
        .group_by(JobApplication.application_date)
    ).all()
    weeks = [week_start + timedelta(weeks=i) for i in range(8)]
    months = []
    for offset in reversed(range(6)):
        index = today.year * 12 + today.month - 1 - offset
        months.append(date(index // 12, index % 12 + 1, 1))
    return {
        "total": total,
        "submitted": submitted,
        "shortlisted": counts.get("Shortlisted", 0),
        "upcoming_interviews": upcoming,
        "offers": counts.get("Offer Received", 0),
        "rejected": counts.get("Rejected", 0),
        "success_rate": round(counts.get("Offer Received", 0) / submitted * 100, 1)
        if submitted
        else 0,
        "status_distribution": {status: counts.get(status, 0) for status in STATUSES},
        "weekly": [
            {
                "label": w.strftime("%d %b"),
                "count": sum(n for d, n in dates if w <= d < w + timedelta(days=7)),
            }
            for w in weeks
        ],
        "monthly": [
            {
                "label": m.strftime("%b %Y"),
                "count": sum(n for d, n in dates if d.year == m.year and d.month == m.month),
            }
            for m in months
        ],
    }


def refresh_reminders():
    now = utcnow()
    events = []
    interviews = db.session.scalars(
        db.select(Interview).where(
            Interview.user_id == current_user.id,
            Interview.completed.is_(False),
            Interview.scheduled_at >= now,
            Interview.scheduled_at <= now + timedelta(hours=48),
        )
    ).all()
    for interview in interviews:
        events.append(
            (
                f"interview:{interview.id}:{interview.scheduled_at.isoformat()}",
                f"{interview.title} at {interview.application.company} is coming up within 48 hours.",
                "/interviews",
            )
        )
    jobs = db.session.scalars(
        db.select(JobApplication).where(
            JobApplication.user_id == current_user.id,
            JobApplication.status == "Saved",
            JobApplication.deadline >= now.date(),
            JobApplication.deadline <= (now + timedelta(days=3)).date(),
        )
    ).all()
    for job in jobs:
        events.append(
            (
                f"deadline:{job.id}:{job.deadline.isoformat()}",
                f"Application deadline for {job.job_title} at {job.company}: {job.deadline.isoformat()}.",
                f"/applications/{job.id}",
            )
        )
    existing = set(
        db.session.scalars(
            db.select(Notification.event_key).where(Notification.user_id == current_user.id)
        ).all()
    )
    added = False
    for key, message, link in events:
        if key not in existing:
            db.session.add(
                Notification(
                    user_id=current_user.id, event_key=key, message=message[:500], link=link
                )
            )
            existing.add(key)
            added = True
    if added:
        # Concurrent page loads may produce the same deduplicated reminder.
        from sqlalchemy.exc import IntegrityError

        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()


def reminder_count():
    return db.session.scalar(
        db.select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == current_user.id, Notification.read.is_(False))
    )
