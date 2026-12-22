"""HealthController: steps, exercise, calories, water, sleep, weight and BMI (FR-04 to FR-09)."""
import unittest

import config
from tests.support import DatabaseTestCase, day, load_json


class HealthCase(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.s.complete_profile("175", "70")


class TestSteps(HealthCase):
    def test_save_and_progress_label(self):
        result = self.s.health.save_steps("", "6400")
        self.assertTrue(result.ok)
        self.assertIn("Steps today: 6,400 / 8,000 (80%)", result.message)

    def test_boundaries_and_invalid_values(self):
        self.assertTrue(self.s.health.save_steps("", "0").ok)
        self.assertTrue(self.s.health.save_steps("", "100000", "replace").ok)
        for bad in load_json("invalid_inputs.json")["steps"]:
            result = self.s.health.save_steps("", bad, "replace")
            self.assertFalse(result.ok, bad)
            self.assertIn("steps", result.field_errors)

    def test_future_date_is_rejected(self):
        result = self.s.health.save_steps(day(1), "100")
        self.assertFalse(result.ok)
        self.assertIn("future", result.message)

    def test_existing_record_asks_then_replaces_or_adds(self):
        self.s.health.save_steps("", "1000")
        self.assertTrue(self.s.health.save_steps("", "500").needs_confirmation)
        self.s.health.save_steps("", "500", "add")
        self.assertEqual(self.s.health_model.get_steps(self.s.uid, day()), 1500)
        self.s.health.save_steps("", "200", "replace")
        self.assertEqual(self.s.health_model.get_steps(self.s.uid, day()), 200)

    def test_adding_cannot_pass_the_maximum(self):
        self.s.health.save_steps("", "99000")
        self.assertFalse(self.s.health.save_steps("", "2000", "add").ok)

    def test_a_past_date_label(self):
        result = self.s.health.save_steps(day(-2), "4000")
        self.assertIn(f"Steps on {day(-2)}", result.message)


class TestExerciseAndCalories(HealthCase):
    def test_session_saves_with_calories(self):
        result = self.s.health.save_exercise("", "Running", "30", "Moderate", "park")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["calories"], round(9.8 * 70 * 0.5))
        self.assertEqual(result.data["current"], 30)

    def test_several_sessions_add_up(self):
        self.s.health.save_exercise("", "Walking", "20", "Light")
        result = self.s.health.save_exercise("", "Yoga", "40", "Light")
        self.assertEqual(result.data["current"], 60)

    def test_validation_and_minute_boundaries(self):
        self.assertFalse(self.s.health.save_exercise("", "Running", "0", "Light").ok)
        self.assertFalse(self.s.health.save_exercise("", "Running", "601", "Light").ok)
        self.assertFalse(self.s.health.save_exercise("", "Flying", "30", "Light").ok)
        self.assertFalse(self.s.health.save_exercise("", "Running", "30", "Extreme").ok)
        self.assertTrue(self.s.health.save_exercise("", "Running", "600", "Light").ok)
        self.assertTrue(self.s.health.save_exercise("", "Running", "1", "Light").ok)

    def test_no_weight_means_no_session_is_saved(self):
        t = self.stack()
        result = t.health.save_exercise("", "Running", "30", "Light")
        self.assertFalse(result.ok)
        self.assertTrue(result.data["needs_profile"])
        self.assertEqual(t.db.fetch_all("SELECT * FROM exercises WHERE user_id = %s", (t.uid,)), [])

    def test_calculator_saves_nothing(self):
        result = self.s.health.calculate_calories("Cycling", "60", "Vigorous")
        self.assertEqual(result.data["calories"], round(10.0 * 70))
        self.assertEqual(self.s.db.fetch_all("SELECT * FROM exercises WHERE user_id = %s", (self.s.uid,)), [])

    def test_calculator_validation(self):
        self.assertFalse(self.s.health.calculate_calories("Cycling", "0", "Light").ok)
        self.assertFalse(self.s.health.calculate_calories("", "10", "Light").ok)

    def test_type_names_come_from_the_database(self):
        names = self.s.health.get_exercise_type_names()
        self.assertIn("Running", names)
        self.assertEqual(len(names), 6)


