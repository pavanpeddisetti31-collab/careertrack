import io
import uuid
from pathlib import Path

from flask import Blueprint, abort, current_app, jsonify, request, send_file
from flask_login import current_user, login_required
from pypdf import PdfReader
from sqlalchemy import func
from werkzeug.utils import secure_filename

from .extensions import db, limiter
from .models import ActivityLog, Interview, JobApplication, Notification, Resume
from .services import (
    analytics,
    application_data,
    application_query,
    body,
    integer,
    interview_data,
    log,
    owned,
    refresh_reminders,
)

api = Blueprint("api", __name__)


@api.before_request
@login_required
def require_login():
    pass


@api.get("/applications")
def applications():
    page = integer(request.args.get("page", 1), "page", 1, 1000000)
    per_page = integer(request.args.get("per_page", 12), "per_page", 1, 100)
    result = db.paginate(
        application_query(request.args), page=page, per_page=per_page, error_out=False
    )
    return jsonify(
        items=[item.to_dict() for item in result.items],
        total=result.total,
        page=page,
        pages=result.pages,
        per_page=per_page,
    )


@api.post("/applications")
def create_application():
    item = JobApplication(user_id=current_user.id, **application_data(body()))
    db.session.add(item)
    log("application.created", f"Added {item.job_title} at {item.company}.")
    db.session.commit()
    return jsonify(item.to_dict()), 201, {"Location": f"/api/applications/{item.id}"}


@api.get("/applications/<int:identifier>")
def get_application(identifier):
    return jsonify(owned(JobApplication, identifier).to_dict())


@api.patch("/applications/<int:identifier>")
def update_application(identifier):
    item = owned(JobApplication, identifier)
    values = application_data(body(), item)
    old_status = item.status
    for field, value in values.items():
        setattr(item, field, value)
    if item.status != old_status:
        log("application.status", f"{item.company}: {old_status} → {item.status}.")
    else:
        log("application.updated", f"Updated {item.job_title} at {item.company}.")
    db.session.commit()
    return jsonify(item.to_dict())


@api.delete("/applications/<int:identifier>")
def delete_application(identifier):
    item = owned(JobApplication, identifier)
    log("application.deleted", f"Deleted {item.job_title} at {item.company}.")
    db.session.delete(item)
    db.session.commit()
    return "", 204


@api.get("/analytics")
def get_analytics():
    return jsonify(analytics())


@api.get("/board")
def board():
    # The board includes every record; normal list pagination must not hide cards.
    items = db.session.scalars(
        db.select(JobApplication)
        .where(JobApplication.user_id == current_user.id)
        .order_by(JobApplication.updated_at.desc())
    ).all()
    return jsonify(items=[item.to_dict() for item in items])


@api.get("/interviews")
def interviews():
    items = db.session.scalars(
        db.select(Interview)
        .where(Interview.user_id == current_user.id)
        .order_by(Interview.scheduled_at)
    ).all()
    return jsonify(items=[item.to_dict() for item in items])


@api.post("/interviews")
def create_interview():
    item = Interview(user_id=current_user.id, **interview_data(body()))
    db.session.add(item)
    log("interview.created", f"Scheduled {item.title}.")
    db.session.commit()
    return jsonify(item.to_dict()), 201


@api.patch("/interviews/<int:identifier>")
def update_interview(identifier):
    item = owned(Interview, identifier)
    for field, value in interview_data(body(), item).items():
        setattr(item, field, value)
    log("interview.updated", f"Updated {item.title}.")
    db.session.commit()
    return jsonify(item.to_dict())


@api.delete("/interviews/<int:identifier>")
def delete_interview(identifier):
    item = owned(Interview, identifier)
    log("interview.deleted", f"Deleted {item.title}.")
    db.session.delete(item)
    db.session.commit()
    return "", 204


@api.get("/resumes")
def resumes():
    items = db.session.scalars(
        db.select(Resume)
        .where(Resume.user_id == current_user.id)
        .order_by(Resume.created_at.desc())
    ).all()
    return jsonify(items=[item.to_dict() for item in items])


