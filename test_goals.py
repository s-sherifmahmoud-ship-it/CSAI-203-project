"""Fitness goals and completion percentage (FR-11)."""
import unittest

import config
from tests.support import DatabaseTestCase, day


class GoalCase(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.s.complete_profile("175", "70")

    def goal(self, index=0):
        return self.s.insight.list_goals().data["goals"][index]


class TestCreateGoals(GoalCase):
    def test_every_goal_type_can_be_created(self):
        for kind, target in (("weight", "65"), ("weekly_exercise", "150"), ("total_steps", "50000"),
                             ("nightly_sleep", "8")):
            result = self.s.insight.create_goal(kind, target, day(30))
            self.assertTrue(result.ok, kind)
        self.assertEqual(len(self.s.insight.list_goals().data["goals"]), 4)

    def test_the_new_goal_has_a_label_and_the_days_left(self):
        self.s.insight.create_goal("total_steps", "50000", day(30))
        goal = self.goal()
        self.assertEqual(goal["label"], "Walk N total steps")
        self.assertEqual(goal["remaining_days"], 30)
        self.assertEqual(goal["status"], "Active")

    def test_deadline_must_be_in_the_future(self):
        for deadline in (day(0), day(-1), ""):
            result = self.s.insight.create_goal("total_steps", "50000", deadline)
            self.assertFalse(result.ok, deadline)
            self.assertIn("deadline", result.field_errors)
        self.assertTrue(self.s.insight.create_goal("total_steps", "50000", day(1)).ok)

    def test_deadline_cannot_be_more_than_ten_years_away(self):
        self.assertFalse(self.s.insight.create_goal("total_steps", "50000", day(config.GOAL_DEADLINE_MAX_DAYS + 1)).ok)

    def test_target_limits(self):
        low, high = config.GOAL_TYPES["weekly_exercise"][2]
        self.assertTrue(self.s.insight.create_goal("weekly_exercise", str(low), day(7)).ok)
        self.assertTrue(self.s.insight.create_goal("weekly_exercise", str(high), day(7)).ok)
        self.assertFalse(self.s.insight.create_goal("weekly_exercise", str(low - 1), day(7)).ok)
        self.assertFalse(self.s.insight.create_goal("weekly_exercise", "abc", day(7)).ok)

    def test_unknown_goal_type(self):
        self.assertFalse(self.s.insight.create_goal("fly", "5", day(7)).ok)

    def test_weight_goal_needs_a_starting_weight_that_differs_from_the_target(self):
        fresh = self.stack()
        self.assertIn("weight", fresh.insight.create_goal("weight", "65", day(30)).field_errors["target"].lower())
        self.assertFalse(self.s.insight.create_goal("weight", "70", day(30)).ok)  # same as the current weight


class TestProgress(GoalCase):
    def test_total_steps_counts_from_the_day_the_goal_was_made(self):
        self.s.health.save_steps(day(-1), "3000")  # before the goal: not counted
        self.s.insight.create_goal("total_steps", "10000", day(30))
        self.assertEqual(self.goal()["completion_percentage"], 0)
        self.s.health.save_steps("", "5000")
        self.assertEqual(self.goal()["completion_percentage"], 50)

    def test_weight_goal_loss(self):
        self.s.insight.create_goal("weight", "65", day(30))  # 70 -> 65
        self.s.health.save_weight("", "67.5")
        self.assertEqual(self.goal()["completion_percentage"], 50)

    def test_weight_goal_gain(self):
        self.s.insight.create_goal("weight", "75", day(30))  # 70 -> 75
        self.s.health.save_weight("", "72.5")
        self.assertEqual(self.goal()["completion_percentage"], 50)

    def test_weekly_exercise_counts_the_last_seven_days(self):
        self.s.insight.create_goal("weekly_exercise", "100", day(30))
        self.s.health.save_exercise("", "Walking", "30", "Light")
        self.s.health.save_exercise(day(-3), "Walking", "20", "Light")
        self.s.health.save_exercise(day(-10), "Walking", "60", "Light")  # older than a week
        self.assertEqual(self.goal()["completion_percentage"], 50)

    def test_nightly_sleep_uses_the_average_of_the_last_nights(self):
        self.s.insight.create_goal("nightly_sleep", "8", day(30))
        self.s.health.save_sleep("", "hours", hours_text="6")
        self.s.health.save_sleep(day(-1), "hours", hours_text="8")
        self.assertEqual(self.goal()["completion_percentage"], 87.5)  # average 7 of 8 hours

    def test_percentage_is_capped_at_100(self):
        self.s.insight.create_goal("total_steps", "1000", day(30))
        self.s.health.save_steps("", "5000")
        goal = self.goal()
        self.assertEqual((goal["completion_percentage"], goal["status"]), (100, "Completed"))


class TestStatusAndNotices(GoalCase):
    def test_completion_shows_a_notice_and_awards_badges(self):
        self.s.insight.create_goal("total_steps", "1000", day(30))
        result = self.s.health.save_steps("", "1000")
        notices = " ".join(result.data["notices"])
        self.assertIn("Goal completed", notices)
        self.assertIn("First Goal Completed", notices)

    def test_weight_goal_reached_badge(self):
        self.s.insight.create_goal("weight", "65", day(30))
        result = self.s.health.save_weight("", "64.5")
        self.assertIn("Weight Goal Reached", " ".join(result.data["notices"]))

    def test_completed_goals_stay_completed(self):
        self.s.insight.create_goal("weekly_exercise", "10", day(30))
        self.s.health.save_exercise("", "Walking", "30", "Light")
        self.assertEqual(self.goal()["status"], "Completed")
        self.s.history.delete_record("exercise", self.s.history.list_history("exercise").data["rows"][0]["id"])
        self.assertEqual(self.goal()["status"], "Completed")

    def test_a_goal_expires_after_its_deadline(self):
        self.s.insight.create_goal("total_steps", "50000", day(5))
        self.s.db.execute("UPDATE goals SET deadline = %s WHERE user_id = %s", (day(-1), self.s.uid))
        self.assertEqual(self.goal()["status"], "Expired")
        self.assertEqual(self.goal()["remaining_days"], 0)

    def test_the_deadline_day_itself_is_still_active(self):
        self.s.insight.create_goal("total_steps", "50000", day(5))
        self.s.db.execute("UPDATE goals SET deadline = %s WHERE user_id = %s", (day(0), self.s.uid))
        self.assertEqual(self.goal()["status"], "Active")


class TestEditAndDelete(GoalCase):
    def test_edit_changes_target_and_deadline_and_recalculates(self):
        self.s.insight.create_goal("total_steps", "10000", day(30))
        self.s.health.save_steps("", "5000")
        goal_id = self.goal()["goal_id"]
        self.assertTrue(self.s.insight.update_goal(goal_id, "20000", day(60)).ok)
        edited = self.goal()
        self.assertEqual((edited["target_value"], edited["completion_percentage"]), (20000, 25))
        self.assertEqual(edited["remaining_days"], 60)

    def test_editing_an_expired_goal_with_a_new_deadline_makes_it_active_again(self):
        self.s.insight.create_goal("total_steps", "50000", day(5))
        self.s.db.execute("UPDATE goals SET deadline = %s WHERE user_id = %s", (day(-1), self.s.uid))
        goal_id = self.goal()["goal_id"]
        self.assertEqual(self.goal()["status"], "Expired")
        self.s.insight.update_goal(goal_id, "50000", day(20))
        self.assertEqual(self.goal()["status"], "Active")

    def test_edit_is_validated(self):
        self.s.insight.create_goal("total_steps", "10000", day(30))
        goal_id = self.goal()["goal_id"]
        self.assertFalse(self.s.insight.update_goal(goal_id, "1", day(30)).ok)
        self.assertFalse(self.s.insight.update_goal(goal_id, "10000", day(-1)).ok)
        self.assertFalse(self.s.insight.update_goal(99999, "10000", day(30)).ok)

    def test_delete(self):
        self.s.insight.create_goal("total_steps", "10000", day(30))
        goal_id = self.goal()["goal_id"]
        self.assertTrue(self.s.insight.delete_goal(goal_id).ok)
        self.assertEqual(self.s.insight.list_goals().data["goals"], [])
        self.assertFalse(self.s.insight.delete_goal(goal_id).ok)

    def test_nobody_else_can_change_or_delete_my_goal(self):
        self.s.insight.create_goal("total_steps", "10000", day(30))
        goal_id = self.goal()["goal_id"]
        other = self.stack()
        self.assertFalse(other.insight.update_goal(goal_id, "20000", day(30)).ok)
        self.assertFalse(other.insight.delete_goal(goal_id).ok)
        self.assertIsNone(other.insight.get_goal(goal_id))
        self.assertEqual(self.goal()["target_value"], 10000)


if __name__ == "__main__":
    unittest.main()
