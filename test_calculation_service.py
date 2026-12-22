"""CalculationService: every calculation has normal, boundary and invalid tests (NFR-05)."""
import unittest
from datetime import date, timedelta

import config
from services.analytics import CalculationService as C
from services.guidance import challenge_text, starter_text, suggestions_for

TARGET_ROW = {"steps": 8000, "active_minutes": 30, "water_ml": 2000, "sleep_hours": 8.0,
              "effective_from": "2026-01-01"}


class TestCaloriesBmiSleep(unittest.TestCase):
    def test_calories_normal_boundary_invalid(self):
        self.assertEqual(C.estimate_calories(8.0, 70, 30), 280)
        self.assertEqual(C.estimate_calories(3.5, 60, 1), 4)  # 3.5 rounds up
        for args in ((0, 70, 30), (8, 0, 30), (8, 70, 0), (8, -70, 30)):
            with self.assertRaises(ValueError):
                C.estimate_calories(*args)

    def test_get_met(self):
        row = {"light_met": 2.8, "moderate_met": 3.5, "vigorous_met": 5.0}
        self.assertEqual(C.get_met(row, "Light"), 2.8)
        self.assertEqual(C.get_met(row, "Vigorous"), 5.0)
        with self.assertRaises(ValueError):
            C.get_met(row, "Extreme")

    def test_bmi_normal_boundary_invalid(self):
        self.assertEqual(C.calculate_bmi(68, 175), 22.2)
        self.assertEqual(C.calculate_bmi(20, 250), 3.2)
        with self.assertRaises(ValueError):
            C.calculate_bmi(70, 0)

    def test_bmi_category_boundaries(self):
        pairs = ((18.4, "Underweight"), (18.5, "Normal"), (24.9, "Normal"), (25.0, "Overweight"),
                 (29.9, "Overweight"), (30.0, "Obese"))
        for bmi, label in pairs:
            self.assertEqual(C.bmi_category(bmi), label)

    def test_sleep_hours(self):
        self.assertEqual(C.sleep_hours("23:00", "06:30"), 7.5)
        self.assertEqual(C.sleep_hours("07:00", "07:00"), 0.0)
        for bad in ("24:00", "7:5", "abc", ""):
            with self.assertRaises(ValueError):
                C.sleep_hours(bad, "06:00")

    def test_classify_sleep(self):
        self.assertEqual(C.classify_sleep(7.5, 8.0), "On target")
        self.assertEqual(C.classify_sleep(7.4, 8.0), "Below target")
        self.assertEqual(C.classify_sleep(8.5, 8.0), "On target")
        self.assertEqual(C.classify_sleep(8.6, 8.0), "Above target")

    def test_progress_percent(self):
        self.assertEqual(C.progress_percent(6400, 8000), 80)
        self.assertEqual(C.progress_percent(10000, 8000), 125)  # not capped
        self.assertEqual(C.progress_percent(5, 0), 0)
        self.assertEqual(C.progress_percent(-5, 10), 0)
        self.assertEqual(C.progress_percent(None, 10), 0)


class TestWellnessScore(unittest.TestCase):
    def test_normal_score_and_breakdown(self):
        result = C.wellness_score(80, 83, 75, 100)
        self.assertEqual(result["score"], 85)
        points = {p["key"]: p["points"] for p in result["components"]}
        self.assertEqual(points, {"steps": 24.0, "active_minutes": 20.8, "water": 15.0, "sleep": 25.0})
        self.assertEqual(sum(p["max"] for p in result["components"]), 100)

    def test_boundaries_zero_and_full_and_capped(self):
        self.assertEqual(C.wellness_score(0, 0, 0, 0)["score"], 0)
        self.assertEqual(C.wellness_score(100, 100, 100, 100)["score"], 100)
        self.assertEqual(C.wellness_score(250, 400, 999, 300)["score"], 100)  # capped at 100%

    def test_invalid_values_count_as_zero(self):
        self.assertEqual(C.wellness_score(None, -20, None, -1)["score"], 0)

    def test_labels_at_the_edges(self):
        for score, label in ((100, "Excellent"), (85, "Excellent"), (84, "Good"), (60, "Good"),
                             (59, "Fair"), (30, "Fair"), (29, "Needs Attention"), (0, "Needs Attention")):
            self.assertEqual(C.wellness_label(score), label, score)

    def test_half_point_rounds_up(self):
        # 30 * 0.5 + 25 * 0 + 20 * 0 + 25 * 0.02 = 15.5 -> 16
        self.assertEqual(C.wellness_score(50, 0, 0, 2)["score"], 16)


