"""Application wiring: the Flask MVC composition root.

``create_app`` builds the application from the Core singleton, registers the
feature Blueprints (Controller), the shared shell (CSRF protection, context
processor, error pages) and binds one request's repositories and controllers
into ``flask.g``. The HTML lives in views/, the SQL in repositories/.
"""
import hmac
import logging
import secrets
import sys

from flask import (Flask, current_app, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.exceptions import HTTPException, NotFound

import config
from controllers.auth_controller import AuthController
from controllers.validation import today_str
from controllers.achievement_controller import AchievementController
from controllers.challenge_controller import ChallengeController
from controllers.goal_controller import GoalController
from controllers.health_controller import HealthController
from controllers.history_controller import HistoryController
from controllers.insight_controller import InsightController
from controllers.reminder_controller import ReminderController
from controllers.report_controller import ReportController
from controllers.chart_controller import ChartController
from controllers.progress_controller import ProgressController
from controllers.result import Session
from controllers.routes import register_blueprints
from core import Core
from views.common import number

log = logging.getLogger("shft")

NAV_ITEMS = (("home.dashboard", "Home"), ("health.log_steps", "Log health"),
             ("goals.index", "Goals"), ("history.index", "History"),
             ("reports.index", "Reports"), ("charts.index", "Charts"),
             ("reminders.index", "Reminders"),
             ("achievements.index", "Achievements"),
             ("home.targets", "My targets"), ("auth.profile", "My profile"))


def create_app(core=None):
    """Build the Flask application (MVC assembly; safe without a database)."""
    core = core or Core.instance()
    app = Flask(__name__, template_folder="views",
                static_folder="views/static", static_url_path="/static")
    app.config.update(
        SECRET_KEY=config.SECRET_KEY or secrets.token_hex(32),
        SESSION_COOKIE_NAME="shft_session",
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=64 * 1024)
    app.extensions["shft_core"] = core
    app.before_request(_open_request)
    app.teardown_request(_close_request)
    app.before_request(_check_form_token)
    register_blueprints(app)
    _register_shell(app)
    return app


# one request: repositories + controllers (rebuilt every time, NFR-02)
def _open_request():
    """Bind the request's database, session and controllers into flask.g."""
    if request.endpoint == "static":
        return
    core = current_app.extensions["shft_core"]
    g.db = core.new_database()
    g.repos = core.repositories_for(g.db)
    g.session = Session()
    saved = session.get("user")
    if saved:
        profile = g.repos.users.get_profile(saved["user_id"])
        if profile and profile["username"] == saved["username"]:
            g.session.start(profile["user_id"], profile["username"],
                            profile["full_name"])
        else:
            session.clear()  # the account no longer exists
    calc = core.calc
    g.auth = AuthController(g.session, g.repos, calc, g.db)
    g.health = HealthController(g.session, g.repos, calc, g.db)
    g.insight = InsightController(g.session, g.repos, calc, g.db)
    g.goal = GoalController(g.session, g.repos, calc, g.db)
    g.progress = ProgressController(g.session, g.repos, calc, g.db)
    g.history = HistoryController(g.session, g.repos, calc, g.db)
    g.reminder = ReminderController(g.session, g.repos, calc, g.db)
    g.achievement = AchievementController(g.session, g.repos, calc, g.db)
    g.challenge = ChallengeController(g.session, g.repos, calc, g.db)
    g.report = ReportController(g.session, g.repos, calc, g.db)
    g.chart = ChartController(g.session, g.repos, calc, g.db)


def _close_request(_error=None):
    """Close the request's database connection."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def csrf_token():
    """Secret value that proves a form was sent from our own page (NFR-02)."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def _check_form_token():
    """Reject a POST that does not carry this browser's token."""
    if request.method != "POST":
        return None
    expected = session.get("csrf", "")
    sent = request.form.get("csrf_token", "")
    if expected and hmac.compare_digest(sent.encode(), expected.encode()):
        return None
    flash("That page had expired, so nothing was saved. Please try again.", "error")
    return redirect(url_for("home.dashboard"))


def _register_shell(app):
    """Shared template values, form protection and friendly error pages."""
    app.jinja_env.globals.update(csrf_token=csrf_token, app_name=config.APP_NAME,
                                 earliest_date=config.EARLIEST_DATE)
    app.jinja_env.filters["number"] = number
    app.context_processor(lambda: {
        "user": (g.session if getattr(g, "session", None)
                 and g.session.is_logged_in else None),
        "nav_items": NAV_ITEMS, "today": today_str()})
    app.register_error_handler(NotFound, _not_found)
    app.register_error_handler(HTTPException, lambda exc: exc)
    app.register_error_handler(Exception, _on_error)


def _not_found(_error):
    """Friendly 404 page."""
    return render_template("not_found.html"), 404


def _on_error(exc):
    """Log unexpected errors and show a page instead of crashing (NFR-04)."""
    log.error("Unhandled error", exc_info=exc)
    return render_template("error.html", log_path=config.LOG_PATH), 500


# startup: create schema, restore prompt and backup (NFR-04)
def prepare_database(restore=False):
    """Get the database ready before the first page is served."""
    db = Core.instance().new_database()
    try:
        db.initialize_db()
        if not restore and not db.has_accounts() and db.list_backups() \
                and sys.stdin.isatty():
            answer = input("The database has no accounts. Restore the latest "
                           "backup? [y/N] ")
            restore = answer.strip().lower() in ("y", "yes")
        if restore:
            print("Latest backup restored." if db.restore_latest_backup()
                  else "There is no backup to restore.")
        db.create_startup_backup()
    finally:
        db.close()
