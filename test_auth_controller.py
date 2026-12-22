"""AuthController and NFR-02 security checks (FR-01, FR-02, FR-03)."""
import unittest

from tests.support import DatabaseTestCase, PASSWORD, load_json


class TestRegistration(DatabaseTestCase):
    def test_valid_registration(self):
        s = self.stack(login=False)
        result = s.auth.register(s.username, PASSWORD, PASSWORD, "Alex K", "a@b.com")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["username"], s.username)

    def test_every_invalid_fixture_names_the_right_field(self):
        s = self.stack(login=False)
        for case in load_json("invalid_inputs.json")["registration"]:
            result = s.auth.register(case["username"], case["password"], case["confirm"],
                                     case["full_name"], case["email"])
            self.assertFalse(result.ok, case["why"])
            self.assertIn(case["field"], result.field_errors, case["why"])

    def test_nothing_is_created_when_a_field_is_invalid(self):
        s = self.stack(login=False)
        s.auth.register("abc", "x", "y", "", "bad")
        self.assertEqual(s.db.fetch_all("SELECT user_id FROM users WHERE username = %s", ("abc",)), [])

    def test_duplicate_username(self):
        s = self.stack()
        other = self.stack(login=False)
        result = other.auth.register(s.username.upper(), PASSWORD, PASSWORD, "Other")
        self.assertFalse(result.ok)
        self.assertEqual(result.message, "Username already exists.")


class TestLoginAndSession(DatabaseTestCase):
    def test_login_and_logout(self):
        s = self.stack()
        self.assertTrue(s.session.is_logged_in)
        s.auth.logout()
        self.assertFalse(s.session.is_logged_in)

    def test_wrong_password_and_unknown_user_get_the_same_message(self):
        s = self.stack(login=False)
        s.auth.register(s.username, PASSWORD, PASSWORD, "Alex")
        message = "Invalid username or password."
        self.assertEqual(s.auth.login(s.username, "wrong").message, message)
        self.assertEqual(s.auth.login("nobody_here", "wrong").message, message)
        self.assertEqual(s.auth.login("", "").message, message)

    def test_lockout_after_five_failures_and_sixth_with_correct_password(self):
        s = self.stack(login=False)
        s.auth.register(s.username, PASSWORD, PASSWORD, "Alex")
        for _ in range(4):
            self.assertFalse(s.auth.login(s.username, "bad").ok)
        fifth = s.auth.login(s.username, "bad")
        self.assertIn("locked", fifth.message.lower())
        sixth = s.auth.login(s.username, PASSWORD)
        self.assertFalse(sixth.ok)
        self.assertGreater(sixth.data["remaining_seconds"], 0)
        self.assertFalse(s.session.is_logged_in)


class TestProfile(DatabaseTestCase):
    def test_update_computes_bmi_and_adds_a_weight_record(self):
        s = self.stack()
        result = s.complete_profile("175", "68")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["bmi"], 22.2)
        self.assertEqual(len(s.db.fetch_all("SELECT * FROM weights WHERE user_id = %s", (s.uid,))), 1)

    def test_range_errors_name_the_field_and_the_range(self):
        s = self.stack()
        result = s.auth.update_profile("12", "Male", "251", "19", "Moderate")
        self.assertFalse(result.ok)
        self.assertIn("13 and 100", result.field_errors["age"])
        self.assertIn("50", result.field_errors["height"])
        self.assertIn("20", result.field_errors["weight"])

    def test_blank_fields_keep_the_old_values(self):
        s = self.stack()
        s.complete_profile("175", "70")
        result = s.auth.update_profile("", "", "", "", "")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["height_cm"], 175)

    def test_invalid_choices(self):
        s = self.stack()
        result = s.auth.update_profile("25", "Robot", "175", "70", "Extreme")
        self.assertEqual(set(result.field_errors), {"gender", "activity"})

    def test_change_password(self):
        s = self.stack()
        self.assertFalse(s.auth.change_password("wrong", "NewPass12", "NewPass12").ok)
        self.assertFalse(s.auth.change_password(PASSWORD, "weak", "weak").ok)
        self.assertFalse(s.auth.change_password(PASSWORD, "NewPass12", "Other123").ok)
        self.assertTrue(s.auth.change_password(PASSWORD, "NewPass12", "NewPass12").ok)
        s.auth.logout()
        self.assertFalse(s.auth.login(s.username, PASSWORD).ok)
        self.assertTrue(s.auth.login(s.username, "NewPass12").ok)


class TestSecurityNfr02(DatabaseTestCase):
    """NFR-02: hashing, SQL injection, isolation between users, lockout."""

    def test_no_plain_text_passwords_and_a_unique_salt_per_user(self):
        for _ in range(3):
            self.stack()
        rows = self.stack().db.fetch_all("SELECT password_hash, salt FROM users")
        self.assertGreaterEqual(len(rows), 4)
        self.assertEqual(len({r["salt"] for r in rows}), len(rows))
        for row in rows:
            self.assertNotEqual(row["password_hash"], PASSWORD)
            self.assertNotIn(PASSWORD, row["password_hash"])

    def test_sql_injection_strings_never_log_in_or_change_data(self):
        s = self.stack()
        attacker = self.stack(login=False)
        for text in load_json("injection_strings.json"):
            self.assertFalse(attacker.auth.login(text, text).ok, text)
            self.assertFalse(attacker.auth.register(text, PASSWORD, PASSWORD, text).ok, text)
        still_there = s.db.fetch_one("SELECT COUNT(*) AS n FROM users WHERE user_id = %s", (s.uid,))
        self.assertEqual(still_there["n"], 1)

    def test_injection_text_in_free_text_fields_is_stored_as_plain_text(self):
        s = self.stack()
        s.complete_profile()
        text = "' OR '1'='1"
        self.assertTrue(s.health.save_exercise("", "Running", "30", "Light", text).ok)
        row = s.db.fetch_one("SELECT note FROM exercises WHERE user_id = %s", (s.uid,))
        self.assertEqual(row["note"], text)
        self.assertEqual(s.db.fetch_one("SELECT COUNT(*) AS n FROM users")["n"] >= 1, True)

    def test_one_user_cannot_see_another_users_records_on_any_screen(self):
        owner, other = self.stack(), self.stack()
        owner.complete_profile()
        owner.health.save_steps("", "5000")
        owner.health.save_water("", "500")
        owner.health.save_exercise("", "Running", "30", "Light")
        owner.health.save_sleep("", "hours", hours_text="8")
        owner.insight.create_goal("total_steps", "20000", self.future(30))
        owner.engagement.save_reminder("Water", "10:00", "daily", [], "Water")
        self.assertEqual(other.insight.get_day_summary().data["steps"]["current"], 0)
        self.assertEqual(other.history.list_history().data["rows"], [])
        self.assertEqual(other.insight.list_goals().data["goals"], [])
        self.assertEqual(other.engagement.list_reminders(), [])
        self.assertEqual(other.engagement.get_badges().data["earned"], [])
        self.assertIsNone(other.history.get_record("steps", 1))

    @staticmethod
    def future(days):
        from tests.support import day
        return day(days)

    def test_lockout_is_per_username(self):
        a, b = self.stack(login=False), self.stack(login=False)
        a.auth.register(a.username, PASSWORD, PASSWORD, "A")
        b.auth.register(b.username, PASSWORD, PASSWORD, "B")
        for _ in range(5):
            a.auth.login(a.username, "bad")
        self.assertFalse(a.auth.login(a.username, PASSWORD).ok)
        self.assertTrue(b.auth.login(b.username, PASSWORD).ok)


if __name__ == "__main__":
    unittest.main()
