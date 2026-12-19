"""Account tests: registration, login, lockout, hashing, isolation (NFR-02).

Covers FR-01/FR-02 plus all four NFR-02 checks: hashed passwords with a
unique salt, SQL-injection strings failing, zero cross-user record access,
and the 5-attempt / 5-minute lockout (6th attempt rejected even with the
correct password). Also measures start-to-login for NFR-01.
"""
import time
import unittest
from datetime import date

import config
from app import create_app
from tests.fixtures import BaseDbTest

INJECTION_PAYLOADS = ("' OR '1'='1", "admin'--", "' OR 1=1 -- ", "' UNION SELECT 1--")


class RegistrationTests(BaseDbTest):
    """FR-01 through the interface."""

    def test_register_creates_account_with_default_targets(self):
        # follow=False keeps the raw 302; following would land on the
        # login page and mask the redirect.
        result = self.register("alice", follow=False)
        self.assertEqual(result.status_code, 302)
        db, repos = self.open_repos()
        try:
            self.assertTrue(repos.users.username_exists("alice"))
            uid = self.user_id_of("alice")
            targets = repos.users.get_targets(uid, config.EARLIEST_DATE)
            self.assertEqual(targets["steps"], config.DEFAULT_TARGETS["steps"])
        finally:
            db.close()

    def test_duplicate_username_rejected(self):
        self.register("alice")
        result = self.register("alice")
        self.assertIn(b"Username already exists", result.data)

    def test_invalid_registration_names_each_field(self):
        result = self.register("bob", password="weak", full_name="")
        self.assertIn(b"Password must be at least 8 characters", result.data)
        self.assertIn(b"Full name is required", result.data)

    def test_passwords_stored_as_salted_hashes_not_plaintext(self):
        """NFR-02 check 1: 0 plain-text passwords, unique salt per user."""
        self.register("alice")
        self.register("bobby")
        db, repos = self.open_repos()
        try:
            rows = db.fetch_all(
                "SELECT username, password_hash, salt FROM users "
                "WHERE username IN ('alice', 'bobby')")
            self.assertEqual(len(rows), 2)
            salts = set()
            for row in rows:
                self.assertNotIn("Passw0rd1", row["password_hash"])
                self.assertNotEqual(row["password_hash"], "Passw0rd1")
                self.assertEqual(len(row["password_hash"]), 64)   # sha256 hex
                self.assertEqual(len(row["salt"]), 32)             # 16 bytes hex
                salts.add(row["salt"])
                self.assertEqual(repos.users.hash_password("Passw0rd1",
                                                           row["salt"]),
                                 row["password_hash"])  # verifiable round-trip
            self.assertEqual(len(salts), 2)  # unique salt per user
        finally:
            db.close()


class LoginLockoutTests(BaseDbTest):
    """FR-02 and NFR-02 checks 2 and 4."""

    def test_wrong_password_shows_generic_error(self):
        self.register("alice")
        result = self.login("alice", "WrongPass1")
        self.assertIn(b"Invalid username or password", result.data)
        self.assertNotIn(b"Signed in as", result.data)

    def test_sql_injection_strings_fail_to_log_in(self):
        """NFR-02 check 2: injection payloads never authenticate."""
        self.register("alice")
        for payload in INJECTION_PAYLOADS:
            result = self.login(payload, payload)
            self.assertNotIn(b"Signed in as", result.data, payload)
            result = self.login("alice", payload)
            self.assertNotIn(b"Signed in as", result.data, payload)

    def test_injection_strings_fail_registration_and_fields(self):
        for payload in INJECTION_PAYLOADS:
            result = self.register(payload)
            self.assertNotIn(b"Account created", result.data, payload)
        self.signup_and_login("alice")
        result = self.post("/log/steps", {"date": "2026-01-01",
                                          "steps": "1 OR 1=1; DROP TABLE users"})
        self.assertNotIn(b"Steps saved", result.data)

    def test_lockout_after_fifth_failure_and_sixth_rejected(self):
        """NFR-02 check 4: locked for 5 minutes; correct password still fails."""
        self.register("alice")
        for attempt in range(1, 5):
            result = self.login("alice", "WrongPass1")
            self.assertIn(b"Invalid username or password", result.data, attempt)
        result = self.login("alice", "WrongPass1")   # 5th failure locks
        self.assertIn(b"locked", result.data.lower())
        result = self.login("alice", "Passw0rd1")    # 6th: correct but locked
        self.assertIn(b"locked", result.data.lower())
        self.assertNotIn(b"Signed in as", result.data)
        db, repos = self.open_repos()
        try:
            row = db.fetch_one("SELECT failed_attempts, lock_until FROM users "
                               "WHERE username = 'alice'")
            self.assertGreaterEqual(row["failed_attempts"], 5)
            self.assertIsNotNone(row["lock_until"])
        finally:
            db.close()