class TestDatesAndTargets(unittest.TestCase):
    def test_date_range(self):
        self.assertEqual(C.date_range("2026-01-30", "2026-02-02"),
                         ["2026-01-30", "2026-01-31", "2026-02-01", "2026-02-02"])
        self.assertEqual(C.date_range("2026-01-01", "2026-01-01"), ["2026-01-01"])
        self.assertEqual(C.date_range("2026-01-02", "2026-01-01"), [])

    def test_to_date_accepts_strings_dates_and_datetimes(self):
        from datetime import datetime
        self.assertEqual(C.to_date("2026-05-06"), date(2026, 5, 6))
        self.assertEqual(C.to_date(datetime(2026, 5, 6, 12, 30)), date(2026, 5, 6))
        with self.assertRaises(ValueError):
            C.to_date("tomorrow")

    def test_pick_targets_uses_the_row_in_force(self):
        later = {**TARGET_ROW, "steps": 9000, "effective_from": "2026-06-01"}
        rows = [TARGET_ROW, later]
        self.assertEqual(C.pick_targets(rows, "2026-03-01")["steps"], 8000)
        self.assertEqual(C.pick_targets(rows, "2026-06-01")["steps"], 9000)
        self.assertEqual(C.pick_targets(rows, "2025-01-01")["steps"], 8000)  # before the first row
        self.assertEqual(C.pick_targets([], "2026-03-01"), config.DEFAULT_TARGETS)

    def test_compare(self):
        self.assertEqual(C.compare(6.8, 7.2), "Increase")
        self.assertEqual(C.compare(7.2, 6.8), "Decrease")
        self.assertEqual(C.compare(7.0, 7.04), "Unchanged")  # same after rounding
        self.assertIsNone(C.compare(None, 7.0))


class TestDayRows(unittest.TestCase):
    def test_rows_cover_every_day_with_percents_and_score(self):
        series = {"2026-03-02": {"steps": 8000, "active_minutes": 30, "calories": 200, "water": 2000,
                                 "sleep": 8.0, "sleep_status": "On target", "weight": 70.0}}
        rows = C.day_rows("2026-03-01", "2026-03-03", series, [TARGET_ROW])
        self.assertEqual([r["date"] for r in rows], ["2026-03-01", "2026-03-02", "2026-03-03"])
        self.assertEqual(rows[1]["wellness"], 100)
        self.assertTrue(rows[1]["has_data"])
        self.assertFalse(rows[0]["has_data"])
        self.assertEqual(rows[0]["wellness"], 0)  # missing data counts as zero

    def test_each_day_uses_its_own_targets(self):
        later = {**TARGET_ROW, "steps": 4000, "effective_from": "2026-03-02"}
        series = {d: {"steps": 4000} for d in ("2026-03-01", "2026-03-02")}
        rows = C.day_rows("2026-03-01", "2026-03-02", series, [TARGET_ROW, later])
        self.assertEqual(rows[0]["percents"]["steps"], 50)
        self.assertEqual(rows[1]["percents"]["steps"], 100)

    def test_empty_range(self):
        self.assertEqual(C.day_rows("2026-03-02", "2026-03-01", {}, []), [])


class TestGoals(unittest.TestCase):
    def test_weight_goal_loss_and_gain(self):
        self.assertEqual(C.goal_percent("weight", 68, 65, 71), 50.0)   # lose 6, lost 3
        self.assertEqual(C.goal_percent("weight", 52, 55, 50), 40.0)   # gain 5, gained 2
        self.assertEqual(C.goal_percent("weight", 64, 65, 71), 100.0)  # past the target is capped
        self.assertEqual(C.goal_percent("weight", 73, 65, 71), 0.0)    # wrong direction

    def test_weight_goal_invalid_or_degenerate(self):
        with self.assertRaises(ValueError):
            C.goal_percent("weight", 70, 65)
        self.assertEqual(C.goal_percent("weight", 65, 65, 65), 100.0)
        self.assertEqual(C.goal_percent("weight", 66, 65, 65), 0.0)

    def test_ratio_goals(self):
        self.assertEqual(C.goal_percent("total_steps", 5000, 10000), 50.0)
        self.assertEqual(C.goal_percent("weekly_exercise", 200, 150), 100.0)
        self.assertEqual(C.goal_percent("nightly_sleep", 0, 8), 0.0)
        for target in (0, -5, None):
            with self.assertRaises(ValueError):
                C.goal_percent("total_steps", 5, target)

    def test_goal_status(self):
        self.assertEqual(C.goal_status("Active", 100, "2026-12-31", "2026-06-01"), "Completed")
        self.assertEqual(C.goal_status("Active", 40, "2026-06-01", "2026-06-01"), "Active")  # deadline day
        self.assertEqual(C.goal_status("Active", 40, "2026-05-31", "2026-06-01"), "Expired")
        self.assertEqual(C.goal_status("Completed", 10, "2020-01-01", "2026-06-01"), "Completed")

    def test_days_remaining(self):
        self.assertEqual(C.days_remaining("2026-06-11", "2026-06-01"), 10)
        self.assertEqual(C.days_remaining("2026-06-01", "2026-06-01"), 0)
        self.assertEqual(C.days_remaining("2026-05-01", "2026-06-01"), 0)


