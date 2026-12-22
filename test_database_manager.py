"""DatabaseManager: schema, transactions, backups and restore (NFR-04 reliability)."""
import json
import tempfile
import unittest
from pathlib import Path

from db_manager import DatabaseManager, DuplicateKeyError, ServerUnavailableError
from tests.support import DatabaseTestCase, day, load_fixture


class TestSchema(DatabaseTestCase):
    def setUp(self):
        self.db = self.core.new_database()
        self.addCleanup(self.db.close)

    def test_the_schema_has_thirteen_tables(self):
        rows = self.db.fetch_all("SELECT table_name AS name FROM information_schema.tables "
                                 "WHERE table_schema = DATABASE()")
        self.assertEqual(len(rows), 13)

    def test_reference_data_is_seeded(self):
        self.assertEqual(len(self.db.fetch_all("SELECT * FROM exercise_types")), 6)
        self.assertEqual(len(self.db.fetch_all("SELECT * FROM badges")), 7)

    def test_initializing_twice_changes_nothing(self):
        self.db.initialize_db()
        self.assertEqual(len(self.db.fetch_all("SELECT * FROM exercise_types")), 6)
        self.assertEqual(len(self.db.fetch_all("SELECT * FROM badges")), 7)

    def test_an_older_database_gets_the_new_column(self):
        self.db.execute("ALTER TABLE users DROP COLUMN last_milestone")
        self.db.initialize_db()
        found = self.db.fetch_one("SELECT 1 AS x FROM information_schema.columns WHERE table_schema = DATABASE() "
                                  "AND table_name = 'users' AND column_name = 'last_milestone'")
        self.assertIsNotNone(found)

    def test_dates_and_numbers_come_back_as_plain_values(self):
        s = self.stack()
        s.complete_profile()
        s.health.save_steps("", "100")
        row = s.db.fetch_one("SELECT date FROM steps WHERE user_id = %s", (s.uid,))
        self.assertEqual(row["date"], day())
        self.assertIsInstance(row["date"], str)

    def test_check_constraints_reject_impossible_values(self):
        s = self.stack()
        with self.assertRaises(Exception):
            s.db.execute("INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, %s)", (s.uid, day(), 999999))

    def test_a_duplicate_key_has_its_own_error(self):
        s = self.stack()
        s.db.execute("INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, %s)", (s.uid, day(), 1))
        with self.assertRaises(DuplicateKeyError):
            s.db.execute("INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, %s)", (s.uid, day(), 2))

    def test_an_unreachable_server_has_its_own_error(self):
        broken = DatabaseManager({**self.settings, "port": 1, "host": "127.0.0.1"})
        with self.assertRaises(ServerUnavailableError):
            broken.fetch_one("SELECT 1")

    def test_a_database_name_must_be_safe(self):
        with self.assertRaises(Exception):
            DatabaseManager({**self.settings, "database": "bad name; DROP"}).initialize_db()


class TestTransactions(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()

    def count(self):
        return self.s.db.fetch_one("SELECT COUNT(*) AS n FROM steps WHERE user_id = %s", (self.s.uid,))["n"]

    def test_commit_on_success(self):
        with self.s.db.transaction():
            self.s.db.execute("INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, 1)", (self.s.uid, day()))
        self.assertEqual(self.count(), 1)

    def test_rollback_on_error_leaves_nothing_half_written(self):
        with self.assertRaises(RuntimeError):
            with self.s.db.transaction():
                self.s.db.execute("INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, 1)", (self.s.uid, day()))
                raise RuntimeError("stop here")
        self.assertEqual(self.count(), 0)

    def test_a_nested_transaction_is_part_of_the_outer_one(self):
        with self.assertRaises(RuntimeError):
            with self.s.db.transaction():
                with self.s.db.transaction():
                    self.s.db.execute("INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, 1)",
                                      (self.s.uid, day()))
                raise RuntimeError("outer fails")
        self.assertEqual(self.count(), 0)

    def test_a_failed_registration_creates_no_half_account(self):
        self.s.auth.register("x" * 5, "Passw0rd1", "Passw0rd1", "X")
        again = self.s.auth.register("x" * 5, "Passw0rd1", "Passw0rd1", "X")
        self.assertFalse(again.ok)
        users = self.s.db.fetch_all("SELECT user_id FROM users WHERE username = %s", ("x" * 5,))
        targets = self.s.db.fetch_all("SELECT target_id FROM targets WHERE user_id = %s", (users[0]["user_id"],))
        self.assertEqual((len(users), len(targets)), (1, 1))


class TestBackups(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.s.complete_profile()
        self.folder = Path(tempfile.mkdtemp(prefix="shft_bk_"))
        self.db = DatabaseManager(self.settings, backup_dir=self.folder)
        self.addCleanup(self.db.close)

    def test_a_backup_file_holds_the_data_as_json(self):
        path = self.db.create_startup_backup()
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertIn(self.s.username, [u["username"] for u in data["users"]])
        self.assertEqual(list(self.folder.glob("*.part")), [])

    def test_only_the_last_three_backups_are_kept(self):
        for _ in range(5):
            self.db.create_startup_backup(keep_last=3)
        self.assertEqual(len(self.db.list_backups()), 3)

    def test_the_newest_backup_comes_first(self):
        for _ in range(3):
            self.db.create_startup_backup()
        names = [p.name for p in self.db.list_backups()]
        self.assertEqual(names, sorted(names, reverse=True))

    def test_restore_brings_back_every_record(self):
        load_fixture(self.s)
        before = {t: len(self.s.db.fetch_all(f"SELECT * FROM {t}")) for t in ("users", "steps", "exercises", "water", "sleep", "weights")}
        self.db.create_startup_backup()
        for table in ("steps", "exercises", "water", "sleep", "weights"):
            self.s.db.execute(f"DELETE FROM {table}")
        self.assertTrue(self.db.restore_latest_backup())
        after = {t: len(self.s.db.fetch_all(f"SELECT * FROM {t}")) for t in before}
        self.assertEqual(before, after)
        again = self.s.history.list_history("steps").data["rows"]
        self.assertEqual(len(again), 6)

    def test_restore_without_a_backup_does_nothing(self):
        empty = DatabaseManager(self.settings, backup_dir=Path(tempfile.mkdtemp(prefix="shft_none_")))
        self.addCleanup(empty.close)
        self.assertFalse(empty.restore_latest_backup())


if __name__ == "__main__":
    unittest.main()
