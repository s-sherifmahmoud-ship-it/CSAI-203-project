"""Core: the one shared object that wires SHFT together (singleton).

Only one Core exists per running program, however many times it is asked for:

    Core() is Core.instance()      # True, always the same object

It owns everything that must exist exactly once: the database settings, the
backup folder, the stateless calculation and report services, and the start
time. For each web request it builds a fresh set of models and controllers on
one database connection, so two people never share a login or a connection.
Tests call Core.reset() to start from a clean instance.
"""
import threading
from datetime import datetime
from types import SimpleNamespace

import config
from controllers.auth_controller import AuthController
from controllers.engagement_controller import EngagementController
from controllers.health_controller import HealthController
from controllers.history_controller import HistoryController
from controllers.insight_controller import InsightController
from db_manager import DatabaseManager
from models.engagement import EngagementModel
from models.health_records import HealthRecordModel
from models.user_profile import UserModel
from services.analytics import CalculationService
from services.reporting import ReportChartService


class Core:
    """Singleton that holds settings and shared services and builds controllers."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        """Return the single instance, creating it the first time (thread-safe)."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = super().__new__(cls)
                    instance._setup()
                    cls._instance = instance
        return cls._instance

    @classmethod
    def instance(cls):
        """The single Core (same as Core())."""
        return cls()

    @classmethod
    def reset(cls):
        """Forget the instance so the next call builds a new one (tests only)."""
        with cls._lock:
            cls._instance = None

    def _setup(self):
        self.version = config.APP_VERSION
        self.started_at = datetime.now()
        self.db_settings = config.MYSQL  # same dict, so a password typed at start-up is used
        self.backup_dir = config.BACKUP_DIR
        self.calc = CalculationService()
        self.reports = ReportChartService(self.calc)

    # settings
    def configure(self, db_settings=None, backup_dir=None):
        """Change the database settings or backup folder (before serving requests)."""
        if db_settings:
            self.db_settings = dict(db_settings)
        if backup_dir:
            self.backup_dir = backup_dir
        return self

    def new_database(self):
        """A DatabaseManager (own connection) for one request or one piece of work."""
        return DatabaseManager(self.db_settings, backup_dir=self.backup_dir)

    # one request
    def build(self, session, db):
        """Models and controllers for one request, all sharing one database connection."""
        users, health = UserModel(db), HealthRecordModel(db)
        engagement_model = EngagementModel(db)
        engagement = EngagementController(session, users, health, engagement_model, self.calc, db)
        return SimpleNamespace(
            users=users, health_model=health, engagement_model=engagement_model,
            auth=AuthController(session, users, health, self.calc, db),
            health=HealthController(session, users, health, self.calc, db, engagement),
            insight=InsightController(session, users, health, self.calc, db,
                                      engagement_model, engagement, self.reports),
            history=HistoryController(session, users, health, self.calc, db, engagement),
            engagement=engagement)

    # status (used by the /health page and the Docker health check)
    def uptime_seconds(self):
        """Seconds since the Core was created."""
        return int((datetime.now() - self.started_at).total_seconds())

    def health_check(self):
        """Is the app running and can it reach the database?"""
        database_ok = True
        db = self.new_database()
        try:
            db.fetch_one("SELECT 1 AS ok")
        except Exception:  # any failure means 'not reachable'
            database_ok = False
        finally:
            db.close()
        return {"status": "ok" if database_ok else "degraded", "database": database_ok,
                "version": self.version, "uptime_seconds": self.uptime_seconds()}
