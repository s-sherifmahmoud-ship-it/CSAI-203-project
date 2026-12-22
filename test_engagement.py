"""Reminders, streaks, badges and the daily challenge (FR-17 to FR-20)."""
import unittest
from datetime import datetime, timedelta

import config
from tests.support import DatabaseTestCase, day, load_fixture

MONDAY = datetime(2026, 6, 15, 9, 0, 0)  # a Monday


def at(hour, minute=0, second=0, days=0):
    """A time on the Monday above (plus some days)."""
    return datetime(2026, 6, 15, hour, minute, second) + timedelta(days=days)


class TestReminderRules(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()

    def save(self, title="Drink water", time="10:00", repeat="daily", days=(), category="Water", **kw):
        return self.s.engagement.save_reminder(title, time, repeat, list(days), category, now=kw.pop("now", MONDAY), **kw)

    def test_create_and_list(self):
        self.assertTrue(self.save().ok)
        reminder = self.s.engagement.list_reminders()[0]
        self.assertEqual((reminder["title"], reminder["repeat_days"], reminder["is_enabled"]), ("Drink water", "Daily", 1))

    def test_weekdays_are_stored_in_week_order(self):
        self.save(repeat="days", days=("Fri", "Mon", "Wed"))
        self.assertEqual(self.s.engagement.list_reminders()[0]["repeat_days"], "Mon,Wed,Fri")

    def test_validation_names_each_problem(self):
        result = self.save(title=" ", time="25:00", repeat="days", days=(), category="Gym")
        self.assertEqual(set(result.field_errors), {"title", "time", "days", "category"})
        self.assertIn("repeat", self.save(repeat="sometimes").field_errors)
        self.assertIn("title", self.save(title="x" * 101).field_errors)
        self.assertTrue(self.save(title="x" * 100).ok)

    def test_every_category_is_accepted(self):
        for category in config.REMINDER_CATEGORIES:
            self.assertTrue(self.save(category=category).ok, category)

    def test_edit_enable_disable_delete(self):
        self.save()
        rid = self.s.engagement.list_reminders()[0]["reminder_id"]
        self.assertTrue(self.save(title="Stretch", time="18:30", reminder_id=rid).ok)
        self.assertEqual(self.s.engagement.get_reminder(rid)["time_of_day"][:5], "18:30")
        self.assertTrue(self.s.engagement.set_reminder_enabled(rid, False).ok)
        self.assertEqual(self.s.engagement.get_reminder(rid)["is_enabled"], 0)
        self.assertTrue(self.s.engagement.delete_reminder(rid).ok)
        self.assertFalse(self.s.engagement.delete_reminder(rid).ok)

    def test_nobody_else_can_touch_my_reminder(self):
        self.save()
        rid = self.s.engagement.list_reminders()[0]["reminder_id"]
        other = self.stack()
        self.assertFalse(other.engagement.delete_reminder(rid).ok)
        self.assertFalse(other.engagement.set_reminder_enabled(rid, False).ok)
        self.assertFalse(other.engagement.respond_to_reminder(rid, "done").ok)
        self.assertIsNone(other.engagement.get_reminder(rid))
        self.assertEqual(len(self.s.engagement.list_reminders()), 1)


class TestReminderTiming(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.e = self.s.engagement

    def make(self, time="10:00", repeat="daily", days=(), created=MONDAY):
        self.e.save_reminder("Drink water", time, repeat, list(days), "Water", now=created)
        return self.e.list_reminders()[0]["reminder_id"]

    def test_due_at_the_scheduled_time_once_per_slot(self):
        self.make()
        self.assertEqual(self.e.due_reminders(at(9, 59, 30), since=MONDAY), [])
        self.assertEqual(len(self.e.due_reminders(at(10, 0, 20), since=MONDAY)), 1)
        self.assertEqual(self.e.due_reminders(at(10, 0, 50), since=MONDAY), [])  # not shown twice

    def test_due_again_the_next_day(self):
        self.make()
        self.e.due_reminders(at(10, 0, 20), since=MONDAY)
        self.assertEqual(len(self.e.due_reminders(at(10, 0, 20, days=1), since=at(8, days=1))), 1)

    def test_selected_weekdays_only(self):
        self.make(repeat="days", days=("Mon",))
        self.assertEqual(self.e.due_reminders(at(10, 0, 20, days=1), since=at(8, days=1)), [])  # Tuesday
        self.assertEqual(len(self.e.due_reminders(at(10, 0, 20), since=MONDAY)), 1)

    def test_a_disabled_reminder_is_silent(self):
        rid = self.make()
        self.e.set_reminder_enabled(rid, False, now=MONDAY)
        self.assertEqual(self.e.due_reminders(at(10, 0, 20), since=MONDAY), [])

    def test_a_reminder_made_after_its_time_waits_for_tomorrow(self):
        self.make(time="09:00", created=at(9, 30))
        self.assertEqual(self.e.due_reminders(at(9, 31), since=at(9, 30)), [])
        self.assertEqual(len(self.e.due_reminders(at(9, 0, 20, days=1), since=at(8, days=1))), 1)

    def test_snooze_repeats_after_ten_minutes(self):
        rid = self.make()
        self.e.due_reminders(at(10, 0, 20), since=MONDAY)
        self.assertTrue(self.e.respond_to_reminder(rid, "snooze", now=at(10, 0, 40)).ok)
        self.assertEqual(self.e.due_reminders(at(10, 5), since=MONDAY), [])
        self.assertEqual(len(self.e.due_reminders(at(10, 11), since=MONDAY)), 1)
        self.assertEqual(self.e.due_reminders(at(10, 12), since=MONDAY), [])  # the snooze is used up

    def test_done_closes_the_popup(self):
        rid = self.make()
        self.e.due_reminders(at(10, 0, 20), since=MONDAY)
        self.assertTrue(self.e.respond_to_reminder(rid, "done", now=at(10, 1)).ok)
        self.assertEqual(self.e.due_reminders(at(10, 2), since=MONDAY), [])
        self.assertFalse(self.e.respond_to_reminder(rid, "dance").ok)

    def test_a_reminder_that_came_due_before_login_is_listed_as_missed(self):
        rid = self.make(time="09:00", created=at(8, 0))
        missed = self.e.missed_reminders(since=at(10, 0), now=at(10, 0, 5))
        self.assertEqual([m["reminder_id"] for m in missed], [rid])
        self.assertEqual(missed[0]["missed_at"], "2026-06-15 09:00")
        self.assertEqual(self.e.due_reminders(at(10, 0, 5), since=at(10, 0)), [])  # no popup for it

    def test_done_clears_a_missed_reminder(self):
        rid = self.make(time="09:00", created=at(8, 0))
        self.e.respond_to_reminder(rid, "done", now=at(10, 1))
        self.assertEqual(self.e.missed_reminders(since=at(10, 0), now=at(10, 2)), [])

    def test_a_reminder_shown_while_logged_in_is_not_missed(self):
        self.make()
        self.e.due_reminders(at(10, 0, 20), since=at(9, 30))
        self.assertEqual(self.e.missed_reminders(since=at(9, 30), now=at(10, 5)), [])


class TestStreaks(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        load_fixture(self.s)

    def streaks(self):
        return self.s.engagement.get_streaks().data

    def test_current_and_longest_for_both_streaks(self):
        data = self.streaks()
        self.assertEqual((data["consistency"]["current"], data["consistency"]["longest"]), (3, 3))
        self.assertEqual((data["logging"]["current"], data["logging"]["longest"]), (3, 3))
        self.assertEqual(data["next_milestone"], 7)

    def test_choosing_another_rule_changes_the_streak(self):
        self.assertTrue(self.s.engagement.set_streak_criterion("water_100").ok)
        data = self.streaks()
        # water target met on days -6, -4 and -1 only; today is not met yet, so the streak ends yesterday
        self.assertEqual((data["consistency"]["current"], data["consistency"]["longest"]), (1, 1))
        self.assertEqual(data["criterion"], "water_100")

    def test_every_rule_is_available_and_others_are_refused(self):
        for key in config.STREAK_CRITERIA:
            self.assertTrue(self.s.engagement.set_streak_criterion(key).ok, key)
        self.assertFalse(self.s.engagement.set_streak_criterion("whatever").ok)

    def test_the_milestone_was_announced_once_while_logging(self):
        self.assertEqual(self.s.users.get_profile(self.s.uid)["last_milestone"], 3)
        self.assertEqual([n for n in self.s.engagement.after_record_change() if "Milestone" in n], [])

    def test_a_new_milestone_is_announced(self):
        self.s.users.set_last_milestone(self.s.uid, 0)
        notices = self.s.engagement.after_record_change()
        self.assertTrue(any("3-day streak" in n for n in notices))

    def test_a_broken_streak_forgets_the_milestone(self):
        self.s.users.set_last_milestone(self.s.uid, 7)
        self.assertEqual([n for n in self.s.engagement.after_record_change() if "Milestone" in n], [])
        self.assertEqual(self.s.users.get_profile(self.s.uid)["last_milestone"], 3)

    def test_a_streak_survives_until_a_whole_day_is_missed(self):
        t = self.stack()
        t.complete_profile()
        t.health.save_steps(day(-2), "8000")
        t.health.save_steps(day(-1), "8000")
        self.assertEqual(t.engagement.get_streaks().data["consistency"]["current"], 2)  # today still open
        u = self.stack()
        u.complete_profile()
        u.health.save_steps(day(-3), "8000")
        u.health.save_steps(day(-2), "8000")
        self.assertEqual(u.engagement.get_streaks().data["consistency"]["current"], 0)  # yesterday was missed
        self.assertEqual(u.engagement.get_streaks().data["consistency"]["longest"], 2)

    def test_a_new_user_has_no_streak(self):
        fresh = self.stack()
        data = fresh.engagement.get_streaks().data
        self.assertEqual((data["consistency"]["current"], data["logging"]["longest"]), (0, 0))


class TestBadges(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.s.complete_profile()

    def earned(self):
        return {b["name"] for b in self.s.engagement.get_badges().data["earned"]}

    def fill_days(self, count, steps="8000", water="2000", hours="8"):
        for back in range(count - 1, -1, -1):
            self.s.health.save_steps(day(-back), steps, "replace")
            self.s.health.save_water(day(-back), water)
            self.s.health.save_sleep(day(-back), "hours", hours_text=hours, replace=True)

    def test_there_are_seven_badges_and_all_start_locked(self):
        data = self.s.engagement.get_badges().data
        self.assertEqual((len(data["earned"]), len(data["locked"])), (0, 7))
        self.assertTrue(all(b["description"] for b in data["locked"]))

    def test_first_log(self):
        self.s.health.save_water("", "250")
        self.assertEqual(self.earned(), {"First Log"})

    def test_hydration_hero_and_sleep_champion_need_five_days_in_a_row(self):
        self.fill_days(4)
        self.assertNotIn("Hydration Hero", self.earned())
        self.assertNotIn("Sleep Champion", self.earned())
        self.s.health.save_water(day(-4), "2000")
        self.s.health.save_sleep(day(-4), "hours", hours_text="8", replace=True)
        self.assertTrue({"Hydration Hero", "Sleep Champion"} <= self.earned())

    def test_a_gap_breaks_the_run(self):
        for back in (6, 5, 4, 2, 1):  # day -3 is missing
            self.s.health.save_water(day(-back), "2000")
        self.assertNotIn("Hydration Hero", self.earned())

    def test_seven_day_streak(self):
        self.fill_days(6)
        self.assertNotIn("7-Day Streak", self.earned())
        self.s.health.save_steps(day(-6), "8000")
        self.assertIn("7-Day Streak", self.earned())

    def test_hundred_thousand_steps(self):
        self.s.health.save_steps("", "99999")
        self.assertNotIn("100,000 Total Steps", self.earned())
        self.s.health.save_steps(day(-1), "1")
        self.assertIn("100,000 Total Steps", self.earned())

    def test_each_badge_is_awarded_once_with_its_date(self):
        self.s.health.save_steps("", "100")
        self.s.health.save_steps("", "200", "replace")
        data = self.s.engagement.get_badges().data["earned"]
        self.assertEqual([b["name"] for b in data], ["First Log"])
        self.assertEqual(data[0]["date_earned"], day())

    def test_badges_of_one_user_are_not_shown_to_another(self):
        self.s.health.save_steps("", "100")
        self.assertEqual(self.stack().engagement.get_badges().data["earned"], [])


class TestDailyChallenge(DatabaseTestCase):
    def test_a_new_user_gets_a_simple_starter_challenge(self):
        s = self.stack()
        data = s.engagement.get_challenge().data
        self.assertEqual((data["metric"], data["status"], data["target_value"]), ("water", "Pending", 2000))
        self.assertIn("Start simple", data["text"])

    def test_there_is_one_challenge_per_day(self):
        s = self.stack()
        s.engagement.get_challenge()
        s.engagement.get_challenge()
        self.assertEqual(len(s.db.fetch_all("SELECT * FROM challenges WHERE user_id = %s", (s.uid,))), 1)

    def test_it_follows_the_weakest_metric_of_the_last_seven_days(self):
        s = self.stack()
        load_fixture(s, end=datetime.now().date() - timedelta(days=1))
        data = s.engagement.get_challenge().data
        # 7-day averages: steps 82%, active 79%, water 71%, sleep 93%: water is the weakest
        self.assertEqual(data["metric"], "water")
        self.assertEqual(data["target_value"], 1950)
        self.assertIn("3 extra glasses", data["text"])

    def test_the_status_flow_pending_accepted_skipped(self):
        s = self.stack()
        s.engagement.get_challenge()
        self.assertTrue(s.engagement.respond_to_challenge("accept").ok)
        self.assertEqual(s.engagement.get_challenge().data["status"], "Accepted")
        self.assertTrue(s.engagement.respond_to_challenge("skip").ok)
        self.assertEqual(s.engagement.get_challenge().data["status"], "Skipped")
        self.assertFalse(s.engagement.respond_to_challenge("skip").ok)

    def test_it_completes_itself_when_the_target_is_reached(self):
        s = self.stack()
        s.complete_profile()
        s.engagement.get_challenge()
        s.engagement.respond_to_challenge("accept")
        s.health.save_water("", "2000")
        self.assertEqual(s.engagement.get_challenge().data["status"], "Completed")
        self.assertFalse(s.engagement.respond_to_challenge("skip").ok)

    def test_a_pending_challenge_can_also_complete(self):
        s = self.stack()
        s.complete_profile()
        s.engagement.get_challenge()
        s.health.save_water("", "2500")
        self.assertEqual(s.engagement.get_challenge().data["status"], "Completed")

    def test_a_skipped_challenge_stays_skipped(self):
        s = self.stack()
        s.complete_profile()
        s.engagement.get_challenge()
        s.engagement.respond_to_challenge("skip")
        s.health.save_water("", "2500")
        self.assertEqual(s.engagement.get_challenge().data["status"], "Skipped")

    def test_unknown_answers_are_refused(self):
        s = self.stack()
        self.assertFalse(s.engagement.respond_to_challenge("accept").ok)  # nothing created yet
        s.engagement.get_challenge()
        self.assertFalse(s.engagement.respond_to_challenge("maybe").ok)

    def test_up_to_three_suggestions_and_a_disclaimer(self):
        s = self.stack()
        data = s.engagement.get_challenge().data
        self.assertTrue(1 <= len(data["suggestions"]) <= 3)
        self.assertIn("not medical advice", data["guidance"])

    def test_suggestions_mention_an_active_goal(self):
        s = self.stack()
        s.complete_profile()
        s.insight.create_goal("total_steps", "50000", day(30))
        self.assertTrue(any("complete" in tip for tip in s.engagement.get_challenge().data["suggestions"]))


if __name__ == "__main__":
    unittest.main()
