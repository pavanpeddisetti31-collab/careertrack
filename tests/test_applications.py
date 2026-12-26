import pytest

from careertrack.extensions import db
from careertrack.models import ActivityLog, JobApplication


def test_crud_and_activity(auth, headers, job, app):
    identifier = job["id"]
    assert auth.get(f"/api/applications/{identifier}").json["company"] == "Orbit Example"
    assert auth.get("/api/applications").json["total"] == 1
    response = auth.patch(
        f"/api/applications/{identifier}",
        json={"job_title": "Backend Engineer", "notes": "Follow up soon."},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json["job_title"] == "Backend Engineer"
    assert auth.delete(f"/api/applications/{identifier}", headers=headers).status_code == 204
    assert auth.get(f"/api/applications/{identifier}").status_code == 404
    with app.app_context():
        assert db.session.query(JobApplication).count() == 0
        assert [
            row.action
            for row in db.session.scalars(db.select(ActivityLog).order_by(ActivityLog.id))
        ] == ["application.created", "application.updated", "application.deleted"]


@pytest.mark.parametrize(
    "status",
    [
        "Saved",
        "Applied",
        "Shortlisted",
        "Assessment",
        "Interview",
        "Offer Received",
        "Rejected",
        "Withdrawn",
    ],
)
def test_status_changes_persist(auth, headers, job, status):
    response = auth.patch(
        f"/api/applications/{job['id']}", json={"status": status}, headers=headers
    )
    assert response.status_code == 200
    assert auth.get(f"/api/applications/{job['id']}").json["status"] == status
    assert auth.get("/api/board").json["items"][0]["status"] == status


@pytest.mark.parametrize(
    "field,value",
    [
        ("company", ""),
        ("company", "a" * 121),
        ("company", 123),
        ("job_title", None),
        ("work_mode", "Anywhere"),
        ("status", "Hired"),
        ("application_date", "2026-02-30"),
        ("application_date", "20261201"),
        ("deadline", "tomorrow"),
        ("application_url", "javascript:alert(1)"),
        ("application_url", "https://user:pass@example.test"),
        ("resume_id", True),
        ("notes", "x" * 15001),
        ("user_id", 99),
    ],
)
def test_validation(auth, headers, job_payload, field, value):
    job_payload[field] = value
    assert auth.post("/api/applications", json=job_payload, headers=headers).status_code == 422


def test_json_contract(auth, headers):
    assert (
        auth.post(
            "/api/applications", data="invalid", content_type="application/json", headers=headers
        ).status_code
        == 400
    )
    assert auth.post("/api/applications", json=[], headers=headers).status_code == 400


def test_filters_sort_pagination_and_literal_search(auth, headers, job_payload):
    for index, company in enumerate(["Zeta", "Alpha", "100% Example", "Under_score"]):
        response = auth.post(
            "/api/applications",
            json={
                **job_payload,
                "company": company,
                "location": "Pune" if index == 0 else "Hyderabad",
                "status": "Saved" if index == 0 else "Applied",
                "application_date": f"2026-12-0{index + 1}",
            },
            headers=headers,
        )
        assert response.status_code == 201
    result = auth.get("/api/applications?sort=company&per_page=2&page=2").json
    assert result["total"] == 4 and result["pages"] == 2 and len(result["items"]) == 2
    assert auth.get("/api/applications?q=%25").json["total"] == 1
    assert auth.get("/api/applications?q=Under_").json["total"] == 1
    assert (
        auth.get(
            "/api/applications?q=ALPHA&status=Applied&work_mode=Hybrid&location=Hyderabad&from=2026-12-02&to=2026-12-02"
        ).json["total"]
        == 1
    )
    assert auth.get("/api/applications?status=Saved&location=Pune").json["total"] == 1
    assert auth.get("/api/applications?page=500").json["items"] == []


@pytest.mark.parametrize(
    "query",
    [
        "page=0",
        "per_page=101",
        "sort=user_id",
        "status=invalid",
        "work_mode=invalid",
        "from=bad",
        "from=2026-12-05&to=2026-12-01",
    ],
)
def test_invalid_filters(auth, query):
    assert auth.get("/api/applications?" + query).status_code == 422


def test_xss_escaped_on_server_and_json_is_data(auth, headers, job_payload):
    payload = '<script>alert("xss")</script>'
    item = auth.post(
        "/api/applications",
        json={**job_payload, "company": payload, "notes": payload},
        headers=headers,
    ).json
    response = auth.get(f"/applications/{item['id']}")
    assert payload.encode() not in response.data
    assert b"&lt;script&gt;" in response.data
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"
