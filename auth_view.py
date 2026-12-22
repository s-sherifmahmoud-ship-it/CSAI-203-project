"""AuthView: login, registration and logout (FR-01, FR-02).

View layer: shows the forms and passes them to AuthController. It never runs
SQL. The HTML is in views/auth/.
"""
from datetime import datetime

from flask import flash, g, redirect, render_template, request, session, url_for

from views.common import show_status


class AuthView:
    """Login and registration pages."""

    def __init__(self, app):
        app.add_url_rule("/login", "login", self.login, methods=["GET", "POST"])
        app.add_url_rule("/register", "register", self.register, methods=["GET", "POST"])
        app.add_url_rule("/logout", "logout", self.logout, methods=["POST"])

    def login(self):
        """Login page, including the lockout countdown."""
        if g.session.is_logged_in:
            return redirect(url_for("dashboard"))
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
                session["login_at"] = datetime.now().isoformat(timespec="seconds")
                return redirect(url_for("dashboard"))
        return render_template("auth/login.html", username=username, result=result)

    def register(self):
        """Create Account page with field-level errors."""
        if g.session.is_logged_in:
            return redirect(url_for("dashboard"))
        result = None
        if request.method == "POST":
            result = g.auth.register(*(request.form.get(name, "") for name in
                                       ("username", "password", "confirm", "full_name", "email")))
            if result.ok:
                show_status(result)
                return redirect(url_for("login", username=result.data["username"]))
        return render_template("auth/register.html", form=request.form, result=result)

    def logout(self):
        """Log the user out and forget the cookie."""
        result = g.auth.logout()
        session.clear()
        flash(result.message, "ok")
        return redirect(url_for("login"))
