import io
from datetime import date, timedelta

import pytest
from pypdf import PdfWriter
from sqlalchemy.exc import IntegrityError

from careertrack import create_app
from careertrack.extensions import db
from careertrack.models import Interview, JobApplication, Notification, Resume, User, utcnow


def pdf_bytes():
    output = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(output)
    return output.getvalue()


def test_resume_upload_view_download_associate_delete(auth, headers, job, app):
    response = auth.post(
        "/api/resumes",
        data={"file": (io.BytesIO(pdf_bytes()), "../../resume.pdf")},
        headers=headers,
    )
    assert response.status_code == 201
    resume = response.json
    assert resume["name"] == "resume.pdf"
    file_response = auth.get(f"/api/resumes/{resume['id']}/file")
    assert file_response.data.startswith(b"%PDF-")
    assert "sandbox" in file_response.headers["Content-Security-Policy"]
    file_response.close()
    download = auth.get(f"/api/resumes/{resume['id']}/file?download=1")
    assert "attachment" in download.headers["Content-Disposition"]
    download.close()
    assert (
        auth.patch(
            f"/api/applications/{job['id']}", json={"resume_id": resume["id"]}, headers=headers
        ).status_code
        == 200
    )
    with app.app_context():
        application = db.session.get(JobApplication, job["id"])
        assert application.resume.original_name == "resume.pdf"
    assert auth.delete(f"/api/resumes/{resume['id']}", headers=headers).status_code == 204
    assert auth.get(f"/api/applications/{job['id']}").json["resume_id"] is None
    assert auth.get(f"/api/resumes/{resume['id']}/file").status_code == 404
    assert list(__import__("pathlib").Path(app.config["UPLOAD_FOLDER"]).iterdir()) == []


