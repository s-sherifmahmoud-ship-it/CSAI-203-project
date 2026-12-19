"""Unit tests for input validation and its user-facing messages (NFR-03).

Every message must name the problem field and the allowed range. Pure tests:
no database required.
"""
import unittest
from datetime import date, timedelta

import config
from controllers import validation as v


class ParseNumberTests(unittest.TestCase):
    """parse_int / parse_float: normal, boundary and invalid inputs."""

    def test_parse_int_normal(self):
        self.assertEqual(v.parse_int("7,500", "Steps", 0, 100000), (7500, None))

    def test_parse_int_boundaries(self):
        self.assertEqual(v.parse_int("0", "Steps", 0, 100000)[0], 0)
        self.assertEqual(v.parse_int("100000", "Steps", 0, 100000)[0], 100000)

    def test_parse_int_invalid(self):
        for bad in ("abc", "", "-5", "100001", "3.5"):
            value, err = v.parse_int(bad, "Steps", 0, 100000)
            self.assertIsNone(value, bad)
            self.assertIn("Steps", err)

    def test_parse_float_normal_and_boundary(self):
        self.assertEqual(v.parse_float("72.5", "Weight (kg)", 20, 300)[0], 72.5)
        self.assertEqual(v.parse_float("20", "Weight (kg)", 20, 300)[0], 20.0)
        self.assertEqual(v.parse_float("300", "Weight (kg)", 20, 300)[0], 300.0)

    def test_parse_float_invalid(self):
        for bad in ("heavy", "19.9", "300.1", "nan"):
            value, err = v.parse_float(bad, "Weight (kg)", 20, 300)
            self.assertIsNone(value, bad)
            self.assertIn("Weight (kg)", err)
            self.assertTrue(any(token in err for token in ("20", "300")), err)


class ParseDateTests(unittest.TestCase):
    """parse_date: normal, boundary and invalid inputs."""

    def test_blank_means_today(self):
        self.assertEqual(v.parse_date(""), (date.today().isoformat(), None))

    def test_future_rejected_unless_allowed(self):
        future = (date.today() + timedelta(days=1)).isoformat()
        self.assertIsNotNone(v.parse_date(future)[1])
        self.assertEqual(v.parse_date(future, allow_future=True), (future, None))

    def test_invalid_and_too_early(self):
        self.assertIsNotNone(v.parse_date("20-12-2026")[1])
        self.assertIsNotNone(v.parse_date("1999-01-01")[1])


class AccountRuleTests(unittest.TestCase):
    """Username / password / email rules with named-field messages."""

    def test_username_boundaries(self):
        self.assertIsNotNone(v.check_username("abc"))          # 3 chars: too short
        self.assertIsNone(v.check_username("abcd"))            # 4 chars: ok
        self.assertIsNone(v.check_username("a" * 20))          # 20 chars: ok
        self.assertIsNotNone(v.check_username("a" * 21))       # too long
        self.assertIsNotNone(v.check_username("bad name"))     # invalid characters

    def test_password_rules(self):
        self.assertIsNone(v.check_password("longenough1"))     # 11 chars, letter+digit
        self.assertIsNotNone(v.check_password("abc1234"))      # 7 chars: too short
        self.assertIsNotNone(v.check_password("alllettersonly"))
        self.assertIsNotNone(v.check_password("1234567890"))  # no letter
        self.assertIsNotNone(v.check_password("abc1"))         # too short

    def test_email_rules(self):
        self.assertIsNone(v.check_email(""))
        self.assertIsNone(v.check_email("name@example.com"))
        self.assertIsNotNone(v.check_email("not-an-email"))
        self.assertIsNotNone(v.check_email("x" * config.EMAIL_MAX + "@a.co"))

    def test_messages_name_the_field_and_range(self):
        _value, err = v.parse_int("x", "Steps", *config.STEPS_RANGE)
        self.assertIn("Steps", err)
        self.assertIn(f"{config.STEPS_RANGE[0]:,}", err)
        self.assertIn(f"{config.STEPS_RANGE[1]:,}", err)


class ParseTimeTests(unittest.TestCase):
    """parse_time: the 24-hour reminder clock (FR-17)."""

    def test_parse_time_normal(self):
        self.assertEqual(v.parse_time("08:30"), "08:30")
        self.assertEqual(v.parse_time("00:00"), "00:00")
        self.assertEqual(v.parse_time("23:59"), "23:59")

    def test_parse_time_normalises_single_digit_hour(self):
        self.assertEqual(v.parse_time("8:30"), "08:30")
        self.assertEqual(v.parse_time("  9:05 "), "09:05")

    def test_parse_time_invalid(self):
        for bad in ("25:99", "13:99", "9:5", "08:60", "8:30am", "abc", ""):
            self.assertIsNone(v.parse_time(bad), bad)


class SleepParsingTests(unittest.TestCase):
    """parse_sleep shared by FR-08 creation and FR-16 editing."""

    def test_times_mode_normal(self):
        hours, bed, wake, err = v.parse_sleep("times", "23:00", "06:30", "",
                                              _Calc(), 0.5, 24)
        self.assertIsNone(err)
        self.assertEqual(hours, 7.5)
        self.assertEqual((bed, wake), ("23:00", "06:30"))

    def test_hours_mode_boundary(self):
        hours, bed, wake, err = v.parse_sleep("hours", "", "", "0.5", _Calc(), 0.5, 24)
        self.assertIsNone(err)
        self.assertEqual(hours, 0.5)
        self.assertIsNone(bed)

    def test_invalid_inputs(self):
        self.assertIsNotNone(v.parse_sleep("times", "11pm", "06:00", "",
                                           _Calc(), 0.5, 24)[3])
        self.assertIsNotNone(v.parse_sleep("times", "23:00", "23:15", "",
                                           _Calc(), 0.5, 24)[3])  # below 0.5 h
        self.assertIsNotNone(v.parse_sleep("hours", "", "", "25", _Calc(), 0.5, 24)[3])


class _Calc:
    """Minimal stand-in exposing the real sleep_hours calculation."""

    @staticmethod
    def sleep_hours(bed, wake):
        from services.analytics import CalculationService
        return CalculationService.sleep_hours(bed, wake)


if __name__ == "__main__":
    unittest.main()
