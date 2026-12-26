import os
import re
import secrets

import pytest

from careertrack import create_app
from careertrack.extensions import db
from careertrack.models import User


def csrf_token(client, path="/login"):
    response = client.get(path)
    match = re.search(rb'<meta name="csrf-token" content="([^"]+)"', response.data)
    assert match, response.data[:500]
    return match.group(1).decode()


def login(client, email, password):
    token = csrf_token(client)
    return client.post("/login", data={"email": email, "password": password, "csrf_token": token})


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": secrets.token_hex(32),
            "SQLALCHEMY_DATABASE_URI": os.getenv("TEST_DATABASE_URL")
            or "sqlite:///" + str(tmp_path / "test.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "RATELIMIT_ENABLED": False,
            "SESSION_COOKIE_SECURE": False,
            "PRODUCTION": False,
        }
    )
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def credentials():
    return {"email": "alex@example.test", "password": secrets.token_urlsafe(18)}


@pytest.fixture
def user(app, credentials):
    with app.app_context():
        user = User(name="Alex Example", **{"email": credentials["email"]})
        user.set_password(credentials["password"])
        db.session.add(user)
        db.session.commit()
        return user.id


@pytest.fixture
def auth(client, user, credentials):
    assert login(client, **credentials).status_code == 302
    return client


@pytest.fixture
def headers(auth):
    return {"X-CSRFToken": csrf_token(auth, "/applications")}


@pytest.fixture
def job_payload():
    return {
        "company": "Orbit Example",
        "job_title": "Software Engineer",
        "location": "Hyderabad",
        "work_mode": "Hybrid",
        "application_date": "2026-12-01",
        "status": "Applied",
        "application_url": "https://example.test/careers",
        "expected_salary": "₹6–10 LPA",
    }


@pytest.fixture
def job(auth, headers, job_payload):
    response = auth.post("/api/applications", json=job_payload, headers=headers)
    assert response.status_code == 201, response.json
    return response.json
