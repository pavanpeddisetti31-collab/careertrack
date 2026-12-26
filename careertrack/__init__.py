import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from flask_login import current_user
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .extensions import csrf, db, limiter, login_manager, migrate


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(connection, _record):
    if connection.__class__.__module__.startswith("sqlite3"):
        connection.execute("PRAGMA foreign_keys=ON")


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    production = os.getenv("APP_ENV") == "production"
    database_url = os.getenv("DATABASE_URL", "sqlite:///careertrack.db")
    if database_url.startswith(("postgres://", "postgresql://")):
        database_url = "postgresql+psycopg://" + database_url.split("://", 1)[1]
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        UPLOAD_FOLDER=os.getenv("UPLOAD_FOLDER") or str(Path(app.instance_path) / "uploads"),
        MAX_CONTENT_LENGTH=6 * 1024 * 1024,
        MAX_FORM_MEMORY_SIZE=512 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SECURE=production,
        REMEMBER_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        RATELIMIT_STORAGE_URI=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
        WTF_CSRF_TIME_LIMIT=8 * 60 * 60,
        PRODUCTION=production,
    )
    hosts = os.getenv("TRUSTED_HOSTS", "")
    if hosts:
        app.config["TRUSTED_HOSTS"] = [host.strip() for host in hosts.split(",")]
    if test_config:
        app.config.update(test_config)
    if os.getenv("TRUST_PROXY_COUNT") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError(
            "Set SECRET_KEY in your environment or .env before starting CareerTrack."
        )
    if production and not app.testing:
        if len(app.config["SECRET_KEY"]) < 32:
            raise RuntimeError("Production SECRET_KEY must be at least 32 characters.")
        if not database_url.startswith("postgresql+psycopg://"):
            raise RuntimeError("Production requires PostgreSQL via DATABASE_URL.")
        if app.config["RATELIMIT_STORAGE_URI"] == "memory://":
            raise RuntimeError(
                "Production requires a shared RATELIMIT_STORAGE_URI (for example Redis)."
            )
        if not app.config.get("TRUSTED_HOSTS"):
            raise RuntimeError("Production requires TRUSTED_HOSTS.")
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db, render_as_batch=True)
    limiter.init_app(app)
    login_manager.login_view = "auth.login"

    from . import models
    from .api import api
    from .auth import auth
    from .cli import register_commands
    from .views import pages

    app.register_blueprint(auth)
    app.register_blueprint(api, url_prefix="/api")
    app.register_blueprint(pages)
    register_commands(app)

    @login_manager.user_loader
    def load_user(session_id):
        # A password change rotates this id, invalidating previously issued sessions.
        return db.session.scalar(db.select(models.User).where(models.User.session_id == session_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        if request.path.startswith("/api/"):
            return jsonify(error="Authentication required."), 401
        from flask import redirect, url_for

        return redirect(url_for("auth.login"))

    @app.context_processor
    def inject_globals():
        from .services import reminder_count

        return {
            "statuses": models.STATUSES,
            "work_modes": models.WORK_MODES,
            "reminder_count": reminder_count() if current_user.is_authenticated else 0,
        }

    @app.get("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify(status="ok"), 200
        except Exception:
            db.session.rollback()
            app.logger.exception("Health check failed")
            return jsonify(status="unavailable"), 503

    @app.errorhandler(Exception)
    def handle_error(error):
        db.session.rollback()
        code = error.code if isinstance(error, HTTPException) else 500
        message = (
            error.description
            if isinstance(error, HTTPException)
            else "Something went wrong. Please try again."
        )
        if code == 500:
            app.logger.exception("Unhandled request failure")
        if request.path.startswith("/api/"):
            return jsonify(error=message), code
        return render_template("error.html", code=code, message=message), code

    @app.after_request
    def secure_response(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers.setdefault(
            "Content-Security-Policy",
            (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
            ),
        )
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if app.config["PRODUCTION"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
