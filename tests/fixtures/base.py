"""BaseDbTest: one fresh test database per test class plus client helpers.

The suite runs against a real MySQL server (same engine as production) - the
CI workflow provides one through a service container; locally use
``docker compose up -d db`` or set SHFT_MYSQL_* to a test server. The
database is dropped and rebuilt in setUpClass, so test classes are
independent and order does not matter (NFR-05: testable code).
"""
import os
import shutil
import tempfile
import unittest

import config
from app import create_app
from core import Core
from repositories.factory import RepositoryFactory

TEST_DATABASE = os.environ.get("SHFT_TEST_DATABASE", "shft_test")


def test_settings():
    """MySQL settings pointing at the dedicated test database."""
    settings = dict(config.MYSQL)
    settings["database"] = TEST_DATABASE
    return settings


class BaseDbTest(unittest.TestCase):
    """TestCase with a rebuilt schema, an app and a logged-in client.

    The schema is dropped and rebuilt in ``setUp`` (per test method) and a
    brand-new client is created, so every method starts from a truly fresh
    database and an anonymous session - test order and shared usernames can
    never leak state between tests (NFR-05: testable code).
    """

    csrf = "unit-test-token"
    password = "Passw0rd1"

    # lifecycle
    @classmethod
    def setUpClass(cls):
        """Create the app, the core and the backup folder for the class."""
        cls.backup_dir = tempfile.mkdtemp(prefix="shft_backups_")
        cls.core = Core.configure(db_settings=test_settings(),
                                  backup_dir=cls.backup_dir)
        cls.app = create_app(cls.core)
        cls.app.config.update(TESTING=True, PROPAGATE_EXCEPTIONS=False)

    def setUp(self):
        """Rebuild the schema and start a clean client for this method."""
        db = self.core.new_database()
        try:
            db.drop_database()
            db.initialize_db()
        finally:
            db.close()
        self.client = self.app.test_client()

    @classmethod
    def tearDownClass(cls):
        """Drop the singleton and the temporary backup folder."""
        Core.reset()
        shutil.rmtree(cls.backup_dir, ignore_errors=True)

    # data access for assertions
    @classmethod
    def open_repos(cls):
        """(database, repositories) for direct checks; caller closes db."""
        db = cls.core.new_database()
        return db, RepositoryFactory(db).create_all()

    @classmethod
    def user_id_of(cls, username):
        """The user_id of an account, or None."""
        db = cls.core.new_database()
        try:
            row = db.fetch_one("SELECT user_id FROM users WHERE username = %s",
                               (username,))
            return row["user_id"] if row else None
        finally:
            db.close()

    # HTTP helpers (every POST carries this session's CSRF token)
    def post(self, url, data=None, client=None, follow=True):
        """POST form data with a valid CSRF token."""
        client = client or self.client
        payload = dict(data or {})
        with client.session_transaction() as session:
            session["csrf"] = self.csrf
        payload.setdefault("csrf_token", self.csrf)
        return client.post(url, data=payload, follow_redirects=follow)

    def get(self, url, client=None, **params):
        """GET a page."""
        client = client or self.client
        return client.get(url, query_string=params)

    def register(self, username, password=None, full_name="Test User",
                 email="", client=None, follow=True):
        """Create an account through the interface (FR-01)."""
        return self.post("/register", {"username": username,
                                       "password": password or self.password,
                                       "confirm": password or self.password,
                                       "full_name": full_name, "email": email},
                         client=client, follow=follow)

    def login(self, username, password=None, client=None):
        """Log in through the interface (FR-02)."""
        return self.post("/login", {"username": username,
                                    "password": password or self.password},
                         client=client)

    def signup_and_login(self, username, client=None):
        """Register (ignoring an existing account) and log in."""
        self.register(username, client=client)
        return self.login(username, client=client)