@api.post("/resumes")
@limiter.limit("20 per hour")
def upload_resume():
    upload = request.files.get("file")
    if not upload or not upload.filename:
        abort(422, description="Choose a PDF resume.")
    name = secure_filename(upload.filename)[:180]
    if not name.lower().endswith(".pdf"):
        abort(422, description="Only PDF files are accepted.")
    content = upload.stream.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        abort(422, description="Resume must be 5 MB or smaller.")
    if not content.startswith(b"%PDF-"):
        abort(422, description="The file is not a valid PDF.")
    try:
        document = PdfReader(io.BytesIO(content), strict=True)
        if document.is_encrypted or not 1 <= len(document.pages) <= 100:
            raise ValueError
    except Exception:
        abort(422, description="Use a readable, unencrypted PDF with 1–100 pages.")
    count = db.session.scalar(
        db.select(func.count()).select_from(Resume).where(Resume.user_id == current_user.id)
    )
    if count >= 20:
        abort(422, description="You can store up to 20 resumes. Delete an older version first.")
    storage_name = uuid.uuid4().hex + ".pdf"
    path = Path(current_app.config["UPLOAD_FOLDER"]) / storage_name
    item = Resume(
        user_id=current_user.id, original_name=name, storage_name=storage_name, size=len(content)
    )
    try:
        path.write_bytes(content)
        db.session.add(item)
        log("resume.uploaded", f"Uploaded {name}.")
        db.session.commit()
    except Exception:
        db.session.rollback()
        path.unlink(missing_ok=True)
        raise
    return jsonify(item.to_dict()), 201


@api.get("/resumes/<int:identifier>/file")
def resume_file(identifier):
    item = owned(Resume, identifier)
    path = Path(current_app.config["UPLOAD_FOLDER"]) / item.storage_name
    if not path.is_file():
        abort(404, description="Resume file is missing. Please upload it again.")
    response = send_file(
        path,
        mimetype="application/pdf",
        as_attachment=request.args.get("download") == "1",
        download_name=item.original_name,
    )
    # Isolate the PDF viewer from the application's origin and any active PDF content.
    response.headers["Content-Security-Policy"] = (
        "sandbox; default-src 'none'; frame-ancestors 'none'"
    )
    return response


@api.delete("/resumes/<int:identifier>")
def delete_resume(identifier):
    item = owned(Resume, identifier)
    # Detach first: composite foreign keys must never be left dangling.
    db.session.execute(
        db.update(JobApplication)
        .where(JobApplication.user_id == current_user.id, JobApplication.resume_id == item.id)
        .values(resume_id=None)
    )
    path = Path(current_app.config["UPLOAD_FOLDER"]) / item.storage_name
    log("resume.deleted", f"Deleted {item.original_name}.")
    db.session.delete(item)
    db.session.commit()
    # Database commit first prevents a failed transaction from losing an accessible file.
    try:
        path.unlink(missing_ok=True)
    except OSError:
        current_app.logger.exception("Orphaned resume file requires cleanup: %s", path.name)
    return "", 204


@api.get("/activity")
def activity():
    page = integer(request.args.get("page", 1), "page", 1, 1000000)
    result = db.paginate(
        db.select(ActivityLog)
        .where(ActivityLog.user_id == current_user.id)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()),
        page=page,
        per_page=25,
        error_out=False,
    )
    return jsonify(
        items=[
            {
                "id": row.id,
                "action": row.action,
                "message": row.message,
                "created_at": row.created_at.isoformat() + "Z",
            }
            for row in result.items
        ],
        page=page,
        pages=result.pages,
        total=result.total,
    )


@api.get("/notifications")
def notifications():
    refresh_reminders()
    items = db.session.scalars(
        db.select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).all()
    return jsonify(
        items=[
            {
                "id": item.id,
                "message": item.message,
                "link": item.link,
                "read": item.read,
                "created_at": item.created_at.isoformat() + "Z",
            }
            for item in items
        ]
    )


@api.patch("/notifications/<int:identifier>")
def read_notification(identifier):
    item = owned(Notification, identifier)
    data = body()
    if set(data) != {"read"} or not isinstance(data["read"], bool):
        abort(422, description="Provide a boolean read field.")
    item.read = data["read"]
    db.session.commit()
    return jsonify(id=item.id, read=item.read)
