import uuid
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

STATUSES = (
    "Saved",
    "Applied",
    "Shortlisted",
    "Assessment",
    "Interview",
    "Offer Received",
    "Rejected",
    "Withdrawn",
)
WORK_MODES = ("Remote", "Hybrid", "On-site")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    headline = db.Column(db.String(160), nullable=False, default="")
    password_hash = db.Column(db.String(255), nullable=False)
    session_id = db.Column(
        db.String(36), unique=True, nullable=False, default=lambda: str(uuid.uuid4())
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    applications = db.relationship(
        "JobApplication", back_populates="user", cascade="all, delete-orphan"
    )
    resumes = db.relationship("Resume", back_populates="user", cascade="all, delete-orphan")
    interviews = db.relationship(
        "Interview",
        back_populates="user",
        cascade="all, delete-orphan",
        overlaps="interviews,application",
    )
    activities = db.relationship("ActivityLog", back_populates="user", cascade="all, delete-orphan")
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan"
    )

    def get_id(self):
        return self.session_id

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method="scrypt")

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Resume(db.Model):
    __tablename__ = "resumes"
    __table_args__ = (db.UniqueConstraint("id", "user_id"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_name = db.Column(db.String(180), nullable=False)
    storage_name = db.Column(db.String(64), nullable=False, unique=True)
    size = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    user = db.relationship("User", back_populates="resumes")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.original_name,
            "size": self.size,
            "created_at": self.created_at.isoformat() + "Z",
        }


class JobApplication(db.Model):
    __tablename__ = "job_applications"
    __table_args__ = (
        db.UniqueConstraint("id", "user_id"),
        db.ForeignKeyConstraint(["resume_id", "user_id"], ["resumes.id", "resumes.user_id"]),
        db.CheckConstraint(
            "status IN ('Saved','Applied','Shortlisted','Assessment','Interview','Offer Received','Rejected','Withdrawn')",
            name="valid_status",
        ),
        db.CheckConstraint("work_mode IN ('Remote','Hybrid','On-site')", name="valid_work_mode"),
        db.Index("ix_app_owner_status_date", "user_id", "status", "application_date"),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    company = db.Column(db.String(120), nullable=False)
    job_title = db.Column(db.String(160), nullable=False)
    location = db.Column(db.String(120), nullable=False, default="")
    work_mode = db.Column(db.String(20), nullable=False, default="On-site")
    expected_salary = db.Column(db.String(80), nullable=False, default="")
    description = db.Column(db.Text, nullable=False, default="")
    application_url = db.Column(db.String(2048), nullable=False, default="")
    application_date = db.Column(db.Date, nullable=False)
    deadline = db.Column(db.Date)
    recruiter_contact = db.Column(db.String(254), nullable=False, default="")
    status = db.Column(db.String(30), nullable=False, default="Saved")
    notes = db.Column(db.Text, nullable=False, default="")
    resume_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    user = db.relationship("User", back_populates="applications", foreign_keys=[user_id])
    resume = db.relationship(
        "Resume", foreign_keys=[resume_id, user_id], overlaps="applications,user"
    )
    interviews = db.relationship(
        "Interview",
        back_populates="application",
        cascade="all, delete-orphan",
        overlaps="interviews,user",
    )

    def to_dict(self):
        result = {
            field: getattr(self, field)
            for field in (
                "id",
                "company",
                "job_title",
                "location",
                "work_mode",
                "expected_salary",
                "description",
                "application_url",
                "recruiter_contact",
                "status",
                "notes",
                "resume_id",
            )
        }
        result.update(
            application_date=self.application_date.isoformat(),
            deadline=self.deadline.isoformat() if self.deadline else None,
            created_at=self.created_at.isoformat() + "Z",
            updated_at=self.updated_at.isoformat() + "Z",
        )
        return result


class Interview(db.Model):
    __tablename__ = "interviews"
    __table_args__ = (
        db.ForeignKeyConstraint(
            ["application_id", "user_id"],
            ["job_applications.id", "job_applications.user_id"],
            ondelete="CASCADE",
        ),
        db.Index("ix_interview_owner_schedule", "user_id", "scheduled_at"),
        db.CheckConstraint(
            "duration_minutes >= 5 AND duration_minutes <= 480", name="duration_range"
        ),
    )
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    application_id = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(120), nullable=False)
    scheduled_at = db.Column(db.DateTime, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    location = db.Column(db.String(500), nullable=False, default="")
    preparation_notes = db.Column(db.Text, nullable=False, default="")
    completed = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    user = db.relationship(
        "User",
        back_populates="interviews",
        foreign_keys=[user_id],
        overlaps="application,interviews",
    )
    application = db.relationship(
        "JobApplication", back_populates="interviews", overlaps="interviews,user"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "application_id": self.application_id,
            "title": self.title,
            "company": self.application.company,
            "job_title": self.application.job_title,
            "scheduled_at": self.scheduled_at.isoformat() + "Z",
            "duration_minutes": self.duration_minutes,
            "location": self.location,
            "preparation_notes": self.preparation_notes,
            "completed": self.completed,
        }


class ActivityLog(db.Model):
    __tablename__ = "activity_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action = db.Column(db.String(40), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    user = db.relationship("User", back_populates="activities")


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (db.UniqueConstraint("user_id", "event_key"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_key = db.Column(db.String(160), nullable=False)
    message = db.Column(db.String(500), nullable=False)
    link = db.Column(db.String(200), nullable=False)
    read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    user = db.relationship("User", back_populates="notifications")
