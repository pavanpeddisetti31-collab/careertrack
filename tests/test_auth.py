import secrets

import pytest

from careertrack import create_app
from careertrack.extensions import db
from careertrack.models import User
from tests.conftest import csrf_token, login


def test_registration_hashes_password(client, app, credentials):
    response = client.post(
        "/register",
        data={"name": "Alex Example", **credentials, "csrf_token": csrf_token(client, "/register")},
    )
    assert response.status_code == 302
    with app.app_context():
        user = db.session.scalar(db.select(User))
        assert user.email == credentials["email"]
        assert user.password_hash != credentials["password"]
        assert user.password_hash.startswith("scrypt:")
        assert user.check_password(credentials["password"])


def test_duplicate_registration_normalizes_email(client, user, credentials, app):
    response = client.post(
        "/register",
        data={
            "name": "Another Person",
            "email": credentials["email"].upper(),
            "password": secrets.token_urlsafe(18),
            "csrf_token": csrf_token(client, "/register"),
        },
    )
    assert response.status_code == 422
    with app.app_context():
        assert db.session.query(User).count() == 1


@pytest.mark.parametrize(
    "field,value",
    [("name", "A"), ("email", "invalid"), ("password", "short"), ("password", "x" * 129)],
)
def test_invalid_registration(client, credentials, field, value):
    data = {
        "name": "Alex Example",
        **credentials,
        field: value,
        "csrf_token": csrf_token(client, "/register"),
    }
    assert client.post("/register", data=data).status_code == 422


def test_login_logout_and_secure_session(client, user, credentials):
    assert login(client, **credentials).status_code == 302
    assert client.get("/").status_code == 200
    token = csrf_token(client, "/profile")
    assert client.get("/logout").status_code == 405
    response = client.post("/logout", data={"csrf_token": token})
    assert response.status_code == 302
    assert client.get("/api/applications").status_code == 401


def test_wrong_login(client, user, credentials):
    assert login(client, credentials["email"], secrets.token_urlsafe(18)).status_code == 401
    assert login(client, "missing@example.test", secrets.token_urlsafe(18)).status_code == 401


def test_profile_and_password_change_revoke_other_sessions(auth, headers, app, credentials):
    other = app.test_client()
    assert login(other, **credentials).status_code == 302
    response = auth.post(
        "/profile",
        data={"action": "profile", "name": "Alex Updated", "headline": "Graduate engineer"},
        headers=headers,
    )
    assert response.status_code == 302
    assert b"Alex Updated" in auth.get("/profile").data
    token = csrf_token(auth, "/profile")
    new_password = secrets.token_urlsafe(18)
    assert (
        auth.post(
            "/profile",
            data={
                "action": "password",
                "current_password": credentials["password"],
                "new_password": new_password,
                "csrf_token": token,
            },
        ).status_code
        == 302
    )
    assert other.get("/api/applications").status_code == 401
    assert auth.get("/api/applications").status_code == 200
    fresh = app.test_client()
    assert login(fresh, credentials["email"], credentials["password"]).status_code == 401
    assert login(fresh, credentials["email"], new_password).status_code == 302


def test_invalid_profile_password(auth, headers):
    assert (
        auth.post("/profile", data={"action": "profile", "name": "A"}, headers=headers).status_code
        == 422
    )
    assert (
        auth.post(
            "/profile",
            data={
                "action": "password",
                "current_password": "incorrect",
                "new_password": secrets.token_urlsafe(18),
            },
            headers=headers,
        ).status_code
        == 422
    )


def test_csrf_blocks_form_and_api_mutations(client, auth, job_payload):
    assert auth.post("/api/applications", json=job_payload).status_code == 400
    assert client.post("/register", data={"name": "Alex"}).status_code == 400
    assert auth.post("/logout").status_code == 400


def test_login_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": secrets.token_hex(32),
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "UPLOAD_FOLDER": str(tmp_path),
            "RATELIMIT_ENABLED": True,
            "RATELIMIT_STORAGE_URI": "memory://",
        }
    )
    with app.app_context():
        db.create_all()
    client = app.test_client()
    token = csrf_token(client)
    results = [
        client.post(
            "/login",
            data={
                "email": "unknown@example.test",
                "password": secrets.token_urlsafe(18),
                "csrf_token": token,
            },
        ).status_code
        for _ in range(6)
    ]
    assert results == [401] * 5 + [429]
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_secret_required(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app({"SECRET_KEY": None})
