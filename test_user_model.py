"""UserModel: accounts, password hashing, lockout, profile and targets (FR-01, FR-02, FR-03, FR-10)."""
import unittest
from datetime import datetime, timedelta

import config
from models.user_profile import DuplicateUsernameError, UserModel
from tests.support import DatabaseTestCase, PASSWORD


class TestUserModel(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack(login=False)
        self.users = UserModel(self.s.db)

    def register(self, name=None, password=PASSWORD):
        return self.users.register_user(name or self.s.username, password, "Test User", "t@example.com")

    def test_register_creates_user_and_default_targets(self):
        uid = self.register()
        profile = self.users.get_profile(uid)
        self.assertEqual(profile["username"], self.s.username)
        self.assertEqual(self.users.get_targets(uid)["steps"], config.DEFAULT_TARGETS["steps"])

    def test_password_is_stored_as_a_salted_hash(self):
        uid = self.register()
        row = self.s.db.fetch_one("SELECT password_hash, salt FROM users WHERE user_id = %s", (uid,))
        self.assertNotIn(PASSWORD, row["password_hash"])
        self.assertEqual(len(row["salt"]), 32)
        self.assertEqual(len(row["password_hash"]), 64)

    def test_two_users_with_the_same_password_get_different_salts_and_hashes(self):
        a, b = self.register(), self.register(self.s.username + "x")
        rows = {r["user_id"]: r for r in self.s.db.fetch_all("SELECT user_id, password_hash, salt FROM users")}
        self.assertNotEqual(rows[a]["salt"], rows[b]["salt"])
        self.assertNotEqual(rows[a]["password_hash"], rows[b]["password_hash"])

    def test_duplicate_username_ignores_case(self):
        self.register()
        with self.assertRaises(DuplicateUsernameError):
            self.register(self.s.username.upper())
        self.assertTrue(self.users.username_exists(self.s.username.upper()))

    def test_registration_is_all_or_nothing(self):
        self.register()
        with self.assertRaises(DuplicateUsernameError):
            self.register()
        rows = self.s.db.fetch_all("SELECT target_id FROM targets WHERE user_id IN "
                                   "(SELECT user_id FROM users WHERE username = %s)", (self.s.username,))
        self.assertEqual(len(rows), 1)

    def test_authenticate_success_and_failures(self):
        uid = self.register()
        self.assertEqual(self.users.authenticate(self.s.username, PASSWORD).status, "ok")
        self.assertEqual(self.users.authenticate(self.s.username, "wrong").status, "invalid")
        self.assertEqual(self.users.authenticate("nobody_here", PASSWORD).status, "invalid")
        self.assertEqual(self.users.authenticate(self.s.username, PASSWORD).user_id, uid)

    def test_five_failures_lock_the_account_even_for_the_right_password(self):
        self.register()
        for _ in range(4):
            self.assertEqual(self.users.authenticate(self.s.username, "bad").status, "invalid")
        self.assertEqual(self.users.authenticate(self.s.username, "bad").status, "locked")
        locked = self.users.authenticate(self.s.username, PASSWORD)
        self.assertEqual(locked.status, "locked")
        self.assertGreater(locked.remaining_seconds, 0)

    def test_lock_ends_after_five_minutes(self):
        self.register()
        for _ in range(5):
            self.users.authenticate(self.s.username, "bad")
        too_soon = datetime.now() + timedelta(minutes=4)
        later = datetime.now() + timedelta(minutes=5, seconds=3)
        self.assertEqual(self.users.authenticate(self.s.username, PASSWORD, now=too_soon).status, "locked")
        self.assertEqual(self.users.authenticate(self.s.username, PASSWORD, now=later).status, "ok")

    def test_success_resets_the_failure_counter(self):
        uid = self.register()
        for _ in range(3):
            self.users.authenticate(self.s.username, "bad")
        self.users.authenticate(self.s.username, PASSWORD)
        row = self.s.db.fetch_one("SELECT failed_attempts FROM users WHERE user_id = %s", (uid,))
        self.assertEqual(row["failed_attempts"], 0)

    def test_update_profile_keeps_values_that_are_not_given(self):
        uid = self.register()
        self.users.update_profile(uid, age=30, gender="Male", height_cm=180, activity_level="High")
        self.users.update_profile(uid, age=31)
        profile = self.users.get_profile(uid)
        self.assertEqual((profile["age"], profile["height_cm"], profile["activity_level"]), (31, 180, "High"))

    def test_profile_never_contains_the_hash(self):
        profile = self.users.get_profile(self.register())
        self.assertNotIn("password_hash", profile)
        self.assertNotIn("salt", profile)

    def test_change_password(self):
        uid = self.register()
        self.assertFalse(self.users.change_password(uid, "wrong", "NewPass12"))
        self.assertTrue(self.users.change_password(uid, PASSWORD, "NewPass12"))
        self.assertEqual(self.users.authenticate(self.s.username, "NewPass12").status, "ok")
        self.assertEqual(self.users.authenticate(self.s.username, PASSWORD).status, "invalid")

    def test_targets_apply_from_their_date(self):
        uid = self.register()
        self.users.save_targets(uid, 5000, 20, 1500, 7.0, "2026-01-01")
        self.users.save_targets(uid, 9000, 40, 2500, 8.0, "2026-06-01")
        self.assertEqual(self.users.get_targets(uid, "2026-03-01")["steps"], 5000)
        self.assertEqual(self.users.get_targets(uid, "2026-07-01")["steps"], 9000)
        self.assertEqual(self.users.get_targets(uid, "2025-01-01")["steps"], 5000)  # before the first row: the oldest

    def test_saving_targets_twice_on_one_day_replaces_the_row(self):
        uid = self.register()
        self.users.save_targets(uid, 9000, 40, 2500, 8.0, "2026-06-01")
        self.users.save_targets(uid, 9500, 40, 2500, 8.0, "2026-06-01")
        rows = [r for r in self.users.list_targets(uid) if r["effective_from"] == "2026-06-01"]
        self.assertEqual([r["steps"] for r in rows], [9500])

    def test_reset_targets_restores_the_defaults(self):
        uid = self.register()
        self.users.save_targets(uid, 9000, 40, 2500, 8.0)
        self.users.reset_targets(uid)
        self.assertEqual(self.users.get_targets(uid)["water_ml"], config.DEFAULT_TARGETS["water_ml"])

    def test_list_targets_is_oldest_first(self):
        uid = self.register()
        self.users.save_targets(uid, 5000, 20, 1500, 7.0, "2026-02-01")
        dates = [r["effective_from"] for r in self.users.list_targets(uid)]
        self.assertEqual(dates, sorted(dates))

    def test_streak_settings(self):
        uid = self.register()
        self.users.set_streak_criterion(uid, "steps_70")
        self.users.set_last_milestone(uid, 7)
        profile = self.users.get_profile(uid)
        self.assertEqual((profile["streak_criterion"], profile["last_milestone"]), ("steps_70", 7))


if __name__ == "__main__":
    unittest.main()
