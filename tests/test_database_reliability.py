"""Reliability tests (NFR-04): integrity, invalid input, backup, forced close.

The MySQL adaptation of the NFR-04 procedure: "delete the database file"
becomes dropping the database, because backups are JSON table dumps restored
into a fresh schema. All four success criteria are exercised for real.
"""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

from tests.fixtures import BaseDbTest, test_settings

REPO_ROOT = Path(__file__).resolve().parents[1]

INVALID_POSTS = (
    ("/login", {"username": "'; DROP TABLE users;--", "password": "' OR 1=1--"}),
    ("/register", {"username": "!!!", "password": "1", "confirm": "2",
                   "full_name": "", "email": "nope"}),
    ("/log/steps", {"date": "not-a-date", "steps": "abc"}),
    ("/log/exercise", {"date": "2026-13-45", "type": "???", "minutes": "-3",
                       "intensity": "Extreme", "note": "x" * 500}),
    ("/log/water", {"date": "", "amount": "-100"}),
    ("/log/water", {"date": "", "quick": "999999"}),
    ("/log/sleep", {"date": "", "mode": "hours", "hours": "999"}),
    ("/log/sleep", {"date": "", "mode": "times", "bed_time": "25:99",
                    "wake_time": "aa"}),
    ("/log/weight", {"date": "", "weight": "abc"}),
    ("/log/calories", {"type": "Nope", "minutes": "x", "intensity": "Nope"}),
    ("/targets", {"steps": "abc", "active_minutes": "99999", "water_ml": "-1",
                  "sleep_hours": "sleep"}),
    ("/profile", {"age": "200", "gender": "Robot", "height": "5", "weight": "9999",
                  "activity": "Wild"}),
    ("/profile/password", {"old": "x", "new": "1", "confirm": "2"}),
    ("/goals", {"goal_type": "bogus", "target": "abc", "deadline": "yesterday"}),
    ("/reminders", {"title": "", "time_of_day": "25:99", "repeat_choice": "weekdays",
                    "category": "Chaos"}),
    ("/achievements/criterion", {"criterion": "whatever"}),
    ("/challenge/accept", {}),
    ("/challenge/skip", {}),
)

MAIN_PAGES = ("/", "/log/steps", "/log/exercise", "/log/water", "/log/sleep",
              "/log/weight", "/log/calories", "/targets", "/profile", "/goals",
              "/reports", "/charts", "/history", "/reminders", "/achievements")


class RecordIntegrityTests(BaseDbTest):
    """100 records saved through the interface match the database."""

    def test_hundred_saved_records_match_input(self):
        self.signup_and_login("alice")
        expected = set()
        for index in range(100):
            amount = 100 + index
            expected.add(amount)
            result = self.post("/log/water", {"date": "", "amount": str(amount)})
            self.assertNotIn(b"must be a whole number", result.data, index)
        db, repos = self.open_repos()
        try:
            uid = self.user_id_of("alice")
            rows = db.fetch_all("SELECT amount_ml FROM water WHERE user_id = %s",
                                (uid,))
            self.assertEqual(len(rows), 100)
            self.assertEqual({row["amount_ml"] for row in rows}, expected)
        finally:
            db.close()


class InvalidInputTests(BaseDbTest):
    "No application crash (500) on invalid input in any form or page."

    def test_invalid_posts_never_crash(self):
        self.signup_and_login("alice")
        for url, data in INVALID_POSTS:
            response = self.post(url, data)
            self.assertLess(response.status_code, 500,
                            f"{url} -> {response.status_code}: {data}")

    def test_main_pages_render_without_errors(self):
        self.signup_and_login("alice")
        for url in MAIN_PAGES:
            response = self.get(url)
            self.assertEqual(response.status_code, 200, url)


class BackupRestoreTests(BaseDbTest):
    "Startup backups keep the last 3; a restore recovers every record."

    def _seed_alice_with_steps(self):
        self.signup_and_login("alice")
        for day in range(1, 6):
            past = (date.today() - timedelta(days=day)).isoformat()
            self.post("/log/steps", {"date": past, "steps": str(1000 * day)})

    def test_startup_backup_keeps_last_three(self):
        self._seed_alice_with_steps()
        db = self.core.new_database()
        try:
            for _ in range(4):
                db.create_startup_backup()
            self.assertEqual(len(db.list_backups()), 3)
        finally:
            db.close()

    def test_drop_database_and_restore_latest_backup(self):
        self._seed_alice_with_steps()
        db = self.core.new_database()
        try:
            db.create_startup_backup()
            db.drop_database()
            db.initialize_db()
            self.assertFalse(db.has_accounts())     # emptied, like a lost file
            self.assertTrue(db.restore_latest_backup())
            self.assertTrue(db.has_accounts())
            uid = self.user_id_of("alice")
            self.assertIsNotNone(uid)
            rows = db.fetch_all("SELECT step_count FROM steps WHERE user_id = %s "
                                "ORDER BY step_count", (uid,))
            self.assertEqual([r["step_count"] for r in rows],
                             [1000, 2000, 3000, 4000, 5000])
        finally:
            db.close()


class ForcedCloseTests(BaseDbTest):
    "Killing the process mid-save leaves no partial or corrupt record."

    def test_kill_during_transaction_rolls_back_completely(self):
        self.signup_and_login("victim")
        uid = self.user_id_of("victim")
        marker = Path(tempfile.mkdtemp(prefix="shft_kill_")) / "marker.txt"
        env = dict(os.environ)
        env.update({f"SHFT_MYSQL_{key.upper()}": str(value)
                    for key, value in test_settings().items()})
        process = subprocess.Popen(
            [sys.executable, str(REPO_ROOT / "tests" / "fixtures" /
                                 "killable_writer.py"),
             str(marker), str(uid), "55.5"],
            cwd=REPO_ROOT, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.time() + 20
            while not marker.exists() and time.time() < deadline:
                if process.poll() is not None:
                    self.fail(f"writer exited early: {process.stderr.read()!r}")
                time.sleep(0.1)
            self.assertTrue(marker.exists(), "writer never reached the transaction")
            os.kill(process.pid, signal.SIGKILL)   # force-close during the save
            process.wait(timeout=10)
        finally:
            if process.poll() is None:
                process.kill()

        db, repos = self.open_repos()
        try:
            rows = db.fetch_all("SELECT weight_kg FROM weights WHERE user_id = %s",
                                (uid,))
            self.assertEqual(rows, [], "half-written weight row survived the kill")
            profile = repos.users.get_profile(uid)
            self.assertNotEqual(profile["weight_kg"], 55.5)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