class TestWater(HealthCase):
    def test_entries_add_up_with_a_progress_label(self):
        self.s.health.save_water("", "250")
        result = self.s.health.save_water("", "500")
        self.assertIn("750 / 2,000 ml (38%)", result.message)

    def test_boundaries_and_invalid(self):
        self.assertTrue(self.s.health.save_water("", "1").ok)
        self.assertTrue(self.s.health.save_water("", "5000").ok)
        for bad in load_json("invalid_inputs.json")["water"]:
            self.assertFalse(self.s.health.save_water("", bad).ok, bad)

    def test_notice_when_the_daily_total_is_over_5000(self):
        self.s.health.save_water("", "5000")
        result = self.s.health.save_water("", "100")
        self.assertTrue(result.ok)
        self.assertIn("check", result.message)


class TestSleep(HealthCase):
    def test_times_across_midnight(self):
        result = self.s.health.save_sleep("", "times", "23:00", "06:30")
        self.assertEqual(result.message, "You slept 7.5 hours (On target).")

    def test_status_depends_on_the_target(self):
        self.assertIn("Below target", self.s.health.save_sleep("", "hours", hours_text="5").message)
        self.assertIn("Above target", self.s.health.save_sleep("", "hours", hours_text="10", replace=True).message)

    def test_boundaries_and_invalid(self):
        self.assertTrue(self.s.health.save_sleep("", "hours", hours_text="0.5").ok)
        self.assertTrue(self.s.health.save_sleep("", "hours", hours_text="24", replace=True).ok)
        for bad in load_json("invalid_inputs.json")["sleep_hours"]:
            self.assertFalse(self.s.health.save_sleep("", "hours", hours_text=bad, replace=True).ok, bad)

    def test_duplicate_date_asks_before_replacing(self):
        self.s.health.save_sleep("", "hours", hours_text="7")
        self.assertTrue(self.s.health.save_sleep("", "hours", hours_text="8").needs_confirmation)
        self.assertEqual(len(self.s.db.fetch_all("SELECT * FROM sleep WHERE user_id = %s", (self.s.uid,))), 1)


class TestWeightAndBmi(HealthCase):
    def test_bmi_and_category(self):
        result = self.s.health.save_weight("", "72")
        self.assertEqual((result.data["bmi"], result.data["category"]), (23.5, "Normal"))
        self.assertIn("General indicator only", result.message)

    def test_change_since_the_first_entry(self):
        t = self.stack()
        t.complete_profile("175", "70")
        t.health.save_weight(day(-3), "70")
        result = t.health.save_weight("", "68.5")
        self.assertEqual(result.data["change"], -1.5)

    def test_missing_height_saves_the_weight_and_asks_for_the_profile(self):
        t = self.stack()
        result = t.health.save_weight("", "70")
        self.assertTrue(result.ok)
        self.assertIsNone(result.data["bmi"])
        self.assertIn("height", result.message)

    def test_boundaries(self):
        self.assertTrue(self.s.health.save_weight("", "20").ok)
        self.assertTrue(self.s.health.save_weight("", "300").ok)
        for bad in load_json("invalid_inputs.json")["weight"]:
            self.assertFalse(self.s.health.save_weight("", bad).ok, bad)

    def test_weight_summary(self):
        self.s.health.save_weight(day(-2), "71")
        summary = self.s.health.get_weight_summary()
        self.assertEqual(summary["weight_kg"], 70)
        self.assertEqual(summary["since"], day(-2))


class TestEngagementNoticesAfterSaving(HealthCase):
    def test_first_record_unlocks_the_first_log_badge(self):
        result = self.s.health.save_steps("", "100")
        notices = result.data["notices"]
        self.assertTrue(any("First Log" in n and n.startswith("Achievement unlocked") for n in notices))

    def test_the_badge_is_only_announced_once(self):
        self.s.health.save_steps("", "100")
        again = self.s.health.save_water("", "250")
        self.assertFalse(any("First Log" in n for n in again.data["notices"]))

    def test_a_failed_save_gives_no_notices(self):
        result = self.s.health.save_steps("", "abc")
        self.assertNotIn("notices", result.data)


if __name__ == "__main__":
    unittest.main()
