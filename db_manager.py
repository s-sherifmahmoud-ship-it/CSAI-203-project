"""DatabaseManager: the only place that talks to SQLite (Model layer, MVC).

Responsibilities (Phase 3, section 4.1.2): open the connection, create the
schema, run parameterized queries inside transactions, create startup
backups (keeping the last 3) and restore a backup.
"""
import logging
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import config

log = logging.getLogger(__name__)


class DatabaseManager:
    """Thin wrapper around sqlite3 with transactions, backups and restore."""

    def __init__(self, db_path=config.DB_PATH, backup_dir=config.BACKUP_DIR,
                 schema_path=config.SCHEMA_PATH,
                 reference_path=config.REFERENCE_DATA_PATH):
        self.db_path = str(db_path)
        self.backup_dir = Path(backup_dir)
        self.schema_path = Path(schema_path)
        self.reference_path = Path(reference_path)
        self._conn = None
        self._depth = 0

    # connection
    @property
    def in_memory(self):
        """True when the database lives only in memory (used by tests)."""
        return self.db_path == ":memory:"

    def connect(self):
        """Open the connection (creating the data folder if needed)."""
        if self._conn is None:
            if not self.in_memory:
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            # isolation_level=None -> we control BEGIN/COMMIT ourselves.
            self._conn = sqlite3.connect(self.db_path, isolation_level=None)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON")
        return self._conn

    def close(self):
        """Close."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def initialize_db(self):
        """Create all tables (idempotent) and seed reference data."""
        conn = self.connect()
        for path in (self.schema_path, self.reference_path):
            conn.executescript(Path(path).read_text(encoding="utf-8"))
        conn.execute("PRAGMA foreign_keys = ON")

    # queries
    def execute(self, sql, params=()):
        """Run one parameterized statement and return the cursor."""
        return self.connect().execute(sql, tuple(params))

    def insert(self, sql, params=()):
        """Run an INSERT and return the new row id."""
        return self.execute(sql, params).lastrowid

    def fetch_one(self, sql, params=()):
        """Fetch one."""
        row = self.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def fetch_all(self, sql, params=()):
        """Fetch all."""
        return [dict(r) for r in self.execute(sql, params).fetchall()]

    @contextmanager
    def transaction(self):
        """Atomic block: COMMIT on success, ROLLBACK on any exception.

        Nested use is allowed; only the outermost block commits or rolls back.
        """
        conn = self.connect()
        outermost = self._depth == 0
        if outermost:
            conn.execute("BEGIN")
        self._depth += 1
        try:
            yield self
        except BaseException:
            self._depth -= 1
            if outermost:
                conn.execute("ROLLBACK")
            raise
        else:
            self._depth -= 1
            if outermost:
                conn.execute("COMMIT")

    # backups (NFR-04)
    def create_startup_backup(self, keep_last=config.BACKUPS_TO_KEEP):
        """Copy the database file to backups/ and keep only the newest N."""
        if self.in_memory or not Path(self.db_path).exists():
            return None
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = self.backup_dir / f"shft_{stamp}.db"
        # Make sure nothing is half-written before copying.
        if self._conn is not None:
            self._conn.execute("PRAGMA wal_checkpoint(FULL)")
        shutil.copy2(self.db_path, target)
        for old in self.list_backups()[keep_last:]:
            old.unlink()
        return target

    def list_backups(self):
        """Backup files, newest first."""
        if not self.backup_dir.exists():
            return []
        return sorted(self.backup_dir.glob("shft_*.db"), reverse=True)

    def restore_latest_backup(self):
        """Replace the database file with the newest backup. True on success."""
        backups = self.list_backups()
        if not backups:
            return False
        self.close()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(backups[0], self.db_path)
        return True
