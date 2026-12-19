"""Streak and badge tests (FR-18, FR-19).

Pure calculation tests (NFR-05: >=3 per calculation function) plus the
HTTP flows: criterion switching, one-time milestone notices, earning
badges through real records and the gallery's earned/locked states.
"""
import unittest
from datetime import date, timedelta

from services.badges import evaluate, longest_run, met_target_dates
from services.streaks import (compute_streaks, consistency_predicate,
                              current_streak, longest_streak, next_milestone,
                              qualifies)
from tests.fixtures import BaseDbTest


def _facts(steps=8000, active=30, target=8000):
    """One day's streak facts."""
    return {"steps": steps, "step_target": target, "active_minutes": active}


class QualifiesTests(unittest.TestCase):
    """FR-18 day qualification (normal / boundary / invalid)."""

    def test_default_criterion_is_steps_or_activity(self):
        self.assertTrue(qualifies(_facts(), "default"))
        self.assertTrue(qualifies(_facts(steps=100, active=25), "default"))
        self.assertFalse(qualifies(_facts(steps=100, active=5), "default"))

    def test_seventy_percent_boundary(self):
        self.assertTrue(qualifies(_facts(steps=5600, active=0), "default"))  # 70%
        self.assertFalse(qualifies(_facts(steps=5599, active=0), "default"))
        self.assertTrue(qualifies(_facts(steps=5600), "steps"))
        self.assertFalse(qualifies(_facts(steps=100, active=60), "steps"))

    def test_active_criterion_and_invalid_facts(self):
        self.assertTrue(qualifies(_facts(active=20), "active"))     # exactly 20
        self.assertFalse(qualifies(_facts(active=19), "active"))
        self.assertFalse(qualifies({}, "default"))                  # no facts


class StreakWalkTests(unittest.TestCase):
    """current_streak / longest_streak walk rules."""

    def test_walks_back_from_today_and_stops_at_gap(self):
        days = {f"2026-12-{day:02d}": _facts() for day in range(10, 20)}
        predicate = consistency_predicate("default")
        self.assertEqual(current_streak(days, date(2026, 12, 19), predicate), 10)
        del days["2026-12-17"]
        self.assertEqual(current_streak(days, date(2026, 12, 19), predicate), 2)

    def test_missing_today_and_empty_history(self):
        predicate = consistency_predicate("default")
        self.assertEqual(current_streak({}, date(2026, 12, 19), predicate), 0)
        only_yesterday = {"2026-12-18": _facts()}
        self.assertEqual(current_streak(only_yesterday, date(2026, 12, 19),
                                       predicate), 0)

    def test_longest_streak_finds_the_best_run(self):
        predicate = consistency_predicate("default")
        good = [f"2026-12-{day:02d}" for day in (1, 2, 3, 7, 8)]
        days = {day: _facts() for day in good}
        self.assertEqual(longest_streak(days, date(2026, 12, 1),
                                       date(2026, 12, 19), predicate), 3)
        self.assertEqual(longest_streak({}, date(2026, 12, 1),
                                       date(2026, 12, 19), predicate), 0)


class MilestoneTests(unittest.TestCase):
    """next_milestone fires once per level (FR-18)."""

    def test_first_milestone_and_next_levels(self):
        self.assertEqual(next_milestone(3, 0), 3)
        self.assertEqual(next_milestone(7, 3), 7)
        self.assertEqual(next_milestone(14, 7), 14)
        self.assertEqual(next_milestone(60, 30), 60)

    def test_announced_level_is_not_repeated(self):
        self.assertIsNone(next_milestone(3, 3))
        self.assertIsNone(next_milestone(9, 7))

    def test_below_first_milestone_or_empty(self):
        self.assertIsNone(next_milestone(2, 0))
        self.assertIsNone(next_milestone(0, 0))


