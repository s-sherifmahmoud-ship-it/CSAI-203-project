"""MainShellView: what every page shares (FR-02).

The shared layout with the navigation bar and Log out button is
views/layout.html. This class also checks that forms come from our own pages
and shows a friendly page if something unexpected goes wrong (NFR-04).
"""
import hmac
import logging
import secrets

from flask import flash, g, redirect, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException, NotFound

import config
from controllers.validation import today_str
from views.common import number

log = logging.getLogger("shft")

# (endpoint to open, label, endpoint prefixes that highlight it)
NAV_ITEMS = (("dashboard", "Home", ("dashboard", "challenge")),
             ("log_steps", "Log health", ("log_",)),
             ("goals", "Goals", ("goal",)),
             ("history", "History", ("history",)),
             ("reminders", "Reminders", ("reminder",)),
             ("streaks", "Streaks", ("streak",)),
             ("badges", "Badges", ("badge",)),
             ("reports", "Reports", ("report",)),
             ("charts", "Charts", ("chart",)),
             ("targets", "My targets", ("target", "reset_targets")),
             ("profile", "My profile", ("profile", "change_password")))


def csrf_token():
    """Secret value that proves a form was sent from our own page."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


class MainShellView:
    """Navigation, form protection and error page for the whole site."""

    def __init__(self, app):
        app.jinja_env.globals.update(csrf_token=csrf_token, app_name=config.APP_NAME,
                                     earliest_date=config.EARLIEST_DATE)
        app.jinja_env.filters["number"] = number
        app.before_request(self.check_form_token)
        app.context_processor(self.context)
        app.register_error_handler(Exception, self.on_error)

    def context(self):
        """Values every template can use."""
        current = getattr(g, "session", None)
        return {"user": current if current and current.is_logged_in else None,
                "nav_items": NAV_ITEMS, "today": today_str()}

    def check_form_token(self):
        """Reject a POST that does not carry this browser's token."""
        if request.method != "POST":
            return None
        expected = session.get("csrf", "")
        sent = request.form.get("csrf_token", "")
        if expected and hmac.compare_digest(sent.encode(), expected.encode()):
            return None
        flash("That page had expired, so nothing was saved. Please try again.", "error")
        return redirect(url_for("dashboard"))

    def on_error(self, exc):
        """Log unexpected errors and show a page instead of crashing."""
        if isinstance(exc, NotFound):
            return render_template("not_found.html"), 404
        if isinstance(exc, HTTPException):
            return exc
        log.error("Unhandled error", exc_info=exc)
        return render_template("error.html", log_path=config.LOG_PATH), 500
