"""ReminderController: custom reminders (FR-17).

The Flask adaptation of the Tkinter 30-second timer: the open browser page
polls an endpoint every REMINDER_POLL_SECONDS; this controller decides which
enabled reminders are due exactly once per scheduled time, which were missed
while the app was closed, and handles Done / Snooze 10 minutes / CRUD.
"""
from datetime import datetime, timedelta

import config
from controllers import validation as v
from controllers.base import BaseController
from controllers.result import Result

TIME_FORMAT = "%H:%M"


# FR-17: Custom Reminders (24 h clock, repeats, 30 s poll)
class ReminderController(BaseController):
    """Create, edit, trigger and snooze reminders (FR-17)."""

    # validation
    def _validate(self, title, time_of_day, repeat, category, ignore_id=None):
        """Validate reminder fields; returns (title, repeat, errors)."""
        errors = {}
        title = (title or "").strip()
        if not title or len(title) > 100:
            errors["title"] = "Title is required (up to 100 characters)."
        if v.parse_time(time_of_day) is None:
            errors["time_of_day"] = "Time must be in HH:MM format (for example 08:30)."
        repeat, err = self._check_repeat(repeat)
        if err:
            errors["repeat_days"] = err
        if category not in config.REMINDER_CATEGORIES:
            errors["category"] = ("Category must be Water, Exercise, Sleep, "
                                  "Medication or Other.")
        return title, repeat, errors

    @staticmethod
    def _check_repeat(repeat):
        """'Daily' or a non-empty list of weekday abbreviations."""
        repeat = (repeat or "").strip()
        if repeat == "Daily":
            return repeat, None
        days = [d.strip() for d in repeat.split(",") if d.strip()]
        if not days or any(d not in config.WEEKDAYS for d in days):
            return repeat, ("Repeat must be Daily or at least one weekday "
                            "(Mon, Tue, Wed, Thu, Fri, Sat, Sun).")
        return ",".join(days), None

    # CRUD
    def list_reminders(self):
        """All reminders plus the ones missed while the app was closed."""
        reminders = self.repos.reminders.list_reminders(self.uid)
        now = datetime.now()
        for reminder in reminders:
            reminder["repeat_label"] = self._repeat_label(reminder["repeat_days"])
            reminder["is_due_today"] = self._matches_day(reminder, now.date())
        return {"reminders": reminders, "missed": self.missed(now)}

    def create(self, title, time_of_day, repeat, category):
        """Store one enabled reminder after validation."""
        title, repeat, errors = self._validate(title, time_of_day, repeat, category)
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)
        time_of_day = v.parse_time(time_of_day)     # validated above
        self.repos.reminders.create_reminder(self.uid, title, time_of_day,
                                             repeat, category)
        return Result(True, f"Reminder '{title}' created for {time_of_day}.")

    def edit(self, reminder_id, title, time_of_day, repeat, category):
        """Change a reminder after validation."""
        if self.repos.reminders.get_reminder(self.uid, reminder_id) is None:
            return Result(False, "That reminder does not exist.")
        title, repeat, errors = self._validate(title, time_of_day, repeat, category)
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)
        time_of_day = v.parse_time(time_of_day)     # validated above
        self.repos.reminders.update_reminder(self.uid, reminder_id, title,
                                             time_of_day, repeat, category)
        return Result(True, f"Reminder '{title}' updated.")

    def set_enabled(self, reminder_id, enabled):
        """Enable or disable one reminder."""
        if not self.repos.reminders.set_enabled(self.uid, reminder_id, enabled):
            return Result(False, "That reminder does not exist.")
        state = "enabled" if enabled else "disabled"
        return Result(True, f"Reminder {state}.")

    def delete(self, reminder_id):
        """Delete one reminder."""
        if not self.repos.reminders.delete_reminder(self.uid, reminder_id):
            return Result(False, "That reminder does not exist.")
        return Result(True, "Reminder deleted.")

    # FR-17 triggering
    @staticmethod
    def _matches_day(reminder, day):
        """True when the repeat pattern includes this weekday."""
        if reminder["repeat_days"] == "Daily":
            return True
        return config.WEEKDAYS[day.weekday()] in reminder["repeat_days"].split(",")

    def due(self, now):
        """Enabled reminders that must pop right now, once per scheduled time."""
        due = []
        for reminder in self.repos.reminders.list_reminders(self.uid):
            if not reminder["is_enabled"] or not self._matches_day(reminder, now.date()):
                continue
            snoozed = reminder["snoozed_until"]
            if snoozed and datetime.fromisoformat(str(snoozed)) <= now:
                due.append(reminder)                      # snooze elapsed
                continue
            scheduled = datetime.combine(now.date(),
                                         datetime.strptime(reminder["time_of_day"],
                                                            TIME_FORMAT).time())
            last = reminder["last_triggered"]
            last = datetime.fromisoformat(str(last)) if last else None
            if now >= scheduled and (last is None or last < scheduled):
                due.append(reminder)
        return due

    def acknowledge(self, reminder_id, when=None):
        """Record that a reminder has been shown (clears any snooze)."""
        when = when or datetime.now()
        if not self.repos.reminders.get_reminder(self.uid, reminder_id):
            return Result(False, "That reminder does not exist.")
        self.repos.reminders.mark_triggered(self.uid, reminder_id,
                                            when.isoformat(timespec="seconds"))
        return Result(True, "Reminder noted.")

    def snooze(self, reminder_id, minutes=config.REMINDER_SNOOZE_MINUTES):
        """Postpone one reminder by ``minutes`` minutes."""
        until = (datetime.now() + timedelta(minutes=minutes)).isoformat(timespec="seconds")
        if not self.repos.reminders.set_snooze(self.uid, reminder_id, until):
            return Result(False, "That reminder does not exist.")
        return Result(True, f"Snoozed for {minutes} minutes.")

    def missed(self, now):
        """Enabled reminders whose time already passed without being shown."""
        out = []
        for reminder in self.repos.reminders.list_reminders(self.uid):
            if not reminder["is_enabled"] or not self._matches_day(reminder, now.date()):
                continue
            scheduled_time = datetime.strptime(reminder["time_of_day"], TIME_FORMAT).time()
            if now.time() <= scheduled_time:
                continue
            last = reminder["last_triggered"]
            if last is None or datetime.fromisoformat(str(last)).date() < now.date():
                out.append(reminder)
        return out

    def poll(self, first_run=False):
        """JSON payload for the 30-second background check (FR-17).

        On the first poll after starting, reminders whose time passed while
        the app was closed come back as "missed" instead of popping up.
        """
        now = datetime.now()
        if first_run:
            return {"due": [], "missed": [self._public(r) for r in self.missed(now)]}
        due = self.due(now)
        for reminder in due:  # show each due reminder once per scheduled time
            self.acknowledge(reminder["reminder_id"], now)
        return {"due": [self._public(r) for r in due], "missed": []}

    @staticmethod
    def _public(reminder):
        """Fields the browser popup needs."""
        return {"id": reminder["reminder_id"], "title": reminder["title"],
                "category": reminder["category"], "time": reminder["time_of_day"]}

    @staticmethod
    def _repeat_label(repeat):
        """Human label for the repeat pattern."""
        return "Daily" if repeat == "Daily" else ", ".join(repeat.split(","))
