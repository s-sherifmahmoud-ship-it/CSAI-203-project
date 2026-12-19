"""Daily challenge tests (FR-20): averages, weakest metric, build rules,
suggestions, and the accept / skip / complete lifecycle over HTTP.

All text is general wellness guidance; the disclaimer must be rendered by
the view (asserted here).
"""
import unittest
from datetime import date, timedelta

from services.challenge import (build_challenge, challenge_met,
                                seven_day_averages, suggestions,
                                weakest_metric)
from tests.fixtures import BaseDbTest

TARGETS = {"steps": 8000, "active_minutes": 30, "water_ml": 2000,
           "sleep_hours": 8.0}


def _aggregates(steps=4000, active=15, water=1000, sleep=6.0, days=7):
    """``days`` identical aggregate rows ending today."""
    today = date(2026, 12, 19)
    return {(today - timedelta(days=offset)).isoformat():
            {"steps": steps, "active_minutes": active, "calories": 300,
             "water_ml": water, "sleep_hours": sleep}
            for offset in range(days)}


class AveragesTests(unittest.TestCase):
    """seven_day_averages (FR-20)."""

    def test_full_week_average_and_percent(self):
        today = date(2026, 12, 19)
        targets = {today.isoformat(): dict(TARGETS)}
        out = seven_day_averages(_aggregates(), targets, today)
        self.assertEqual(out["steps"]["average"], 4000)
        self.assertEqual(out["steps"]["percent"], 50)       # 4000/8000
        self.assertEqual(out["water_ml"]["percent"], 50)
        self.assertEqual(out["sleep_hours"]["percent"], 75)

    def test_missing_days_count_as_zero(self):
        today = date(2026, 12, 19)
        targets = {today.isoformat(): dict(TARGETS)}
        out = seven_day_averages({}, targets, today)
        self.assertEqual(out["steps"]["average"], 0)
        self.assertEqual(out["steps"]["percent"], 0)

    def test_zero_target_gives_zero_percent(self):
        today = date(2026, 12, 19)
        out = seven_day_averages(_aggregates(), {today.isoformat(): {}}, today)
        self.assertEqual(out["steps"]["percent"], 0)        # no division by zero


class WeakestMetricTests(unittest.TestCase):
    """weakest_metric picks the lowest percent of target."""

    def test_lowest_percent_wins(self):
        averages = {name: {"percent": 100} for name in
                    ("steps", "active_minutes", "water_ml", "sleep_hours")}
        averages["water_ml"]["percent"] = 20
        self.assertEqual(weakest_metric(averages), "water_ml")

    def test_ties_follow_the_metric_order(self):
        averages = {name: {"percent": 0} for name in
                    ("steps", "active_minutes", "water_ml", "sleep_hours")}
        self.assertEqual(weakest_metric(averages), "steps")
        averages["active_minutes"]["percent"] = -1
        self.assertEqual(weakest_metric(averages), "active_minutes")

    def test_all_full_targets_prefers_steps(self):
        averages = {name: {"percent": 100} for name in
                    ("steps", "active_minutes", "water_ml", "sleep_hours")}
        self.assertEqual(weakest_metric(averages), "steps")


class BuildChallengeTests(unittest.TestCase):
    """build_challenge follows the predefined rule list."""

    def _avg(self, metric, average, percent, target):
        averages = {name: {"average": 0, "percent": 0, "target": 0}
                    for name in ("steps", "active_minutes", "water_ml",
                                 "sleep_hours")}
        averages[metric] = {"average": average, "percent": percent,
                            "target": target}
        return averages

    def test_steps_challenge_uses_yesterday_plus_thousand(self):
        challenge = build_challenge("steps",
                                    self._avg("steps", 4000, 50, 8000),
                                    {"steps": 5000}, TARGETS)
        self.assertEqual(challenge["target_value"], 6000)
        self.assertEqual(challenge["text"], "Walk 6,000 steps today")

    def test_steps_without_yesterday_uses_the_average(self):
        challenge = build_challenge("steps",
                                    self._avg("steps", 4000.4, 50, 8000),
                                    None, TARGETS)
        self.assertEqual(challenge["target_value"], 5001)   # ceil(4000.4+1000)

    def test_water_active_and_sleep_rules(self):
        water = build_challenge("water_ml",
                                self._avg("water_ml", 1000, 50, 2000),
                                None, TARGETS)
        self.assertEqual(water["target_value"], 1750)       # 1000+750 -> /50*50
        self.assertIn("1,750 ml", water["text"])
        active = build_challenge("active_minutes",
                                 self._avg("active_minutes", 12, 40, 30),
                                 None, TARGETS)
        self.assertEqual(active["target_value"], 25)        # ceil(12/5)*5+10
        sleep = build_challenge("sleep_hours",
                                self._avg("sleep_hours", 6.0, 75, 8.0),
                                None, TARGETS)
        self.assertEqual(sleep["target_value"], 6.5)        # min(8, 6.0+0.5)


