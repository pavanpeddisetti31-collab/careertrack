import io
import secrets
from datetime import date

import pytest

from tests.conftest import csrf_token, login
from tests.test_workflows import pdf_bytes


@pytest.mark.parametrize(
    "path",
    [
        "/api/applications",
        "/api/board",
        "/api/analytics",
        "/api/resumes",
        "/api/interviews",
        "/api/activity",
        "/api/notifications",
    ],
)
def test_anonymous_api_access(client, path):
    assert client.get(path).status_code == 401


def test_protected_pages_redirect(client):
    for path in ("/", "/applications", "/reports/export.csv", "/profile"):
        response = client.get(path)
        assert response.status_code == 302 and "/login" in response.location


def test_cross_user_isolation_every_resource(auth, headers, job, app):
    resume = auth.post(
        "/api/resumes", data={"file": (io.BytesIO(pdf_bytes()), "private.pdf")}, headers=headers
    ).json
    interview = auth.post(
        "/api/interviews",
        json={
            "application_id": job["id"],
            "title": "Private round",
            "scheduled_at": "2027-01-01T10:00:00Z",
        },
        headers=headers,
    ).json
    auth.patch(
        f"/api/applications/{job['id']}",
        json={"status": "Saved", "deadline": date.today().isoformat()},
        headers=headers,
    )
    notification = auth.get("/api/notifications").json["items"][0]
    auth.patch(f"/api/applications/{job['id']}", json={"status": "Applied"}, headers=headers)
    second = app.test_client()
    password = secrets.token_urlsafe(18)
    token = csrf_token(second, "/register")
    assert (
        second.post(
            "/register",
            data={
                "name": "Other Example",
                "email": "other@example.test",
                "password": password,
                "csrf_token": token,
            },
        ).status_code
        == 302
    )
    assert login(second, "other@example.test", password).status_code == 302
    other_headers = {"X-CSRFToken": csrf_token(second, "/applications")}
    job_url = f"/api/applications/{job['id']}"
    assert second.get(job_url).status_code == 404
    assert (
        second.patch(job_url, json={"status": "Rejected"}, headers=other_headers).status_code == 404
    )
    assert second.delete(job_url, headers=other_headers).status_code == 404
    assert (
        second.patch(
            f"/api/notifications/{notification['id']}", json={"read": True}, headers=other_headers
        ).status_code
        == 404
    )
    assert second.get(f"/applications/{job['id']}").status_code == 404
    assert second.get(f"/applications/{job['id']}/edit").status_code == 404
    assert second.get(f"/api/resumes/{resume['id']}/file").status_code == 404
    assert second.delete(f"/api/resumes/{resume['id']}", headers=other_headers).status_code == 404
    assert (
        second.patch(
            f"/api/interviews/{interview['id']}", json={"completed": True}, headers=other_headers
        ).status_code
        == 404
    )
    assert (
        second.delete(f"/api/interviews/{interview['id']}", headers=other_headers).status_code
        == 404
    )
    assert (
        second.post(
            "/api/interviews",
            json={
                "application_id": job["id"],
                "title": "Invalid owner",
                "scheduled_at": "2027-01-01T10:00:00Z",
            },
            headers=other_headers,
        ).status_code
        == 404
    )
    own = second.post(
        "/api/applications",
        json={"company": "Mine", "job_title": "My role", "application_date": "2026-12-01"},
        headers=other_headers,
    ).json
    assert (
        second.patch(
            f"/api/applications/{own['id']}",
            json={"resume_id": resume["id"]},
            headers=other_headers,
        ).status_code
        == 404
    )
    assert second.get("/api/applications").json["total"] == 1
    assert second.get("/api/analytics").json["total"] == 1
    assert second.get("/api/interviews").json["items"] == []
    assert second.get("/api/resumes").json["items"] == []
    assert b"Orbit Example" not in second.get("/reports/export.csv").data
    assert auth.get(job_url).json["status"] == "Applied"


def test_health_and_security_headers(client):
    response = client.get("/health")
    assert response.status_code == 200 and response.json == {"status": "ok"}
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "object-src 'none'" in response.headers["Content-Security-Policy"]