class ComputeStreaksTests(unittest.TestCase):
    """compute_streaks returns both streak kinds with stable keys."""

    def test_both_streaks_from_day_facts_and_record_dates(self):
        days = {f"2026-12-{day:02d}": _facts() for day in (17, 18, 19)}
        days["2026-12-16"] = _facts(steps=100, active=0)   # present, not qualifying
        records = set(days)
        report = compute_streaks(days, records, date(2026, 12, 19), "default")
        self.assertEqual(report["consistency_current"], 3)
        self.assertEqual(report["consistency_longest"], 3)
        self.assertEqual(report["logging_current"], 4)     # includes the weak day
        self.assertEqual(report["logging_longest"], 4)

    def test_empty_input_is_all_zero(self):
        report = compute_streaks({}, set(), date(2026, 12, 19), "default")
        self.assertEqual(set(report.values()), {0})


class BadgeRuleTests(unittest.TestCase):
    """FR-19 badge rules (normal / boundary / invalid)."""

    def test_first_log_and_first_goal(self):
        self.assertIn("first_log", evaluate({"any_records": True}))
        self.assertNotIn("first_log", evaluate({"any_records": False}))
        self.assertIn("first_goal_completed", evaluate({"goals_completed": 1}))
        self.assertNotIn("first_goal_completed", evaluate({"goals_completed": 0}))

    def test_streak_and_run_badges_boundary(self):
        self.assertIn("streak_7", evaluate({"consistency_streak": 7}))
        self.assertNotIn("streak_7", evaluate({"consistency_streak": 6}))
        self.assertIn("hydration_hero", evaluate({"water_run": 5}))
        self.assertNotIn("hydration_hero", evaluate({"water_run": 4}))
        self.assertIn("sleep_champion", evaluate({"sleep_run": 5}))
        self.assertNotIn("sleep_champion", evaluate({"sleep_run": 4}))

    def test_steps_and_weight_badges(self):
        self.assertIn("steps_100k", evaluate({"total_steps": 100_000}))
        self.assertNotIn("steps_100k", evaluate({"total_steps": 99_999}))
        self.assertIn("weight_goal_reached", evaluate({"weight_goal_completed": True}))
        self.assertNotIn("weight_goal_reached",
                         evaluate({"weight_goal_completed": False}))

    def test_no_facts_earns_nothing(self):
        self.assertEqual(evaluate({}), [])
        self.assertEqual(len(evaluate({"any_records": True, "goals_completed": 1,
                                       "consistency_streak": 7, "water_run": 5,
                                       "sleep_run": 5, "total_steps": 200_000,
                                       "weight_goal_completed": True})), 7)

    def test_met_target_dates_and_longest_run(self):
        aggregates = {"2026-12-01": {"water_ml": 2000},
                      "2026-12-02": {"water_ml": 1500},
                      "2026-12-03": {"water_ml": 2500},
                      "2026-12-04": {"water_ml": 2000}}
        targets = {day: {"water_ml": 2000} for day in aggregates}
        met = met_target_dates(aggregates, targets, "water_ml", "water_ml")
        self.assertEqual(met, {"2026-12-01", "2026-12-03", "2026-12-04"})
        self.assertEqual(longest_run(met), 2)               # 03-04 joined
        self.assertEqual(longest_run(set()), 0)
        self.assertEqual(longest_run({"2026-12-01", "2026-12-05"}), 1)


