"""Unit tests for the calculation service (NFR-05: >=3 tests per function).

Each calculation - BMI, calories, sleep rules and progress - gets normal,
boundary and invalid coverage. Pure tests: no database required.
"""
import unittest

import config
from services.analytics import CalculationService

calc = CalculationService()


class BmiTests(unittest.TestCase):
    """calculate_bmi and bmi_category (FR-09)."""

    def test_bmi_normal(self):
        self.assertEqual(calc.calculate_bmi(70, 175), 22.9)

    def test_bmi_boundary(self):
        self.assertEqual(calc.calculate_bmi(61.25, 175), 20.0)   # exactly normal
        self.assertEqual(calc.calculate_bmi(1, 100), 1.0)        # smallest legal ratio

    def test_bmi_invalid(self):
        for weight, height in ((0, 175), (-70, 175), (70, 0), (70, -175)):
            with self.assertRaises(ValueError):
                calc.calculate_bmi(weight, height)

    def test_bmi_category_boundaries(self):
        self.assertEqual(calc.bmi_category(18.4), "Underweight")
        self.assertEqual(calc.bmi_category(18.5), "Normal")
        self.assertEqual(calc.bmi_category(24.9), "Normal")
        self.assertEqual(calc.bmi_category(25.0), "Overweight")
        self.assertEqual(calc.bmi_category(29.9), "Overweight")
        self.assertEqual(calc.bmi_category(30.0), "Obese")

    def test_bmi_category_extremes(self):
        self.assertEqual(calc.bmi_category(2.0), "Underweight")
        self.assertEqual(calc.bmi_category(90.0), "Obese")

    def test_bmi_category_invalid(self):
        with self.assertRaises(TypeError):
            calc.bmi_category(None)


class CalorieTests(unittest.TestCase):
    """estimate_calories and get_met (FR-06)."""

    def test_calories_normal(self):
        # MET 9.8 x 70 kg x 0.5 h = 343 kcal
        self.assertEqual(calc.estimate_calories(9.8, 70, 30), 343)

    def test_calories_boundary_rounding(self):
        self.assertEqual(calc.estimate_calories(1.0, 60, 1), 1)   # 1.0 -> 1
        self.assertEqual(calc.estimate_calories(3.5, 70, 30), 123)  # 122.5 -> half-up

    def test_calories_invalid(self):
        for met, weight, minutes in ((0, 70, 30), (9.8, 0, 30), (9.8, 70, 0),
                                     (-1, 70, 30)):
            with self.assertRaises(ValueError):
                calc.estimate_calories(met, weight, minutes)

    def test_get_met_normal(self):
        row = {"light_met": 2.8, "moderate_met": 3.5, "vigorous_met": 5.0}
        self.assertEqual(calc.get_met(row, "Moderate"), 3.5)

    def test_get_met_invalid_intensity(self):
        with self.assertRaises(ValueError):
            calc.get_met({"light_met": 1, "moderate_met": 1, "vigorous_met": 1},
                         "Extreme")


class SleepRuleTests(unittest.TestCase):
    """sleep_hours and classify_sleep (FR-08)."""

    def test_sleep_hours_normal(self):
        self.assertEqual(calc.sleep_hours("23:00", "06:30"), 7.5)

    def test_sleep_hours_boundary_midnight(self):
        self.assertEqual(calc.sleep_hours("00:00", "00:00"), 0.0)   # full day
        self.assertEqual(calc.sleep_hours("23:30", "00:00"), 0.5)

    def test_sleep_hours_invalid(self):
        for bed, wake in (("25:00", "06:00"), ("23:00", "6am"), ("", "")):
            with self.assertRaises(ValueError):
                calc.sleep_hours(bed, wake)

    def test_classify_sleep_boundaries(self):
        tolerance = config.SLEEP_TOLERANCE_HOURS
        self.assertEqual(calc.classify_sleep(8 - tolerance, 8), "On target")
        self.assertEqual(calc.classify_sleep(8 + tolerance, 8), "On target")
        self.assertEqual(calc.classify_sleep(8 - tolerance - 0.1, 8), "Below target")
        self.assertEqual(calc.classify_sleep(8 + tolerance + 0.1, 8), "Above target")

    def test_classify_sleep_default_tolerance(self):
        self.assertEqual(calc.classify_sleep(7.9, 8), "On target")   # +/- 0.5
        self.assertEqual(calc.classify_sleep(7.4, 8), "Below target")

    def test_classify_sleep_extremes(self):
        self.assertEqual(calc.classify_sleep(0, 8), "Below target")
        self.assertEqual(calc.classify_sleep(16, 8), "Above target")


class ProgressTests(unittest.TestCase):
    """progress_percent used by FR-04, FR-07 and FR-10."""

    def test_progress_normal(self):
        self.assertEqual(calc.progress_percent(4000, 8000), 50)

    def test_progress_boundary(self):
        self.assertEqual(calc.progress_percent(8000, 8000), 100)
        self.assertEqual(calc.progress_percent(16000, 8000), 200)  # not capped
        self.assertEqual(calc.progress_percent(0, 8000), 0)

    def test_progress_invalid(self):
        self.assertEqual(calc.progress_percent(None, 8000), 0)
        self.assertEqual(calc.progress_percent(100, 0), 0)
        self.assertEqual(calc.progress_percent(-5, 8000), 0)


if __name__ == "__main__":
    unittest.main()