@pytest.mark.parametrize(
    "name,content",
    [
        ("resume.txt", b"%PDF-fake"),
        ("resume.pdf", b"not a pdf"),
        ("resume.pdf", b"%PDF-broken"),
        ("resume.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024)),
    ],
    ids=["wrong-extension", "wrong-signature", "broken-pdf", "oversized"],
)
def test_invalid_resume_upload(auth, headers, name, content):
    assert (
        auth.post(
            "/api/resumes", data={"file": (io.BytesIO(content), name)}, headers=headers
        ).status_code
        == 422
    )


def test_encrypted_and_empty_pdf_rejected(auth, headers):
    for encrypted in (True, False):
        output = io.BytesIO()
        writer = PdfWriter()
        if encrypted:
            writer.add_blank_page(width=100, height=100)
            writer.encrypt("temporary-test-document")
        writer.write(output)
        assert (
            auth.post(
                "/api/resumes",
                data={"file": (io.BytesIO(output.getvalue()), "resume.pdf")},
                headers=headers,
            ).status_code
            == 422
        )
    assert auth.post("/api/resumes", data={}, headers=headers).status_code == 422


def test_interview_crud_completion_and_cascade(auth, headers, job, app):
    scheduled = (utcnow() + timedelta(hours=12)).isoformat() + "Z"
    payload = {
        "application_id": job["id"],
        "title": "Technical round",
        "scheduled_at": scheduled,
        "preparation_notes": "Review Flask",
        "duration_minutes": 45,
    }
    response = auth.post("/api/interviews", json=payload, headers=headers)
    assert response.status_code == 201
    item = response.json
    assert item["company"] == job["company"]
    assert auth.get("/api/interviews").json["items"][0]["title"] == "Technical round"
    assert (
        auth.patch(
            f"/api/interviews/{item['id']}",
            json={"completed": True, "preparation_notes": "Complete"},
            headers=headers,
        ).json["completed"]
        is True
    )
    assert auth.delete(f"/api/interviews/{item['id']}", headers=headers).status_code == 204
    auth.post("/api/interviews", json=payload, headers=headers)
    assert auth.delete(f"/api/applications/{job['id']}", headers=headers).status_code == 204
    with app.app_context():
        assert db.session.query(Interview).count() == 0


@pytest.mark.parametrize(
    "change",
    [
        {"scheduled_at": "2026-12-01T10:00"},
        {"scheduled_at": "bad"},
        {"completed": "yes"},
        {"duration_minutes": 0},
        {"application_id": -1},
        {"title": ""},
        {"user_id": 2},
    ],
)
def test_invalid_interview(auth, headers, job, change):
    payload = {
        "application_id": job["id"],
        "title": "Round one",
        "scheduled_at": "2026-12-30T10:00:00+05:30",
        **change,
    }
    assert auth.post("/api/interviews", json=payload, headers=headers).status_code == 422


def test_reminders_deduplicate_and_read(auth, headers, job, app):
    auth.patch(
        f"/api/applications/{job['id']}",
        json={"status": "Saved", "deadline": date.today().isoformat()},
        headers=headers,
    )
    auth.post(
        "/api/interviews",
        json={
            "application_id": job["id"],
            "title": "Coming up",
            "scheduled_at": (utcnow() + timedelta(hours=4)).isoformat() + "Z",
        },
        headers=headers,
    )
    first = auth.get("/api/notifications").json["items"]
    assert len(first) == 2
    assert len(auth.get("/api/notifications").json["items"]) == 2
    assert (
        auth.patch(
            f"/api/notifications/{first[0]['id']}", json={"read": True}, headers=headers
        ).json["read"]
        is True
    )
    assert (
        auth.patch(
            f"/api/notifications/{first[0]['id']}", json={"read": "yes"}, headers=headers
        ).status_code
        == 422
    )
    with app.app_context():
        assert db.session.query(Notification).count() == 2


def test_analytics_real_counts_and_empty_state(auth, headers, job_payload):
    empty = auth.get("/api/analytics").json
    assert empty["total"] == 0 and empty["success_rate"] == 0
    for status in ("Saved", "Applied", "Offer Received", "Rejected"):
        auth.post(
            "/api/applications",
            json={**job_payload, "application_date": date.today().isoformat(), "status": status},
            headers=headers,
        )
    stats = auth.get("/api/analytics").json
    assert stats["total"] == 4 and stats["submitted"] == 3 and stats["offers"] == 1
    assert stats["rejected"] == 1 and stats["success_rate"] == 33.3
    assert sum(row["count"] for row in stats["weekly"]) == 3
    assert sum(row["count"] for row in stats["monthly"]) == 3


def test_csv_report_and_formula_injection(auth, headers, job_payload):
    auth.post(
        "/api/applications",
        json={**job_payload, "company": "=SUM(1,2)", "notes": "  @unsafe"},
        headers=headers,
    )
    response = auth.get("/reports/export.csv?status=Applied")
    assert response.status_code == 200 and response.mimetype == "text/csv"
    assert b"'=SUM(1,2)" in response.data and b"'@unsafe" in response.data
    report = auth.get("/reports?month=2026-12")
    assert report.status_code == 200 and b"=SUM(1,2)" in report.data
    assert auth.get("/reports?month=invalid").status_code == 422
    assert b"=SUM" not in auth.get("/reports/export.csv?status=Saved").data


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/applications",
        "/applications/new",
        "/kanban",
        "/interviews",
        "/resumes",
        "/reports",
        "/activity",
        "/notifications",
        "/profile",
    ],
)
def test_authenticated_pages_render(auth, path):
    assert auth.get(path).status_code == 200


def test_migration_upgrade_downgrade(tmp_path):
    import secrets

    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": secrets.token_hex(32),
            "SQLALCHEMY_DATABASE_URI": "sqlite:///" + str(tmp_path / "migration.db"),
            "UPLOAD_FOLDER": str(tmp_path / "files"),
            "RATELIMIT_ENABLED": False,
        }
    )
    runner = app.test_cli_runner()
    up = runner.invoke(args=["db", "upgrade"])
    assert up.exit_code == 0, up.output
    with app.app_context():
        from sqlalchemy import inspect

        assert {
            "users",
            "job_applications",
            "resumes",
            "interviews",
            "notifications",
            "activity_logs",
        }.issubset(inspect(db.engine).get_table_names())
    assert runner.invoke(args=["db", "downgrade", "base"]).exit_code == 0
    assert runner.invoke(args=["db", "upgrade"]).exit_code == 0
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_database_ownership_and_status_constraints(app, user):
    with app.app_context():
        second = User(
            name="Other Person", email="other@example.test", password_hash="unusable-test-account"
        )
        db.session.add(second)
        db.session.flush()
        resume = Resume(
            user_id=second.id, original_name="other.pdf", storage_name="test.pdf", size=100
        )
        db.session.add(resume)
        db.session.commit()
        job = JobApplication(
            user_id=user,
            company="Example",
            job_title="Engineer",
            application_date=date.today(),
            resume_id=resume.id,
        )
        db.session.add(job)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
        invalid = JobApplication(
            user_id=user,
            company="Example",
            job_title="Engineer",
            application_date=date.today(),
            status="INVALID",
        )
        db.session.add(invalid)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()