class TestStreaks(unittest.TestCase):
    TODAY = "2026-06-10"

    def test_current_and_longest(self):
        days = ["2026-06-05", "2026-06-06", "2026-06-08", "2026-06-09", "2026-06-10"]
        self.assertEqual(C.streak_lengths(days, self.TODAY), (3, 3))

    def test_streak_survives_until_a_whole_day_is_missed(self):
        self.assertEqual(C.streak_lengths(["2026-06-08", "2026-06-09"], self.TODAY), (2, 2))
        self.assertEqual(C.streak_lengths(["2026-06-07", "2026-06-08"], self.TODAY), (0, 2))

    def test_empty_and_future_dates(self):
        self.assertEqual(C.streak_lengths([], self.TODAY), (0, 0))
        self.assertEqual(C.streak_lengths(["2026-06-11"], self.TODAY), (0, 0))

    def test_duplicates_are_counted_once(self):
        self.assertEqual(C.streak_lengths(["2026-06-10", "2026-06-10"], self.TODAY), (1, 1))

    def test_milestones(self):
        for length, milestone in ((0, 0), (2, 0), (3, 3), (6, 3), (7, 7), (29, 14), (30, 30), (59, 30), (60, 60), (500, 60)):
            self.assertEqual(C.milestone_reached(length), milestone, length)

    def test_longest_run(self):
        self.assertEqual(C.longest_run([True, True, False, True, True, True]), 3)
        self.assertEqual(C.longest_run([]), 0)
        self.assertEqual(C.longest_run([False, False]), 0)

    def test_day_qualifies_rules(self):
        row = {"percents": {"steps": 70, "water": 40}, "active_minutes": 0}
        self.assertTrue(C.day_qualifies("default", row))            # 70% of steps is enough
        self.assertFalse(C.day_qualifies("default", {**row, "percents": {"steps": 69, "water": 40}}))
        self.assertTrue(C.day_qualifies("default", {"percents": {"steps": 0, "water": 0}, "active_minutes": 20}))
        self.assertFalse(C.day_qualifies("active_20", row))
        self.assertTrue(C.day_qualifies("steps_70", row))
        self.assertFalse(C.day_qualifies("water_100", row))


class TestChallengeRules(unittest.TestCase):
    def test_weakest_metric(self):
        self.assertEqual(C.weakest_metric({"steps": 90, "active_minutes": 40, "water": 70, "sleep": 95}), "active_minutes")
        self.assertEqual(C.weakest_metric({"steps": 50, "active_minutes": 50, "water": 50, "sleep": 50}), "steps")  # tie
        self.assertEqual(C.weakest_metric({}), "steps")

    def test_challenge_targets_are_a_little_above_the_average(self):
        self.assertEqual(C.challenge_target("steps", 5200, 8000), 6200)
        self.assertEqual(C.challenge_target("water", 1500, 2000), 2000)
        self.assertEqual(C.challenge_target("sleep", 6.8, 8.0), 7.5)
        self.assertEqual(C.challenge_target("active_minutes", 12, 30), 17)

    def test_target_never_above_the_daily_target_or_below_the_average(self):
        self.assertEqual(C.challenge_target("steps", 7900, 8000), 8000)
        self.assertEqual(C.challenge_target("steps", 12000, 8000), 12000)

    def test_text_templates(self):
        self.assertIn("6,200", challenge_text("steps", 6200, 5200))
        self.assertIn("1,000 more", challenge_text("steps", 6200, 5200))
        self.assertIn("extra glass", challenge_text("water", 2000, 1500))
        self.assertIn("7.5 hours", challenge_text("sleep", 7.5, 6.8))
        self.assertIn("2,000", starter_text(2000))

    def test_suggestions_are_at_most_three_and_use_goals(self):
        plain = suggestions_for("active_minutes", [])
        self.assertEqual(len(plain), 3)
        goal = {"status": "Active", "goal_type": "weight", "completion_percentage": 40.0}
        linked = suggestions_for("steps", [goal])
        self.assertEqual(len(linked), 3)
        self.assertIn("40% complete", linked[2])
        self.assertEqual(len(suggestions_for("unknown", [])), 3)


if __name__ == "__main__":
    unittest.main()
