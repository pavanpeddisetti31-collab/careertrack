import csv
import io
from datetime import date

from flask import Blueprint, Response, abort, render_template, request
from flask_login import current_user, login_required

from .extensions import db
from .models import Interview, JobApplication, Resume, utcnow
from .services import analytics, application_query, owned, refresh_reminders

pages = Blueprint("pages", __name__)


@pages.before_request
@login_required
def require_login():
    refresh_reminders()


@pages.get("/")
def dashboard():
    recent = db.session.scalars(
        db.select(JobApplication)
        .where(JobApplication.user_id == current_user.id)
        .order_by(
            JobApplication.updated_at.desc(),
            JobApplication.application_date.desc(),
            JobApplication.id.desc(),
        )
        .limit(5)
    ).all()
    upcoming = db.session.scalars(
        db.select(Interview)
        .where(
            Interview.user_id == current_user.id,
            Interview.completed.is_(False),
            Interview.scheduled_at >= utcnow(),
        )
        .order_by(Interview.scheduled_at)
        .limit(3)
    ).all()
    return render_template(
        "dashboard.html",
        active="dashboard",
        title="Overview",
        stats=analytics(),
        recent=recent,
        upcoming=upcoming,
    )


@pages.get("/applications")
def applications():
    return render_template("applications.html", active="applications", title="Applications")


@pages.get("/applications/new")
def new_application():
    resumes = db.session.scalars(db.select(Resume).where(Resume.user_id == current_user.id)).all()
    return render_template(
        "application_form.html",
        active="applications",
        title="New application",
        item=None,
        resumes=resumes,
        today=date.today().isoformat(),
    )


@pages.get("/applications/<int:identifier>")
def application_detail(identifier):
    return render_template(
        "application_detail.html",
        active="applications",
        title="Application details",
        item=owned(JobApplication, identifier),
    )


@pages.get("/applications/<int:identifier>/edit")
def edit_application(identifier):
    resumes = db.session.scalars(db.select(Resume).where(Resume.user_id == current_user.id)).all()
    return render_template(
        "application_form.html",
        active="applications",
        title="Edit application",
        item=owned(JobApplication, identifier),
        resumes=resumes,
        today=date.today().isoformat(),
    )


@pages.get("/kanban")
def kanban():
    return render_template("kanban.html", active="kanban", title="Pipeline")


@pages.get("/interviews")
def interviews():
    applications = db.session.scalars(
        db.select(JobApplication)
        .where(JobApplication.user_id == current_user.id)
        .order_by(JobApplication.company)
    ).all()
    return render_template(
        "interviews.html", active="interviews", title="Interviews", applications=applications
    )


@pages.get("/resumes")
def resumes():
    return render_template("resumes.html", active="resumes", title="Resume library")


@pages.get("/activity")
def activity():
    return render_template("activity.html", active="activity", title="Activity history")


@pages.get("/notifications")
def notifications():
    return render_template("notifications.html", active="notifications", title="Your reminders")


@pages.get("/reports")
def reports():
    month = request.args.get("month", date.today().strftime("%Y-%m"))
    try:
        start = date.fromisoformat(month + "-01")
        end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    except (ValueError, TypeError):
        abort(422, description="Choose a valid month.")
    items = db.session.scalars(
        db.select(JobApplication)
        .where(
            JobApplication.user_id == current_user.id,
            JobApplication.application_date >= start,
            JobApplication.application_date < end,
        )
        .order_by(JobApplication.application_date.desc())
    ).all()
    submitted = len([item for item in items if item.status != "Saved"])
    offers = len([item for item in items if item.status == "Offer Received"])
    return render_template(
        "reports.html",
        active="reports",
        title="Reports & insights",
        items=items,
        month=month,
        submitted=submitted,
        offers=offers,
    )


def csv_safe(value):
    value = str(value) if value is not None else ""
    # Spreadsheet formula injection can occur after leading whitespace/control characters.
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@pages.get("/reports/export.csv")
def export_csv():
    fields = (
        "company",
        "job_title",
        "location",
        "work_mode",
        "expected_salary",
        "status",
        "application_date",
        "deadline",
        "application_url",
        "recruiter_contact",
        "description",
        "notes",
    )
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(fields)
    for item in db.session.scalars(application_query(request.args)).all():
        writer.writerow([csv_safe(getattr(item, field)) for field in fields])
    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=careertrack-applications.csv"},
    )
