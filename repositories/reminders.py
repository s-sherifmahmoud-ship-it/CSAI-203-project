"""ReminderRepository: custom reminders (FR-17)."""
from repositories.base import Repository


class ReminderRepository(Repository):
    """SQL access for the reminders table (always scoped to one user)."""

    def list_reminders(self, user_id):
        """All reminders of a user, earliest time of day first."""
        return self.fetch_all(
            "SELECT * FROM reminders WHERE user_id = %s ORDER BY time_of_day, reminder_id",
            (user_id,))

    def get_reminder(self, user_id, reminder_id):
        """One reminder, or None when missing or owned by someone else."""
        return self.fetch_one(
            "SELECT * FROM reminders WHERE user_id = %s AND reminder_id = %s",
            (user_id, reminder_id))

    def create_reminder(self, user_id, title, time_of_day, repeat_days, category):
        """Insert one enabled reminder and return its id."""
        return self.insert(
            "INSERT INTO reminders (user_id, title, time_of_day, repeat_days, category, "
            "is_enabled) VALUES (%s, %s, %s, %s, %s, 1)",
            (user_id, title, time_of_day, repeat_days, category))

    def update_reminder(self, user_id, reminder_id, title, time_of_day,
                        repeat_days, category):
        """Edit a reminder. False when it belongs to another user."""
        cursor = self.execute(
            "UPDATE reminders SET title = %s, time_of_day = %s, repeat_days = %s, "
            "category = %s WHERE user_id = %s AND reminder_id = %s",
            (title, time_of_day, repeat_days, category, user_id, reminder_id))
        return cursor.rowcount == 1

    def set_enabled(self, user_id, reminder_id, enabled):
        """Enable or disable a reminder. False when not owned."""
        cursor = self.execute(
            "UPDATE reminders SET is_enabled = %s WHERE user_id = %s AND reminder_id = %s",
            (1 if enabled else 0, user_id, reminder_id))
        return cursor.rowcount == 1

    def mark_triggered(self, user_id, reminder_id, when):
        """Remember the last time this reminder popped (once per scheduled time)."""
        self.execute(
            "UPDATE reminders SET last_triggered = %s, snoozed_until = NULL "
            "WHERE user_id = %s AND reminder_id = %s",
            (when, user_id, reminder_id))

    def set_snooze(self, user_id, reminder_id, until):
        """Postpone this reminder until the given datetime. False when not owned."""
        cursor = self.execute(
            "UPDATE reminders SET snoozed_until = %s WHERE user_id = %s AND reminder_id = %s",
            (until, user_id, reminder_id))
        return cursor.rowcount == 1

    def delete_reminder(self, user_id, reminder_id):
        """Delete one reminder. False when it belongs to another user."""
        cursor = self.execute(
            "DELETE FROM reminders WHERE user_id = %s AND reminder_id = %s",
            (user_id, reminder_id))
        return cursor.rowcount == 1