class CrossUserTests(BaseDbTest):
    """NFR-02 check 3: zero records of one user retrievable by another."""

    def test_records_of_one_user_invisible_and_untouchable_by_another(self):
        self.signup_and_login("alice")
        result = self.post("/log/steps", {"date": "", "steps": "4321"})
        self.assertIn(b"Steps saved", result.data)
        db, repos = self.open_repos()
        try:
            alice_id = self.user_id_of("alice")
            alice_steps = db.fetch_one("SELECT step_id FROM steps WHERE user_id = %s",
                                       (alice_id,))
        finally:
            db.close()

        other = self.app.test_client()          # second browser: bob
        self.signup_and_login("bobby", client=other)
        page = self.get("/history", kind="steps", client=other)
        self.assertNotIn(b"4,321", page.data)   # bob cannot see alice's record
        goals = self.get("/goals", client=other)
        self.assertNotIn(b"alice", goals.data)

        # bob tries to delete and edit alice's row by id
        deleted = self.post(f"/history/steps/{alice_steps['step_id']}/delete",
                            client=other)
        self.assertIn(b"does not exist", deleted.data)
        edited = self.post(f"/history/steps/{alice_steps['step_id']}",
                           {"date": "2026-01-01", "steps": "1"}, client=other)
        self.assertIn(b"does not exist", edited.data)
        db, repos = self.open_repos()
        try:
            row = repos.health.get_steps(alice_id, date.today().isoformat())
            self.assertEqual(row, 4321)         # unchanged
        finally:
            db.close()


class StartPerformanceTests(BaseDbTest):
    """NFR-01: application start to login screen <= 5 seconds."""

    def test_profile_edit_saves_and_recalculates_bmi(self):
        """FR-03: profile save stores the fields and refreshes BMI."""
        self.signup_and_login("alice")
        result = self.post("/profile", {"age": "28", "gender": "Female",
                                        "height": "170", "weight": "65",
                                        "activity": "Moderate"})
        self.assertIn(b"Profile saved. BMI: 22.5 (Normal)", result.data)
        db, repos = self.open_repos()
        try:
            uid = self.user_id_of("alice")
            profile = repos.users.get_profile(uid)
            self.assertEqual(profile["age"], 28)
            self.assertEqual(profile["height_cm"], 170.0)
            self.assertEqual(profile["gender"], "Female")
            self.assertEqual(profile["activity_level"], "Moderate")
            row = db.fetch_one(
                "SELECT weight_kg, bmi, bmi_category FROM weights "
                "WHERE user_id = %s", (uid,))
            self.assertEqual(row["weight_kg"], 65.0)
            self.assertEqual(row["bmi"], 22.5)
            self.assertEqual(row["bmi_category"], "Normal")
        finally:
            db.close()

    def test_invalid_profile_values_are_rejected(self):
        self.signup_and_login("alice")
        result = self.post("/profile", {"age": "200", "gender": "Robot",
                                        "height": "5", "weight": "9999",
                                        "activity": "Wild"})
        self.assertIn(b"correct the highlighted fields", result.data)
        self.assertIn(b"Age", result.data)

    def test_start_to_login_screen_within_limit(self):
        start = time.perf_counter()
        fresh_app = create_app(self.core)
        client = fresh_app.test_client()
        response = client.get("/login")
        elapsed = time.perf_counter() - start
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(elapsed, config.PERF_LIMITS["start"],
                             f"start took {elapsed:.2f}s")
        print(f"[NFR-01] start to login screen: {elapsed:.3f}s "
              f"(limit {config.PERF_LIMITS['start']}s)")


if __name__ == "__main__":
    unittest.main()