class StreakHttpTests(BaseDbTest):
    """FR-18 pages and flows."""

    def _seed_steps_days(self, count):
        """Log 9000 steps for ``count`` days ending today."""
        self.signup_and_login("alice")
        responses = []
        for offset in range(count):
            day = (date.today() - timedelta(days=offset)).isoformat()
            responses.append(self.post("/log/steps", {"date": day,
                                                      "steps": "9000"}))
        return responses

    def test_dashboard_and_achievements_show_the_streak(self):
        self._seed_steps_days(6)
        dashboard = self.get("/")
        self.assertIn(b"Current streak: <strong>6 days</strong>", dashboard.data)
        page = self.get("/achievements")
        self.assertIn(b"Current streak: <strong>6 days</strong>", page.data)
        self.assertIn(b"Logging streak", page.data)
        self.assertIn(b"Milestones announce at 3, 7, 14, 30, 60 days",
                      page.data)

    def test_criterion_can_be_switched_and_validated(self):
        self._seed_steps_days(2)
        bad = self.post("/achievements/criterion", {"criterion": "whatever"})
        self.assertIn(b"criterion from the list", bad.data)
        good = self.post("/achievements/criterion", {"criterion": "active"})
        self.assertIn(b"Streak criterion saved", good.data)
        db, repos = self.open_repos()
        try:
            profile = repos.users.get_profile(self.user_id_of("alice"))
            self.assertEqual(profile["streak_criterion"], "active")
        finally:
            db.close()
        page = self.get("/achievements")
        self.assertIn(b"Current: 20+ active minutes", page.data)

    def test_milestone_announced_exactly_once_per_level(self):
        self.signup_and_login("alice")
        last = None
        for offset in range(3):
            day = (date.today() - timedelta(days=offset)).isoformat()
            last = self.post("/log/steps", {"date": day, "steps": "9000"})
        self.assertIn(b"Milestone reached: 3 days in a row", last.data)
        again = self.post("/log/water", {"date": "", "amount": "500"})
        self.assertNotIn(b"Milestone reached", again.data)
        db, repos = self.open_repos()
        try:
            profile = repos.users.get_profile(self.user_id_of("alice"))
            self.assertEqual(profile["streak_milestone"], 3)
        finally:
            db.close()
        page = self.get("/achievements")
        self.assertIn(b"Last announced: 3", page.data)


class BadgeHttpTests(BaseDbTest):
    """FR-19: earning badges through real records and the gallery page."""

    def test_first_record_earns_first_log(self):
        self.signup_and_login("alice")
        saved = self.post("/log/steps", {"date": "", "steps": "7000"})
        self.assertIn(b"Achievement Unlocked: First Log!", saved.data)
        page = self.get("/achievements")
        self.assertIn(b"First Log", page.data)
        self.assertIn(b"Earned", page.data)

    def test_five_day_water_run_earns_hydration_hero(self):
        self.signup_and_login("alice")
        last = None
        for offset in range(4, -1, -1):                     # oldest first
            day = (date.today() - timedelta(days=offset)).isoformat()
            last = self.post("/log/water", {"date": day, "amount": "2000"})
        self.assertIn(b"Achievement Unlocked: Hydration Hero!", last.data)

    def test_five_nights_sleep_earns_sleep_champion(self):
        self.signup_and_login("alice")
        last = None
        for offset in range(4, -1, -1):
            day = (date.today() - timedelta(days=offset)).isoformat()
            last = self.post("/log/sleep", {"date": day, "mode": "hours",
                                            "hours": "8"})
        self.assertIn(b"Achievement Unlocked: Sleep Champion!", last.data)

    def test_hundred_thousand_steps_earns_badge(self):
        self.signup_and_login("alice")
        saved = self.post("/log/steps", {"date": "", "steps": "100000"})
        self.assertIn(b"Achievement Unlocked: 100,000 Total Steps!",
                      saved.data)

    def test_completed_goal_earns_first_goal_completed(self):
        self.signup_and_login("alice")
        self.post("/goals", {"goal_type": "total_steps", "target": "5000",
                             "deadline": (date.today() + timedelta(days=30))
                             .isoformat()})
        saved = self.post("/log/steps", {"date": "", "steps": "5000"})
        self.assertIn(b"Goal completed", saved.data)
        self.assertIn(b"Achievement Unlocked: First Goal Completed!", saved.data)

    def test_locked_badges_show_their_condition(self):
        self.signup_and_login("fresh")
        page = self.get("/achievements")
        self.assertIn(b"Unlock:", page.data)
        self.assertIn(b"7-Day Streak", page.data)
        self.assertIn(b"Hydration Hero", page.data)
        self.assertNotIn(b"Earned 2", page.data)


if __name__ == "__main__":
    unittest.main()
