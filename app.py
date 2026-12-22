"""Application wiring: builds the Flask app, models, services, controllers and views.

Each browser request gets its own database connection, models and controllers,
so two people using the site can never see each other's login or records.
"""
import os
import secrets
import sys
import threading
import webbrowser

from flask import Flask, g, jsonify, request, session

import config
from controllers.result import Session
from core import Core
from views.auth_view import AuthView
from views.dashboard_targets_view import DashboardTargetsView
from views.insights_engagement_view import InsightsEngagementView
from views.logging_profile_view import LoggingProfileView
from views.main_shell import MainShellView


class SHFTApp:
    """Creates the Flask app and connects the MVC layers."""

    def __init__(self, db_settings=None, backup_dir=None):
        self.core = Core.instance()  # the one shared Core (settings, services)
        if db_settings or backup_dir:
            self.core.configure(db_settings, backup_dir)
        # The HTML lives in views/, next to the Python view classes.
        self.flask = Flask(__name__, template_folder="views",
                           static_folder="views/static", static_url_path="/static")
        self.flask.config.update(
            SECRET_KEY=os.environ.get("SHFT_SECRET_KEY") or secrets.token_hex(32),
            SESSION_COOKIE_NAME="shft_session",
            SESSION_COOKIE_SAMESITE="Lax",
            MAX_CONTENT_LENGTH=64 * 1024)
        self.flask.before_request(self._open_request)
        self.flask.teardown_request(self._close_request)
        MainShellView(self.flask)
        AuthView(self.flask)
        LoggingProfileView(self.flask)
        DashboardTargetsView(self.flask)
        InsightsEngagementView(self.flask)
        self.flask.add_url_rule("/health", "health", self.health)

    @property
    def db_settings(self):
        """The database settings held by the Core."""
        return self.core.db_settings

    def new_database(self):
        """A DatabaseManager for one piece of work."""
        return self.core.new_database()

    def health(self):
        """JSON status for monitoring and the Docker health check."""
        status = self.core.health_check()
        return jsonify(status), (200 if status["database"] else 503)

    # one request
    def _open_request(self):
        if request.endpoint in ("static", "health"):
            return
        g.db = self.new_database()
        g.session = Session()
        parts = self.core.build(g.session, g.db)
        saved = session.get("user")
        if saved:
            profile = parts.users.get_profile(saved["user_id"])
            if profile and profile["username"] == saved["username"]:
                g.session.start(profile["user_id"], profile["username"], profile["full_name"])
            else:
                session.clear()  # the account no longer exists
        g.auth, g.health, g.insight = parts.auth, parts.health, parts.insight
        g.history, g.engagement = parts.history, parts.engagement

    def _close_request(self, _error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    # startup: create tables, restore prompt and backup (NFR-04)
    def prepare_database(self, restore=False):
        """Get the database ready before the first page is served."""
        db = self.new_database()
        try:
            db.initialize_db()
            if not restore and not db.has_accounts() and db.list_backups() and sys.stdin.isatty():
                answer = input("The database has no accounts. Restore the latest backup? [y/N] ")
                restore = answer.strip().lower() in ("y", "yes")
            if restore:
                print("Latest backup restored." if db.restore_latest_backup()
                      else "There is no backup to restore.")
            db.create_startup_backup()
        finally:
            db.close()

    def run(self, open_browser=True):
        """Start the web server (stop it with Ctrl+C)."""
        url = f"http://{config.HOST}:{config.PORT}"
        print(f"{config.APP_NAME} is running at {url}  (press Ctrl+C to stop)")
        if open_browser:
            threading.Timer(1.0, webbrowser.open, [url]).start()
        try:
            from waitress import serve  # a proper server, used when installed
        except ImportError:
            self.flask.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)
        else:
            serve(self.flask, host=config.HOST, port=config.PORT, threads=8)
