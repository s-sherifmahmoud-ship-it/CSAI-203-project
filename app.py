"""Application wiring: builds models, services, controllers and views."""
import logging
import tkinter as tk
from tkinter import messagebox

import config
from controllers.auth_controller import AuthController
from controllers.health_controller import HealthController
from controllers.insight_controller import InsightController
from controllers.result import Session
from db_manager import DatabaseManager
from models.health_records import HealthRecordModel
from models.user_profile import UserModel
from services.analytics import CalculationService
from views import common
from views.auth_view import AuthView
from views.main_shell import MainShellView

log = logging.getLogger("shft")


class SHFTApp:
    """Builds the models, services, controllers and views and runs the main loop."""
    def __init__(self, db=None):
        self.root = tk.Tk()
        self.root.title(config.APP_NAME)
        self.root.geometry("980x680")
        self.root.minsize(800, 560)
        common.style_app(self.root)
        self.root.report_callback_exception = self._on_error  # no crash on errors (NFR-04)

        self.db = db or self._open_database()
        self.session = Session()
        users, health = UserModel(self.db), HealthRecordModel(self.db)
        calc = CalculationService()
        self.auth = AuthController(self.session, users, health, calc, self.db)
        self.health = HealthController(self.session, users, health, calc, self.db)
        self.insight = InsightController(self.session, users, health, calc, self.db)
        self.view = None
        self.show_auth()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    # startup: restore prompt + backup (NFR-04)
    def _open_database(self):
        db = DatabaseManager()
        if not config.DB_PATH.exists() and db.list_backups():
            if messagebox.askyesno("Restore backup",
                                   "The database file is missing. Restore the latest backup?"):
                db.restore_latest_backup()
        db.create_startup_backup()
        db.initialize_db()
        return db

    # screens
    def _swap(self, view):
        if self.view is not None:
            self.view.destroy()
        self.view = view
        view.pack(fill="both", expand=True)

    def show_auth(self):
        """Show auth."""
        self._swap(AuthView(self.root, self.auth, self.show_main))

    def show_main(self):
        """Show main."""
        self._swap(MainShellView(self.root, self.auth, self.health, self.insight, self.logout))

    def logout(self):
        """Logout."""
        self.auth.logout()
        self.show_auth()

    def _on_error(self, exc_type, exc, tb):
        log.error("Unhandled error", exc_info=(exc_type, exc, tb))
        messagebox.showerror("Something went wrong",
                             "An unexpected error occurred. Your data was not changed.\n"
                             f"Details were written to {config.LOG_PATH}.")

    def close(self):
        """Close."""
        self.db.close()
        self.root.destroy()

    def run(self):
        """Start the Tkinter main loop."""
        self.root.mainloop()
