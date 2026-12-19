"""Core: the application-wide singleton that wires the shared machinery.

The Core is created once per process and gives every layer a single place to
obtain configuration-derived objects: fresh per-request database connections,
the repository factory and the stateless calculation services. Flask request
data (the logged-in session, per-request repositories) stays in ``flask.g``
and is rebuilt for every request, so two users can never share state.

Tests may call :meth:`Core.reset` to install a fresh instance pointed at the
test database (NFR-05: the singleton is explicit and resettable).
"""
import logging

import config
from db_manager import DatabaseManager
from repositories.factory import RepositoryFactory
from services.analytics import CalculationService

log = logging.getLogger(__name__)


class Core:
    """Singleton holder of configuration-scoped services and factories."""

    _instance = None

    def __init__(self, db_settings=None, backup_dir=None):
        """Build the shared pieces from explicit settings (or from config)."""
        self.db_settings = dict(db_settings or config.MYSQL)
        self.backup_dir = backup_dir or config.BACKUP_DIR
        self.calc = CalculationService()
        self.repository_factory = RepositoryFactory
        log.debug("Core instance created for database %s", self.db_settings.get("database"))

    # singleton protocol
    @classmethod
    def instance(cls):
        """Return the process-wide Core, creating it on first use."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def configure(cls, db_settings=None, backup_dir=None):
        """Replace the singleton with one built from the given settings (tests, CLI)."""
        cls._instance = cls(db_settings=db_settings, backup_dir=backup_dir)
        return cls._instance

    @classmethod
    def reset(cls):
        """Drop the singleton so the next :meth:`instance` call rebuilds it."""
        cls._instance = None

    # factories used per request
    def new_database(self):
        """Create a fresh DatabaseManager (one connection scope per request)."""
        return DatabaseManager(self.db_settings, backup_dir=self.backup_dir)

    def repositories_for(self, db):
        """Build the repository bundle for one database connection."""
        return self.repository_factory(db).create_all()
