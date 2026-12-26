import secrets

import pytest
from sqlalchemy.exc import OperationalError

from careertrack import create_app
from careertrack.extensions import db
from careertrack.models import Interview, JobApplication, User
from tests.conftest import csrf_token


def test_seed_command_creates_fictional_workspace_and_refuses_overwrite(app):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["seed-demo"])
    assert result.exit_code == 0, result.output
    with app.app_context():
        assert db.session.query(User).count() == 1
        assert db.session.query(JobApplication).count() == 28
        assert db.session.query(Interview).count() == 3
        assert db.session.scalar(db.select(User)).email == "demo@example.test"
    assert runner.invoke(args=["seed-demo"]).exit_code != 0
    invalid = runner.invoke(args=["seed-demo", "--email", "bad"])
    assert invalid.exit_code != 0


def test_production_configuration_rejects_insecure_defaults(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.delenv("TRUSTED_HOSTS", raising=False)
    with pytest.raises(RuntimeError, match="at least 32"):
        create_app({"SECRET_KEY": "short-invalid-config", "TESTING": False})
    with pytest.raises(RuntimeError, match="PostgreSQL"):
        create_app({"SECRET_KEY": secrets.token_hex(32), "TESTING": False})
    monkeypatch.setenv("DATABASE_URL", "postgres://example@localhost/example")
    with pytest.raises(RuntimeError, match="shared"):
        create_app({"SECRET_KEY": secrets.token_hex(32), "TESTING": False})
    monkeypatch.setenv("RATELIMIT_STORAGE_URI", "redis://localhost:6379/0")
    with pytest.raises(RuntimeError, match="TRUSTED_HOSTS"):
        create_app({"SECRET_KEY": secrets.token_hex(32), "TESTING": False})


def test_production_cookies_and_headers(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_ENV", "production")
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": secrets.token_hex(32),
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "RATELIMIT_ENABLED": False,
            "UPLOAD_FOLDER": str(tmp_path),
        }
    )
    with app.app_context():
        db.create_all()
    response = app.test_client().get("/login", base_url="https://localhost")
    cookie = response.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert "max-age=31536000" in response.headers["Strict-Transport-Security"]
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_failed_health_does_not_leak_database_details(client, monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise OperationalError("private connection details", {}, Exception("offline"))

    monkeypatch.setattr(db.session, "execute", unavailable)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json == {"status": "unavailable"}
    assert b"private" not in response.data


def test_oversized_request_returns_413(auth, headers, app):
    app.config["MAX_CONTENT_LENGTH"] = 100
    response = auth.post(
        "/api/resumes",
        data={"file": (__import__("io").BytesIO(b"x" * 200), "resume.pdf")},
        headers=headers,
    )
    assert response.status_code == 413


def test_invalid_csrf_rejected(auth, job_payload):
    token = csrf_token(auth, "/applications")
    assert (
        auth.post(
            "/api/applications", json=job_payload, headers={"X-CSRFToken": token + "invalid"}
        ).status_code
        == 400
    )
