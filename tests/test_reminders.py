"""Reminder tests (FR-17): validation, CRUD, polling and missed handling.

Covers the SRS procedure: times on a 24-hour clock (25:99 rejected), repeat
patterns with their weekdays, the 30-second polling contract (first poll of
a session reports missed reminders instead of popping them up) and snooze.
"""
import unittest
from datetime import date, datetime, timedelta

from tests.fixtures import BaseDbTest


class ReminderValidationTests(BaseDbTest):
    """Input validation at creation and on edit."""

    def _create(self, **overrides):
        data = {"title": "Drink water", "time_of_day": "08:00",
                "repeat_choice": "Daily", "category": "Water"}
        data.update(overrides)
        return self.post("/reminders", data)

    def test_valid_time_and_note_accepted(self):
        self.signup_and_login("alice")
        result = self._create()
        self.assertIn(b"created for", result.data)
        page = self.get("/reminders")
        self.assertIn(b"Drink water", page.data)
        self.assertIn(b"08:00", page.data)

    def test_invalid_times_rejected(self):
        self.signup_and_login("alice")
        for bad_time in ("25:99", "13:99", "9:5", "abc", ""):
            result = self._create(time_of_day=bad_time, title=f"Bad {bad_time}")
            self.assertIn(b"HH:MM format", result.data, bad_time)
        page = self.get("/reminders")
        self.assertNotIn(b"Bad 25:99", page.data)

    def test_weekdays_choice_requires_its_weekdays(self):
        self.signup_and_login("alice")
        no_days = self._create(title="WD", repeat_choice="weekdays")
        self.assertIn(b"at least one weekday", no_days.data)
        ok = self._create(title="WD ok", repeat_choice="weekdays",
                          **{"weekday": ["Mon", "Wed"]})
        self.assertIn(b"created for", ok.data)
        db, repos = self.open_repos()
        try:
            rows = repos.reminders.list_reminders(self.user_id_of("alice"))
            stored = next(r for r in rows if r["title"] == "WD ok")
            self.assertEqual(stored["repeat_days"], "Mon,Wed")
        finally:
            db.close()

    def test_bad_category_and_edit_validation(self):
        self.signup_and_login("alice")
        result = self._create(title="Weird", category="Chaos")
        self.assertIn(b"Category must be", result.data)
        self._create(title="Editable", time_of_day="07:30")
        db, repos = self.open_repos()
        try:
            reminder_id = repos.reminders.list_reminders(
                self.user_id_of("alice"))[0]["reminder_id"]
        finally:
            db.close()
        bad = self.post(f"/reminders/{reminder_id}/edit",
                        {"title": "Edited", "time_of_day": "26:00",
                         "repeat_choice": "Daily", "category": "Water"})
        self.assertIn(b"HH:MM format", bad.data)


class ReminderFlowTests(BaseDbTest):
    """Create, list, toggle, edit (with prefill), delete."""

    def _find(self, uid, title):
        db, repos = self.open_repos()
        try:
            rows = repos.reminders.list_reminders(uid)
            return next(r for r in rows if r["title"] == title)
        finally:
            db.close()

    def test_full_crud_cycle(self):
        self.signup_and_login("alice")
        self.post("/reminders", {"title": "First", "time_of_day": "07:00",
                                 "repeat_choice": "Daily", "category": "Exercise"})
        self.post("/reminders", {"title": "Second", "time_of_day": "19:00",
                                 "repeat_choice": "weekdays",
                                 "weekday": ["Sat", "Sun"], "category": "Sleep"})
        uid = self.user_id_of("alice")
        first = self._find(uid, "First")
        second = self._find(uid, "Second")
        self.assertEqual(second["repeat_days"], "Sat,Sun")

        toggled = self.post(f"/reminders/{first['reminder_id']}/toggle",
                            {"enabled": "0"})
        self.assertIn(b"Reminder disabled", toggled.data)
        db, repos = self.open_repos()
        try:
            after = repos.reminders.get_reminder(uid, first["reminder_id"])
            self.assertEqual(after["is_enabled"], 0)
        finally:
            db.close()

        edited = self.post(f"/reminders/{first['reminder_id']}/edit",
                           {"title": "First edited", "time_of_day": "06:45",
                            "repeat_choice": "weekdays",
                            "weekday": ["Mon", "Tue", "Wed", "Thu", "Fri"],
                            "category": "Exercise"})
        self.assertIn(b"updated", edited.data)
        db, repos = self.open_repos()
        try:
            after = repos.reminders.get_reminder(uid, first["reminder_id"])
            self.assertEqual(after["title"], "First edited")
            self.assertEqual(after["time_of_day"], "06:45")
            self.assertEqual(after["is_enabled"], 0)   # edit keeps state, no re-enable
            self.assertEqual(after["repeat_days"], "Mon,Tue,Wed,Thu,Fri")
        finally:
            db.close()

        deleted = self.post(f"/reminders/{first['reminder_id']}/delete")
        self.assertIn(b"Reminder deleted", deleted.data)
        db, repos = self.open_repos()
        try:
            self.assertEqual(len(repos.reminders.list_reminders(uid)), 1)
        finally:
            db.close()

    def test_edit_form_is_prefilled(self):
        self.signup_and_login("alice")
        self.post("/reminders", {"title": "Prefill me", "time_of_day": "05:30",
                                 "repeat_choice": "weekdays",
                                 "weekday": ["Mon", "Fri"], "category": "Medication"})
        reminder_id = self._find(self.user_id_of("alice"), "Prefill me")["reminder_id"]
        form = self.get("/reminders", edit=reminder_id)
        self.assertIn(b'value="Prefill me"', form.data)
        self.assertIn(b'value="05:30"', form.data)
        self.assertIn(b'value="Medication" selected', form.data)
        self.assertGreaterEqual(form.data.count(b"checked"), 3)  # radio + Mon + Fri


