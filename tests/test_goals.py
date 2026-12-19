"""Fitness goal tests (FR-11): validation, CRUD and completion percentage.

NFR-05 requires >=3 tests (normal, boundary, invalid) for the goal
percentage calculation - covered here in the pure math class, with the HTTP
class proving the full create -> recompute -> complete -> edit -> delete
flow against the database.
"""
import unittest
from datetime import date, timedelta

from services.goals import goal_percent, goal_status
from tests.fixtures import BaseDbTest


class GoalPercentTests(unittest.TestCase):
    """Pure goal percentage rules (normal / boundary / invalid)."""

    def test_weight_loss_goal_normal(self):
        goal = {"goal_type": "weight", "target_value": 65, "start_value": 70}
        facts = {"current_weight": 67.5}
        self.assertEqual(goal_percent(goal, facts), 50)

    def test_weight_gain_and_equal_boundary(self):
        gain = {"goal_type": "weight", "target_value": 65, "start_value": 60}
        self.assertEqual(goal_percent(gain, {"current_weight": 62.5}), 50)
        self.assertEqual(goal_percent(gain, {"current_weight": 70}), 100)  # past target
        equal = {"goal_type": "weight", "target_value": 65, "start_value": 65}
        self.assertEqual(goal_percent(equal, {"current_weight": 65}), 100)

    def test_other_goal_types_and_invalid_targets(self):
        weekly = {"goal_type": "weekly_exercise", "target_value": 150,
                  "start_value": 0}
        self.assertEqual(goal_percent(weekly, {"weekly_minutes": 75}), 50)
        self.assertEqual(goal_percent(weekly, {"weekly_minutes": 400}), 100)  # capped
        steps = {"goal_type": "total_steps", "target_value": 100000,
                 "start_value": 0}
        self.assertEqual(goal_percent(steps, {"total_steps": 50000}), 50)
        sleep = {"goal_type": "nightly_sleep", "target_value": 8, "start_value": 0}
        self.assertEqual(goal_percent(sleep, {"avg_sleep_hours": 4}), 50)
        broken = {"goal_type": "total_steps", "target_value": 0, "start_value": 0}
        self.assertEqual(goal_percent(broken, {"total_steps": 10}), 0)  # invalid
        missing = {"goal_type": "weight", "target_value": 65, "start_value": 70}
        self.assertEqual(goal_percent(missing, {"current_weight": None}), 0)


class GoalStatusTests(unittest.TestCase):
    """Active / Completed / Expired transitions (normal / boundary / invalid)."""

    def test_active_then_completed_at_100(self):
        future = (date.today() + timedelta(days=10)).isoformat()
        self.assertEqual(goal_status(99, future), "Active")
        self.assertEqual(goal_status(100, future), "Completed")

    def test_expired_after_deadline_and_completed_wins(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.assertEqual(goal_status(50, yesterday), "Expired")
        self.assertEqual(goal_status(100, yesterday), "Completed")  # frozen
        self.assertEqual(goal_status(40, yesterday, already_completed=True),
                         "Completed")

    def test_zero_percent_and_invalid_deadline(self):
        future = (date.today() + timedelta(days=5)).isoformat()
        self.assertEqual(goal_status(0, future), "Active")
        self.assertEqual(goal_status(100, None), "Completed")  # completes first
        with self.assertRaises(ValueError):                     # deadline is DATE
            goal_status(50, "not-a-date")


class GoalHttpTests(BaseDbTest):
    """CRUD and recomputation through the interface (FR-11)."""

    def test_create_goal_shows_percentage_and_validation(self):
        self.signup_and_login("alice")
        self.post("/log/weight", {"date": "", "weight": "80"})
        result = self.post("/goals", {"goal_type": "weight", "target": "75",
                                      "deadline": (date.today() + timedelta(days=30))
                                      .isoformat()})
        self.assertIn(b"Goal created", result.data)
        page = self.get("/goals")
        self.assertIn(b"Reach a target weight", page.data)
        self.assertIn(b"Active", page.data)

    def test_past_deadline_and_bad_target_rejected(self):
        self.signup_and_login("alice")
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        result = self.post("/goals", {"goal_type": "total_steps", "target": "abc",
                                      "deadline": yesterday})
        self.assertIn(b"Deadline must be a date in the future", result.data)
        result = self.post("/goals", {"goal_type": "bogus", "target": "10",
                                      "deadline": "2030-01-01"})
        self.assertIn(b"goal type", result.data)

    def test_related_record_save_completes_goal_with_notice(self):
        self.signup_and_login("alice")
        self.post("/goals", {"goal_type": "total_steps", "target": "5000",
                             "deadline": (date.today() + timedelta(days=30))
                             .isoformat()})
        page = self.get("/goals")
        self.assertIn(b"0%", page.data)
        saved = self.post("/log/steps", {"date": "", "steps": "5000"})
        self.assertIn(b"Goal completed", saved.data)      # notice on completion
        page = self.get("/goals")
        self.assertIn(b"Completed", page.data)

    def test_edit_and_delete_goal(self):
        self.signup_and_login("alice")
        self.post("/goals", {"goal_type": "total_steps", "target": "5000",
                             "deadline": (date.today() + timedelta(days=30))
                             .isoformat()})
        db, repos = self.open_repos()
        try:
            goal_id = repos.goals.list_goals(self.user_id_of("alice"))[0]["goal_id"]
        finally:
            db.close()
        edited = self.post(f"/goals/{goal_id}/edit",
                           {"goal_type": "total_steps", "target": "9000",
                            "deadline": (date.today() + timedelta(days=60))
                            .isoformat()})
        self.assertIn(b"Goal updated", edited.data)
        db, repos = self.open_repos()
        try:
            self.assertEqual(
                repos.goals.get_goal(self.user_id_of("alice"), goal_id)["target_value"],
                9000)
        finally:
            db.close()
        deleted = self.post(f"/goals/{goal_id}/delete")
        self.assertIn(b"Goal deleted", deleted.data)
        db, repos = self.open_repos()
        try:
            self.assertIsNone(repos.goals.get_goal(self.user_id_of("alice"), goal_id))
        finally:
            db.close()

    def test_goal_expires_when_deadline_passes(self):
        """A directly backdated goal becomes Expired on the next recompute."""
        self.signup_and_login("alice")
        db, repos = self.open_repos()
        try:
            uid = self.user_id_of("alice")
            repos.goals.create_goal(uid, "total_steps", 1_000_000, 0,
                                    (date.today() - timedelta(days=1)).isoformat())
        finally:
            db.close()
        self.post("/log/steps", {"date": "", "steps": "10"})   # triggers recompute
        page = self.get("/goals")
        self.assertIn(b"Expired", page.data)

    def test_sleep_goal_completes_from_sleep_record(self):
        self.signup_and_login("alice")
        self.post("/goals", {"goal_type": "nightly_sleep", "target": "7",
                             "deadline": (date.today() + timedelta(days=30))
                             .isoformat()})
        saved = self.post("/log/sleep", {"date": "", "mode": "hours", "hours": "7"})
        self.assertIn(b"Goal completed", saved.data)


if __name__ == "__main__":
    unittest.main()
