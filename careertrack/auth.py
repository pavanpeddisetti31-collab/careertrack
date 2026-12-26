import re
import uuid

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, limiter
from .models import User

auth = Blueprint("auth", __name__)
# A random dummy hash equalizes expensive password verification for unknown addresses.
DUMMY_HASH = generate_password_hash(uuid.uuid4().hex, method="scrypt")


def validate_identity(name, email, password=None):
    if not 2 <= len(name) <= 100:
        return "Name must be between 2 and 100 characters."
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return "Enter a valid email address."
    if password is not None and not 12 <= len(password) <= 128:
        return "Use a password between 12 and 128 characters."
    return None


@auth.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = validate_identity(name, email, password)
        if not error:
            user = User(name=name, email=email)
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
                flash("Your workspace is ready. Sign in to get started.", "success")
                return redirect(url_for("auth.login"))
            except IntegrityError:
                db.session.rollback()
                error = "Unable to register with that email. Try signing in."
        flash(error, "danger")
        return render_template("auth.html", registering=True), 422
    return render_template("auth.html", registering=True)


@auth.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute; 30 per hour", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("pages.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()[:254]
        password = request.form.get("password", "")
        user = db.session.scalar(db.select(User).where(User.email == email))
        valid = False
        if len(password) <= 128:
            valid = check_password_hash(user.password_hash if user else DUMMY_HASH, password)
        if user and valid:
            session.clear()
            session.permanent = True
            login_user(user, remember=False, fresh=True)
            return redirect(url_for("pages.dashboard"))
        flash("Email or password is incorrect.", "danger")
        return render_template("auth.html", registering=False), 401
    return render_template("auth.html", registering=False)


@auth.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("auth.login"))


@auth.route("/profile", methods=["GET", "POST"])
@login_required
@limiter.limit("15 per hour", methods=["POST"])
def profile():
    if request.method == "POST":
        if request.form.get("action") == "password":
            old_password = request.form.get("current_password", "")
            new_password = request.form.get("new_password", "")
            if len(old_password) > 128 or not current_user.check_password(old_password):
                flash("Current password is incorrect.", "danger")
                return render_template("profile.html"), 422
            if not 12 <= len(new_password) <= 128:
                flash("Use a password between 12 and 128 characters.", "danger")
                return render_template("profile.html"), 422
            current_user.set_password(new_password)
            current_user.session_id = str(uuid.uuid4())
            user = current_user._get_current_object()
            db.session.commit()
            session.clear()
            session.permanent = True
            login_user(user, fresh=True)
            flash("Password changed. Other sessions have been signed out.", "success")
        else:
            name = request.form.get("name", "").strip()
            headline = request.form.get("headline", "").strip()
            error = validate_identity(name, current_user.email)
            if error or len(headline) > 160:
                flash(error or "Headline must be 160 characters or fewer.", "danger")
                return render_template("profile.html"), 422
            current_user.name = name
            current_user.headline = headline
            db.session.commit()
            flash("Profile updated.", "success")
        return redirect(url_for("auth.profile"))
    return render_template("profile.html")
