"""DatabaseManager: the only place that talks to MySQL (Model layer, MVC).

Responsibilities (Phase 3, section 4.1.2): open the connection, create the
database and tables, run parameterized queries inside transactions, create
startup backups (keeping the last 3) and restore a backup (NFR-04).
"""
import json
import logging
import re
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import mysql.connector
from mysql.connector import errorcode

import config

log = logging.getLogger(__name__)

# Parent tables come before the tables that reference them (backup order).
TABLES = ("users", "exercise_types", "badges", "targets", "steps", "exercises",
          "water", "sleep", "weights", "goals", "reminders", "user_badges",
          "challenges")


class DuplicateKeyError(Exception):
    """A UNIQUE value (such as a username) already exists."""


class AccessDeniedError(Exception):
    """MySQL rejected the user name or password."""


class ServerUnavailableError(Exception):
    """No MySQL server answered at the configured host and port."""


def _plain(value):
    """Turn MySQL types into the plain strings and numbers the rest of the app uses."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):  # SUM() results
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def _statements(path):
    """Split a .sql file into single statements (comment lines removed)."""
    lines = [line.split(" -- ")[0] for line in Path(path).read_text(encoding="utf-8").splitlines()
             if not line.lstrip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


class DatabaseManager:
    """Thin wrapper around MySQL with transactions, backups and restore."""

    def __init__(self, settings=None, backup_dir=config.BACKUP_DIR,
                 schema_path=config.SCHEMA_PATH,
                 reference_path=config.REFERENCE_DATA_PATH):
        """Configure the manager: settings, backup folder and SQL paths."""
        self.settings = dict(settings or config.MYSQL)
        if not re.fullmatch(r"\w+", self.settings["database"]):
            raise ValueError("The database name may only use letters, digits and underscores.")
        self.backup_dir = Path(backup_dir)
        self.schema_path = Path(schema_path)
        self.reference_path = Path(reference_path)
        self._conn = None
        self._depth = 0

    # connection
    @staticmethod
    def _open(settings):
        """Open one pooled MySQL connection with the project's defaults."""
        try:
            # This collation exists in both MySQL and MariaDB (XAMPP).
            return mysql.connector.connect(autocommit=True, charset="utf8mb4",
                                           collation="utf8mb4_general_ci", **settings)
        except mysql.connector.Error as exc:
            if exc.errno in (errorcode.ER_ACCESS_DENIED_ERROR, 1698):
                raise AccessDeniedError(str(exc)) from exc
            if exc.errno in (errorcode.CR_CONN_HOST_ERROR, errorcode.CR_CONNECTION_ERROR):
                raise ServerUnavailableError(str(exc)) from exc
            raise

    def connect(self):
        """Open the connection (once)."""
        if self._conn is None:
            self._conn = self._open(self.settings)
        return self._conn

    def close(self):
        """Close the connection."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _on_server(self, sql):
        """Run one statement without selecting a database (create or drop it)."""
        settings = {k: v for k, v in self.settings.items() if k != "database"}
        conn = self._open(settings)
        try:
            conn.cursor().execute(sql)
        finally:
            conn.close()

    def initialize_db(self):
        """Create the database and all tables (safe to repeat) and seed reference data."""
        self._on_server(f"CREATE DATABASE IF NOT EXISTS `{self.settings['database']}` "
                        "CHARACTER SET utf8mb4")
        for path in (self.schema_path, self.reference_path):
            for statement in _statements(path):
                self.execute(statement)
        self._migrate()

    def _migrate(self):
        """Apply additive schema upgrades to databases created by older versions."""
        try:
            self.execute("ALTER TABLE users ADD COLUMN streak_milestone INT "
                         "NOT NULL DEFAULT 0")
        except mysql.connector.Error as exc:  # 1060 = duplicate column
            if exc.errno != 1060:
                raise

    def drop_database(self):
        """Delete the whole database (used by seed_data.py --reset and tests)."""
        self.close()
        self._on_server(f"DROP DATABASE IF EXISTS `{self.settings['database']}`")

    # queries
    def execute(self, sql, params=()):
        """Run one parameterized statement and return the cursor."""
        cursor = self.connect().cursor(dictionary=True, buffered=True)
        try:
            cursor.execute(sql, tuple(params))
        except mysql.connector.IntegrityError as exc:
            if exc.errno == errorcode.ER_DUP_ENTRY:
                raise DuplicateKeyError(str(exc)) from exc
            raise
        return cursor

    def insert(self, sql, params=()):
        """Run an INSERT and return the new row id."""
        return self.execute(sql, params).lastrowid

    def fetch_one(self, sql, params=()):
        """Fetch one row as a dict, or None."""
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql, params=()):
        """Fetch all rows as dicts."""
        return [{k: _plain(v) for k, v in row.items()}
                for row in self.execute(sql, params).fetchall()]

    @contextmanager
    def transaction(self):
        """Atomic block: COMMIT on success, ROLLBACK on any exception.

        Nested use is allowed; only the outermost block commits or rolls back.
        """
        conn = self.connect()
        outermost = self._depth == 0
        if outermost:
            conn.start_transaction()
        self._depth += 1
        try:
            yield self
        except BaseException:
            self._depth -= 1
            if outermost:
                conn.rollback()
            raise
        else:
            self._depth -= 1
            if outermost:
                conn.commit()

    # backups (NFR-04)
    def has_accounts(self):
        """True once at least one user has registered."""
        return self.fetch_one("SELECT 1 AS x FROM users LIMIT 1") is not None

    def create_startup_backup(self, keep_last=config.BACKUPS_TO_KEEP):
        """Save every table to a JSON file in backups/ and keep only the newest N.

        Skipped while there are no accounts, so that an emptied database never
        pushes the good backups out. The file is written to a temporary name
        first, so a crash can never leave a half-written backup behind.
        """
        if not self.has_accounts():
            return None
        data = {table: self.fetch_all(f"SELECT * FROM `{table}`") for table in TABLES}
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = self.backup_dir / f"shft_{stamp}.json"
        partial = target.with_suffix(".part")
        partial.write_text(json.dumps(data), encoding="utf-8")
        partial.replace(target)  # never leaves a half-written backup behind
        for old in self.list_backups()[keep_last:]:
            old.unlink()
        return target

    def list_backups(self):
        """Backup files, newest first."""
        if not self.backup_dir.exists():
            return []
        return sorted(self.backup_dir.glob("shft_*.json"), reverse=True)

    def restore_latest_backup(self):
        """Replace all data with the newest backup. True on success."""
        backups = self.list_backups()
        if not backups:
            return False
        data = json.loads(backups[0].read_text(encoding="utf-8"))
        with self.transaction():
            for table in reversed(TABLES):
                self.execute(f"DELETE FROM `{table}`")
            for table in TABLES:
                for row in data.get(table, []):
                    columns = ", ".join(f"`{name}`" for name in row)
                    marks = ", ".join(["%s"] * len(row))
                    self.execute(f"INSERT INTO `{table}` ({columns}) VALUES ({marks})",
                                 row.values())
        return True
