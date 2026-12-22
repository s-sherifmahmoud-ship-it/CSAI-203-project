"""Shared helpers for the unit tests.

* DatabaseTestCase creates a throw-away MySQL database for each test class and
  drops it afterwards. When no MySQL server can be reached the class is
  skipped, so the pure tests still run anywhere.
* Stack is one registered, logged-in user with all controllers.
* load_fixture() saves the records of a tests/fixtures/*.json file.
"""
import itertools
import json
import os
import tempfile
import unittest
import uuid
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("SHFT_PBKDF2_ITERATIONS", "1000")  # fast hashing in tests

import config  # noqa: E402  (after the environment variable on purpose)
from controllers.result import Session  # noqa: E402
from core import Core  # noqa: E402
from db_manager import AccessDeniedError, DatabaseManager, ServerUnavailableError  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PASSWORD = "Passw0rd1"
_names = itertools.count(1)


def load_json(name):
    """Read a file from tests/fixtures."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def day(offset=0, anchor=None):
    """ISO date 'offset' days from the anchor (default today)."""
    return ((anchor or date.today()) + timedelta(days=offset)).isoformat()


def last_sunday():
    """The most recent Sunday before today (the end of a full, finished week)."""
    today = date.today()
    return today - timedelta(days=today.weekday() + 1)


class Stack:
    """One user (registered and logged in) with every controller, on its own connection."""

    def __init__(self, core, username=None, login=True):
        self.core = core
        self.db = core.new_database()
        self.session = Session()
        self.parts = core.build(self.session, self.db)
        self.auth, self.health, self.insight = self.parts.auth, self.parts.health, self.parts.insight
        self.history, self.engagement = self.parts.history, self.parts.engagement
        self.users, self.health_model = self.parts.users, self.parts.health_model
        self.engagement_model = self.parts.engagement_model
        self.username = username or f"user_{next(_names)}_{uuid.uuid4().hex[:4]}"
        if login:
            self.register_and_login()

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    def register_and_login(self, password=PASSWORD):
        """Create the account and log in."""
        registered = self.auth.register(self.username, password, password, "Test User")
        assert registered.ok, registered.message
        logged_in = self.auth.login(self.username, password)
        assert logged_in.ok, logged_in.message

    def complete_profile(self, height="175", weight="70"):
        """Fill in height and weight so BMI and calories work."""
        return self.auth.update_profile("25", "Male", height, weight, "Moderate")

    def close(self):
        """Close the database connection."""
        self.db.close()


def load_fixture(stack, name="sample_week.json", end=None):
    """Save every record of a fixture file; day offsets are counted back from 'end'."""
    end = end or date.today()
    stack.complete_profile()
    for entry in load_json(name)["days"]:
        when = day(entry["offset"], end)
        results = [stack.health.save_steps(when, str(entry["steps"]), "replace")]
        results += [stack.health.save_exercise(when, kind, str(minutes), intensity)
                    for kind, minutes, intensity in entry["exercise"]]
        results += [stack.health.save_water(when, str(ml)) for ml in entry["water"]]
        results.append(stack.health.save_sleep(when, "hours", hours_text=str(entry["sleep"]), replace=True))
        if entry["weight"] is not None:
            results.append(stack.health.save_weight(when, str(entry["weight"])))
        for result in results:
            assert result.ok, f"fixture {name} {when}: {result.message}"


class DatabaseTestCase(unittest.TestCase):
    """Base class: a fresh database for the class, a fresh user for each test."""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("SHFT_SKIP_DB_TESTS"):
            raise unittest.SkipTest("MySQL is not available: database tests switched off (--no-db)")
        settings = dict(config.MYSQL)
        settings["database"] = f"shft_test_{uuid.uuid4().hex[:10]}"
        setup = DatabaseManager(settings)
        try:
            setup.initialize_db()
        except (ServerUnavailableError, AccessDeniedError) as problem:
            raise unittest.SkipTest(f"MySQL is not available: {problem}")
        finally:
            setup.close()
        cls.settings = settings
        cls.backup_dir = tempfile.mkdtemp(prefix="shft_backups_")
        Core.reset()
        cls.core = Core.instance().configure(db_settings=settings, backup_dir=cls.backup_dir)
        cls.addClassCleanup(cls._drop_database)

    @classmethod
    def _drop_database(cls):
        DatabaseManager(cls.settings).drop_database()
        Core.reset()

    def stack(self, username=None, login=True):
        """A new user with controllers; the connection is closed after the test."""
        made = Stack(self.core, username, login)
        self.addCleanup(made.close)
        return made
