"""Application wiring: builds the Flask app, models, services, controllers and views.

Each browser request gets its own database connection, models and controllers,
so two people using the site can never see each other's login or records.
"""
import os
import secrets
import sys
import threading
import webbrowser

from flask import Flask, g, request, session

import config
from controllers.auth_controller import AuthController
from controllers.health_controller import HealthController
from controllers.insight_controller import InsightController
from controllers.result import Session
from db_manager import DatabaseManager
from models.health_records import HealthRecordModel
from models.user_profile import UserModel
from services.analytics import CalculationService
from views.auth_view import AuthView
from views.dashboard_targets_view import DashboardTargetsView
from views.logging_profile_view import LoggingProfileView
from views.main_shell import MainShellView


class SHFTApp:
    """Creates the Flask app and connects the MVC layers."""

    def __init__(self, db_settings=None, backup_dir=config.BACKUP_DIR):
        self.db_settings = db_settings or config.MYSQL
        self.backup_dir = backup_dir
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

    def new_database(self):
        """A DatabaseManager for one piece of work."""
        return DatabaseManager(self.db_settings, backup_dir=self.backup_dir)

    # one request
    def _open_request(self):
        if request.endpoint == "static":
            return
        g.db = self.new_database()
        users, health = UserModel(g.db), HealthRecordModel(g.db)
        calc = CalculationService()
        g.session = Session()
        saved = session.get("user")
        if saved:
            profile = users.get_profile(saved["user_id"])
            if profile and profile["username"] == saved["username"]:
                g.session.start(profile["user_id"], profile["username"], profile["full_name"])
            else:
                session.clear()  # the account no longer exists
        g.auth = AuthController(g.session, users, health, calc, g.db)
        g.health = HealthController(g.session, users, health, calc, g.db)
        g.insight = InsightController(g.session, users, health, calc, g.db)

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
        self.flask.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)