class SuggestionsTests(unittest.TestCase):
    """suggestions: up to three, rule-derived."""

    def _averages(self, active_percent):
        averages = {name: {"average": 0, "percent": 100, "target": 8000}
                    for name in ("steps", "active_minutes", "water_ml",
                                 "sleep_hours")}
        averages["active_minutes"]["percent"] = active_percent
        return averages

    def test_never_more_than_three(self):
        out = suggestions("steps", self._averages(50), has_active_goal=True)
        self.assertEqual(len(out), 3)
        self.assertLessEqual(len(suggestions("water_ml",
                                             self._averages(100), False)), 3)

    def test_weakest_metric_tip_comes_first(self):
        out = suggestions("water_ml", self._averages(100), False)
        self.assertIn("bottle", out[0])

    def test_full_activity_without_goal_keeps_it_short(self):
        out = suggestions("steps", self._averages(100), False)
        self.assertEqual(len(out), 2)                       # tip + stretch break
        self.assertNotIn("Stand up", " ".join(out))         # active already met


class ChallengeMetTests(unittest.TestCase):
    """challenge_met boundary rules."""

    def test_equal_or_higher_satisfies(self):
        self.assertTrue(challenge_met("steps", 1000, {"steps": 1000}))
        self.assertTrue(challenge_met("steps", 1000, {"steps": 1500}))

    def test_below_or_missing_does_not(self):
        self.assertFalse(challenge_met("steps", 1000, {"steps": 999}))
        self.assertFalse(challenge_met("steps", 1000, {}))
        self.assertFalse(challenge_met("steps", 1000, {"steps": None}))


class ChallengeHttpTests(BaseDbTest):
    """FR-20 lifecycle over HTTP: create, accept, skip, complete."""

    def _challenge_row(self):
        db, repos = self.open_repos()
        try:
            return repos.challenges.get_challenge(self.user_id_of("alice"),
                                                  date.today().isoformat())
        finally:
            db.close()

    def test_dashboard_creates_todays_challenge_with_disclaimer(self):
        self.signup_and_login("alice")
        page = self.get("/")
        self.assertIn(b"Today's challenge", page.data)
        self.assertIn(b"not medical advice", page.data)
        self.assertIn(b"Take a short walk after a meal", page.data)  # weakest tip
        row = self._challenge_row()
        self.assertIsNotNone(row)
        self.assertEqual(row["status"], "Pending")
        self.assertEqual(row["metric"], "steps")      # fresh user: all at 0%

    def test_accept_skip_and_double_accept(self):
        self.signup_and_login("alice")
        self.get("/")                                 # ensure today's challenge
        accepted = self.post("/challenge/accept")
        self.assertIn(b"Challenge accepted", accepted.data)
        self.assertEqual(self._challenge_row()["status"], "Accepted")
        again = self.post("/challenge/accept")
        self.assertIn(b"already Accepted", again.data)
        skipped = self.post("/challenge/skip")
        self.assertIn(b"Challenge skipped", skipped.data)
        self.assertEqual(self._challenge_row()["status"], "Skipped")
        reaccepted = self.post("/challenge/accept")   # Skipped -> Accepted
        self.assertIn(b"Challenge accepted", reaccepted.data)
        self.assertEqual(self._challenge_row()["status"], "Accepted")
        page = self.get("/")
        self.assertIn(b">Skip</button>", page.data)   # accepted state shows Skip

    def test_challenge_completes_when_the_metric_is_met(self):
        self.signup_and_login("alice")
        self.get("/")                                 # creates: Walk 1,000 steps
        row = self._challenge_row()
        self.assertEqual(row["target_value"], 1000)   # no history -> avg+1000
        saved = self.post("/log/steps", {"date": "", "steps": "1000"})
        self.assertIn(b"Daily challenge completed. Great work!", saved.data)
        self.assertEqual(self._challenge_row()["status"], "Completed")
        page = self.get("/")
        self.assertNotIn(b">Accept</button>", page.data)

    def test_accept_without_a_challenge_reports_it(self):
        self.signup_and_login("alice")   # login lands on the dashboard, which
        # auto-creates today's challenge; remove it to reach the "no
        # challenge yet" state this test is about.
        db, repos = self.open_repos()
        try:
            db.execute("DELETE FROM challenges WHERE user_id = %s",
                       (self.user_id_of("alice"),))
        finally:
            db.close()
        result = self.post("/challenge/accept")
        self.assertIn(b"no challenge for today", result.data)


if __name__ == "__main__":
    unittest.main()
