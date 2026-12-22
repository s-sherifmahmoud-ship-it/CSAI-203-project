"""InsightController: day summary, wellness score, dashboard and targets (FR-10, FR-12, FR-13)."""
import unittest

import config
from tests.support import DatabaseTestCase, day, load_fixture


class TestDaySummary(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.s.complete_profile()

    def test_an_empty_day_is_all_zeros(self):
        data = self.s.insight.get_day_summary().data
        self.assertEqual(data["steps"]["current"], 0)
        self.assertEqual(data["water"]["percent"], 0)
        self.assertIsNone(data["sleep"]["status"])

    def test_totals_and_percentages_of_a_day(self):
        self.s.health.save_steps("", "4000")
        self.s.health.save_water("", "500")
        self.s.health.save_exercise("", "Walking", "30", "Moderate")
        data = self.s.insight.get_day_summary().data
        self.assertEqual(data["steps"]["percent"], 50)
        self.assertEqual(data["water"]["current"], 500)
        self.assertEqual(data["active_minutes"]["percent"], 100)
        self.assertGreater(data["calories"], 0)

    def test_a_bad_date_is_an_error(self):
        self.assertFalse(self.s.insight.get_day_summary("not-a-date").ok)
        self.assertFalse(self.s.insight.get_day_summary(day(1)).ok)


class TestTargets(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()

    def test_defaults_then_a_change(self):
        self.assertEqual(self.s.insight.get_targets()["water_ml"], config.DEFAULT_TARGETS["water_ml"])
        result = self.s.insight.save_targets("9000", "45", "2500", "7.5")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["steps"], 9000)

    def test_limits_are_inclusive(self):
        low, high = config.TARGET_LIMITS["steps"]
        self.assertTrue(self.s.insight.save_targets(str(low), "30", "2000", "8").ok)
        self.assertTrue(self.s.insight.save_targets(str(high), "30", "2000", "8").ok)
        self.assertFalse(self.s.insight.save_targets(str(low - 1), "30", "2000", "8").ok)
        self.assertFalse(self.s.insight.save_targets(str(high + 1), "30", "2000", "8").ok)

    def test_every_target_is_checked(self):
        for args in (("x", "30", "2000", "8"), ("8000", "2", "2000", "8"), ("8000", "30", "100", "8"),
                     ("8000", "30", "2000", "20")):
            result = self.s.insight.save_targets(*args)
            self.assertFalse(result.ok, args)
            self.assertTrue(result.field_errors)

    def test_reset_restores_the_defaults(self):
        self.s.insight.save_targets("9000", "45", "2500", "7.5")
        self.assertEqual(self.s.insight.reset_targets().data["steps"], config.DEFAULT_TARGETS["steps"])

    def test_a_change_applies_from_today_only(self):
        self.s.users.save_targets(self.s.uid, 4000, 30, 2000, 8.0, day(-10))
        self.s.insight.save_targets("2000", "30", "2000", "8")
        yesterday = self.s.insight.get_day_summary(day(-1)).data
        today = self.s.insight.get_day_summary().data
        self.assertEqual(yesterday["steps"]["target"], 4000)
        self.assertEqual(today["steps"]["target"], 2000)


class TestDashboard(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        load_fixture(self.s)

    def test_wellness_score_for_the_fixture_day(self):
        data = self.s.insight.get_dashboard().data
        wellness = data["wellness"]
        # steps 103% -> 30, active 133% -> 25, water 50% -> 10, sleep 94% -> 23.5: 88.5 rounds to 89
        self.assertEqual((wellness["score"], wellness["label"]), (89, "Excellent"))
        self.assertEqual(len(wellness["components"]), 4)
        self.assertIn("not a medical assessment", wellness["disclaimer"])

    def test_dashboard_has_everything_for_today(self):
        data = self.s.insight.get_dashboard().data
        for key in ("day", "wellness", "streaks", "challenge", "goals", "previous_date"):
            self.assertIn(key, data)
        self.assertTrue(data["is_today"])
        self.assertIsNone(data["next_date"])
        self.assertEqual(data["day"]["weight"]["weight_kg"], 68.8)

    def test_moving_between_dates(self):
        data = self.s.insight.get_dashboard(day(-2)).data
        self.assertFalse(data["is_today"])
        self.assertEqual(data["previous_date"], day(-3))
        self.assertEqual(data["next_date"], day(-1))
        self.assertEqual(data["day"]["steps"]["current"], 9000)
        self.assertNotIn("challenge", data)  # the challenge belongs to today

    def test_an_empty_day_scores_zero_without_errors(self):
        data = self.s.insight.get_dashboard(day(-3)).data
        self.assertEqual(data["wellness"]["score"], 0)
        self.assertEqual(data["wellness"]["label"], "Needs Attention")

    def test_bad_dates_are_rejected(self):
        self.assertFalse(self.s.insight.get_dashboard("nope").ok)
        self.assertFalse(self.s.insight.get_dashboard(day(2)).ok)

    def test_only_active_goals_are_listed(self):
        self.s.insight.create_goal("total_steps", "100000", day(60))
        self.s.insight.create_goal("weekly_exercise", "10", day(60))  # 10 minutes: already done
        goals = self.s.insight.get_dashboard().data["goals"]
        self.assertEqual([g["goal_type"] for g in goals], ["total_steps"])

    def test_streaks_are_part_of_the_dashboard(self):
        streaks = self.s.insight.get_dashboard().data["streaks"]
        self.assertEqual(streaks["consistency"]["current"], 3)
        self.assertEqual(streaks["logging"]["current"], 3)

    def test_wellness_for_matches_the_day_summary(self):
        summary = self.s.insight.get_day_summary().data
        self.assertEqual(self.s.insight.wellness_for(summary)["score"], 89)


if __name__ == "__main__":
    unittest.main()