class ReminderPollTests(BaseDbTest):
    """FR-17 polling contract: first poll = missed only, then due + snooze."""

    def test_first_session_poll_reports_missed_without_firing(self):
        self.signup_and_login("alice")
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.post("/reminders", {"title": "Overdue", "time_of_day": "00:00",
                                 "repeat_choice": "Daily", "category": "Water",
                                 "reminder_date": yesterday})
        first = self.get("/reminders/poll").get_json()
        self.assertEqual(first["due"], [])          # no popup on app start
        self.assertEqual(len(first["missed"]), 1)
        with self.client.session_transaction() as session:
            self.assertTrue(session.get("reminders_polled"))
        second = self.get("/reminders/poll").get_json()
        self.assertEqual(len(second["due"]), 1)     # fires from now on
        self.assertEqual(second["missed"], [])
        third = self.get("/reminders/poll").get_json()
        self.assertEqual(third["due"], [])          # acknowledged after firing

    def test_due_reminder_fires_once_and_snooze_is_stored(self):
        self.signup_and_login("alice")
        self.post("/reminders", {"title": "Due now", "time_of_day": "00:00",
                                 "repeat_choice": "Daily", "category": "Exercise"})
        uid = self.user_id_of("alice")
        reminder_id = self._find_id(uid)
        self.get("/reminders/poll")                 # first poll: missed only
        second = self.get("/reminders/poll").get_json()
        self.assertEqual(len(second["due"]), 1)     # scheduled time has passed
        self.assertEqual(second["due"][0]["title"], "Due now")
        third = self.get("/reminders/poll").get_json()
        self.assertEqual(third["due"], [])          # shown once per schedule
        snoozed = self.post(f"/reminders/{reminder_id}/snooze")
        self.assertEqual(snoozed.status_code, 204)  # popup action, no body
        db, repos = self.open_repos()
        try:
            row = repos.reminders.get_reminder(uid, reminder_id)
            self.assertIsNotNone(row["snoozed_until"])
        finally:
            db.close()

    def _find_id(self, uid):
        db, repos = self.open_repos()
        try:
            return repos.reminders.list_reminders(uid)[0]["reminder_id"]
        finally:
            db.close()

    def test_no_reminders_returns_empty_payload(self):
        self.signup_and_login("alice")
        payload = self.get("/reminders/poll").get_json()
        self.assertEqual(payload, {"due": [], "missed": []})

    def test_done_acknowledges_silently(self):
        self.signup_and_login("alice")
        self.post("/reminders", {"title": "Ack", "time_of_day": "00:00",
                                 "repeat_choice": "Daily", "category": "Other"})
        reminder_id = self._find_id(self.user_id_of("alice"))
        done = self.post(f"/reminders/{reminder_id}/done")
        self.assertEqual(done.status_code, 204)
        db, repos = self.open_repos()
        try:
            row = repos.reminders.get_reminder(self.user_id_of("alice"),
                                               reminder_id)
            self.assertIsNotNone(row["last_triggered"])
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
