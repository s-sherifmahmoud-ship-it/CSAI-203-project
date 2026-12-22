"""Input validation and record rules (NFR-03: messages name the field and the range)."""
import unittest
from datetime import date, timedelta

from controllers import record_rules as rules
from controllers import validation as v
from services.analytics import CalculationService
from tests.support import load_json

CALC = CalculationService()
TYPES = ["Walking", "Running"]


class TestNumbersAndDates(unittest.TestCase):
    def test_parse_int_accepts_numbers_with_commas_and_spaces(self):
        self.assertEqual(v.parse_int(" 8,000 ", "Steps", 0, 100000), (8000, None))

    def test_parse_int_boundaries(self):
        self.assertEqual(v.parse_int("0", "Steps", 0, 10)[0], 0)
        self.assertEqual(v.parse_int("10", "Steps", 0, 10)[0], 10)
        self.assertIsNotNone(v.parse_int("11", "Steps", 0, 10)[1])

    def test_parse_int_errors_name_the_field_and_the_range(self):
        for bad in ("abc", "1.5", "", None, "-1"):
            value, error = v.parse_int(bad, "Steps", 0, 100000)
            self.assertIsNone(value)
            self.assertIn("Steps", error)
            self.assertIn("100,000", error)

    def test_parse_float_normal_boundary_invalid(self):
        self.assertEqual(v.parse_float("7.5", "Sleep", 0.5, 24)[0], 7.5)
        self.assertEqual(v.parse_float("0.5", "Sleep", 0.5, 24)[0], 0.5)
        self.assertIsNotNone(v.parse_float("nan", "Sleep", 0.5, 24)[1])
        self.assertIsNotNone(v.parse_float("24.1", "Sleep", 0.5, 24)[1])

    def test_parse_date_blank_means_today(self):
        self.assertEqual(v.parse_date("")[0], date.today().isoformat())

    def test_parse_date_rejects_future_but_can_allow_it(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.assertIn("future", v.parse_date(tomorrow)[1])
        self.assertEqual(v.parse_date(tomorrow, allow_future=True), (tomorrow, None))

    def test_parse_date_rejects_bad_text_and_ancient_dates(self):
        self.assertIsNotNone(v.parse_date("20-11-2026")[1])
        self.assertIsNotNone(v.parse_date("2026-13-40")[1])
        self.assertIsNotNone(v.parse_date("1999-12-31")[1])


class TestAccountFields(unittest.TestCase):
    def test_username_rules(self):
        self.assertIsNone(v.check_username("abcd"))
        self.assertIsNone(v.check_username("a" * 20))
        self.assertIsNotNone(v.check_username("abc"))
        self.assertIsNotNone(v.check_username("a" * 21))
        self.assertIsNotNone(v.check_username("bad name"))

    def test_password_rules(self):
        self.assertIsNone(v.check_password("Passw0rd"))
        self.assertIsNotNone(v.check_password("Pass0rd"))  # 7 characters
        self.assertIsNotNone(v.check_password("Password"))
        self.assertIsNotNone(v.check_password("12345678"))

    def test_email_is_optional_but_checked(self):
        self.assertIsNone(v.check_email(""))
        self.assertIsNone(v.check_email("a@b.co"))
        self.assertIsNotNone(v.check_email("a@b"))

    def test_every_fixture_registration_problem_is_found(self):
        for case in load_json("invalid_inputs.json")["registration"]:
            problems = {
                "username": v.check_username(case["username"]),
                "password": v.check_password(case["password"]),
                "email": v.check_email(case["email"])}
            if case["field"] in problems:
                self.assertIsNotNone(problems[case["field"]], case["why"])


class TestRecordRules(unittest.TestCase):
    def test_steps_ok_and_errors(self):
        values, errors = rules.check_steps("", "8000")
        self.assertEqual((values["steps"], errors), (8000, {}))
        for bad in load_json("invalid_inputs.json")["steps"]:
            self.assertIn("steps", rules.check_steps("", bad)[1], bad)

    def test_exercise_rules(self):
        ok, errors = rules.check_exercise("", "Running", "30", "Moderate", " park ", TYPES)
        self.assertEqual((errors, ok["note"]), ({}, "park"))
        _, errors = rules.check_exercise("", "Flying", "0", "Extreme", "x" * 201, TYPES)
        self.assertEqual(set(errors), {"type", "minutes", "intensity", "note"})

    def test_exercise_minutes_boundaries(self):
        self.assertEqual(rules.check_exercise("", "Running", "1", "Light", "", TYPES)[1], {})
        self.assertEqual(rules.check_exercise("", "Running", "600", "Light", "", TYPES)[1], {})
        self.assertIn("minutes", rules.check_exercise("", "Running", "601", "Light", "", TYPES)[1])

    def test_calculator_ignores_the_date(self):
        _, errors = rules.check_calculator("Running", "30", "Light", TYPES)
        self.assertEqual(errors, {})

    def test_water_rules(self):
        self.assertEqual(rules.check_water("", "250")[1], {})
        for bad in load_json("invalid_inputs.json")["water"]:
            self.assertIn("amount", rules.check_water("", bad)[1], bad)

    def test_sleep_times_across_midnight_and_hours_mode(self):
        values, errors = rules.check_sleep("", "times", "23:00", "06:30", "", CALC)
        self.assertEqual((values["hours"], errors), (7.5, {}))
        values, errors = rules.check_sleep("", "hours", "", "", "6.5", CALC)
        self.assertEqual((values["hours"], values["bed_time"], errors), (6.5, None, {}))

    def test_sleep_errors(self):
        self.assertIn("times", rules.check_sleep("", "times", "7:00", "25:00", "", CALC)[1])
        self.assertIn("times", rules.check_sleep("", "times", "07:00", "07:00", "", CALC)[1])  # 0 hours
        for bad in load_json("invalid_inputs.json")["sleep_hours"]:
            self.assertIn("hours", rules.check_sleep("", "hours", "", "", bad, CALC)[1], bad)

    def test_weight_rules(self):
        self.assertEqual(rules.check_weight("", "70.5")[1], {})
        for bad in load_json("invalid_inputs.json")["weight"]:
            self.assertIn("weight", rules.check_weight("", bad)[1], bad)

    def test_first_message_is_the_first_error(self):
        self.assertEqual(rules.first_message({"a": "one", "b": "two"}), "one")
        self.assertEqual(rules.first_message({}), "")


if __name__ == "__main__":
    unittest.main()
