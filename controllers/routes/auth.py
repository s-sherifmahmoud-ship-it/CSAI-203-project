"""Auth routes: login, registration, logout, profile and password (FR-01..03).

Thin HTTP layer: parses the request, calls AuthController, renders a view.
Endpoint names keep the original function names for readable url_for calls.
"""
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

import config
from controllers import validation as v
from views.common import login_required, number, show_status

bp = Blueprint("auth", __name__)


def _fields(*names):
    """The submitted form values, in order ('' when a box was left out)."""
    return [request.form.get(name, "") for name in names]


@bp.route("/login", methods=["GET", "POST"])
def login():
    """Login page, including the lockout countdown (FR-02)."""
    if g.session.is_logged_in:
        return redirect(url_for("home.dashboard"))
    username = request.args.get("username", "")
    result = None
    if request.method == "POST":
        username = request.form.get("username", "")
        result = g.auth.login(username, request.form.get("password", ""))
        if result.ok:
            session.clear()  # fresh cookie and form token after logging in
            session["user"] = {"user_id": g.session.user_id,
                               "username": g.session.username,
                               "full_name": g.session.full_name}
            return redirect(url_for("home.dashboard"))
    return render_template("auth/login.html", username=username, result=result)


@bp.route("/register", methods=["GET", "POST"])
def register():
    """Create Account page with field-level errors (FR-01)."""
    if g.session.is_logged_in:
        return redirect(url_for("home.dashboard"))
    result = None
    if request.method == "POST":
        result = g.auth.register(*_fields("username", "password", "confirm",
                                          "full_name", "email"))
        if result.ok:
            show_status(result)
            return redirect(url_for("auth.login", username=result.data["username"]))
    return render_template("auth/register.html", form=request.form, result=result)


@bp.route("/logout", methods=["POST"])
def logout():
    """Log the user out and forget the cookie (FR-02)."""
    result = g.auth.logout()
    session.clear()
    flash(result.message, "ok")
    return redirect(url_for("auth.login"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """My profile (FR-03)."""
    result = None
    if request.method == "POST":
        result = g.auth.update_profile(*_fields("age", "gender", "height",
                                                "weight", "activity"))
        if result.ok:
            show_status(result)
            return redirect(url_for("auth.profile"))
    return _profile_page(result)


@bp.route("/profile/password", methods=["POST"])
@login_required
def change_password():
    """Change password form on the profile page (FR-03)."""
    result = g.auth.change_password(*_fields("old", "new", "confirm"))
    if result.ok:
        show_status(result)
        return redirect(url_for("auth.profile"))
    return _profile_page(password_result=result)


def _profile_page(result=None, password_result=None):
    """Render the profile page, keeping what the user typed on an error."""
    saved = g.auth.get_profile()
    if result is not None:
        values = request.form
    else:
        values = {"age": number(saved["age"]), "gender": saved["gender"] or "",
                  "height": number(saved["height_cm"]),
                  "weight": number(saved["weight_kg"]),
                  "activity": saved["activity_level"] or ""}
    return render_template("auth/profile.html", values=values, saved=saved,
                           result=result, password_result=password_result,
                           genders=config.GENDER_OPTIONS,
                           levels=config.ACTIVITY_LEVELS)
