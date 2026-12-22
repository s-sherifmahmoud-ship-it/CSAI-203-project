"""EngagementModel: goals, reminders, badges and daily challenges (SQL only).

Model layer: no Flask import. Every query filters by user_id (NFR-02).
Covers the data access for FR-11, FR-17, FR-19 and FR-20.
"""


class EngagementModel:
    """SQL access for the goals, reminders, badges, user_badges and challenges tables."""

    def __init__(self, db):
        self.db = db

    # FR-11 goals
    def create_goal(self, user_id, goal_type, target, start_value, deadline, percent, status):
        """Insert a goal and return its id."""
        return self.db.insert(
            "INSERT INTO goals (user_id, goal_type, target_value, start_value, deadline, "
            "completion_percentage, status) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (user_id, goal_type, target, start_value, deadline, percent, status))

    def list_goals(self, user_id):
        """All goals of the user, newest first."""
        return self.db.fetch_all(
            "SELECT goal_id, goal_type, target_value, start_value, deadline, completion_percentage, "
            "status FROM goals WHERE user_id = %s ORDER BY goal_id DESC", (user_id,))

    def get_goal(self, user_id, goal_id):
        """One goal of this user, or None."""
        return self.db.fetch_one(
            "SELECT goal_id, goal_type, target_value, start_value, deadline, completion_percentage, "
            "status FROM goals WHERE goal_id = %s AND user_id = %s", (goal_id, user_id))

    def update_goal(self, user_id, goal_id, target, deadline, percent, status):
        """Change the target and deadline of a goal."""
        self.db.execute(
            "UPDATE goals SET target_value = %s, deadline = %s, completion_percentage = %s, status = %s "
            "WHERE goal_id = %s AND user_id = %s", (target, deadline, percent, status, goal_id, user_id))

    def set_goal_progress(self, user_id, goal_id, percent, status):
        """Store a recalculated percentage and status."""
        self.db.execute(
            "UPDATE goals SET completion_percentage = %s, status = %s WHERE goal_id = %s AND user_id = %s",
            (percent, status, goal_id, user_id))

    def delete_goal(self, user_id, goal_id):
        """Delete a goal of this user."""
        self.db.execute("DELETE FROM goals WHERE goal_id = %s AND user_id = %s", (goal_id, user_id))

    def count_completed_goals(self, user_id, goal_type=None):
        """Completed goals (optionally only one type)."""
        sql = "SELECT COUNT(*) AS n FROM goals WHERE user_id = %s AND status = 'Completed'"
        params = (user_id,)
        if goal_type:
            sql += " AND goal_type = %s"
            params += (goal_type,)
        return int(self.db.fetch_one(sql, params)["n"])

    # FR-17 reminders
    def create_reminder(self, user_id, title, time_of_day, repeat_days, category, created_at):
        """Insert a reminder (last_triggered starts at the creation time, so earlier slots are not 'missed')."""
        return self.db.insert(
            "INSERT INTO reminders (user_id, title, time_of_day, repeat_days, category, is_enabled, "
            "last_triggered) VALUES (%s, %s, %s, %s, %s, 1, %s)",
            (user_id, title, time_of_day, repeat_days, category, created_at))

    def list_reminders(self, user_id):
        """All reminders of the user ordered by time of day."""
        return self.db.fetch_all(
            "SELECT reminder_id, title, time_of_day, repeat_days, category, is_enabled, last_triggered, "
            "snoozed_until FROM reminders WHERE user_id = %s ORDER BY time_of_day, reminder_id", (user_id,))

    def get_reminder(self, user_id, reminder_id):
        """One reminder of this user, or None."""
        return self.db.fetch_one(
            "SELECT reminder_id, title, time_of_day, repeat_days, category, is_enabled, last_triggered, "
            "snoozed_until FROM reminders WHERE reminder_id = %s AND user_id = %s", (reminder_id, user_id))

    def update_reminder(self, user_id, reminder_id, title, time_of_day, repeat_days, category):
        """Change a reminder."""
        self.db.execute(
            "UPDATE reminders SET title = %s, time_of_day = %s, repeat_days = %s, category = %s "
            "WHERE reminder_id = %s AND user_id = %s",
            (title, time_of_day, repeat_days, category, reminder_id, user_id))

    def set_reminder_enabled(self, user_id, reminder_id, enabled, now):
        """Enable or disable a reminder (enabling starts fresh, so old slots are not 'missed')."""
        self.db.execute(
            "UPDATE reminders SET is_enabled = %s, snoozed_until = NULL, "
            "last_triggered = CASE WHEN %s = 1 THEN %s ELSE last_triggered END "
            "WHERE reminder_id = %s AND user_id = %s",
            (1 if enabled else 0, 1 if enabled else 0, now, reminder_id, user_id))

    def delete_reminder(self, user_id, reminder_id):
        """Delete a reminder of this user."""
        self.db.execute("DELETE FROM reminders WHERE reminder_id = %s AND user_id = %s",
                        (reminder_id, user_id))

    def mark_reminder_shown(self, user_id, reminder_id, now):
        """Record that the popup was shown (once per scheduled time) and clear any snooze."""
        self.db.execute(
            "UPDATE reminders SET last_triggered = %s, snoozed_until = NULL "
            "WHERE reminder_id = %s AND user_id = %s", (now, reminder_id, user_id))

    def snooze_reminder(self, user_id, reminder_id, until):
        """Show the reminder again at a later time."""
        self.db.execute("UPDATE reminders SET snoozed_until = %s WHERE reminder_id = %s AND user_id = %s",
                        (until, reminder_id, user_id))

    # FR-19 badges
    def list_badges(self, user_id):
        """Every badge with the date this user earned it (None while locked)."""
        return self.db.fetch_all(
            "SELECT b.badge_id, b.name, b.description, b.condition_key, ub.date_earned "
            "FROM badges b LEFT JOIN user_badges ub ON ub.badge_id = b.badge_id AND ub.user_id = %s "
            "ORDER BY b.badge_id", (user_id,))

    def award_badge(self, user_id, condition_key, date_earned):
        """Give a badge once. Returns the badge row if it is new, None if already earned."""
        badge = self.db.fetch_one("SELECT badge_id, name, description FROM badges WHERE condition_key = %s",
                                  (condition_key,))
        if badge is None:
            return None
        cursor = self.db.execute(
            "INSERT IGNORE INTO user_badges (user_id, badge_id, date_earned) VALUES (%s, %s, %s)",
            (user_id, badge["badge_id"], date_earned))
        return badge if cursor.rowcount == 1 else None

    # FR-20 challenges
    def get_challenge(self, user_id, date):
        """The challenge of one day, or None."""
        return self.db.fetch_one(
            "SELECT challenge_id, date, text, metric, target_value, status FROM challenges "
            "WHERE user_id = %s AND date = %s", (user_id, date))

    def create_challenge(self, user_id, date, text, metric, target_value):
        """Store the day's challenge (one per user and date)."""
        self.db.execute(
            "INSERT IGNORE INTO challenges (user_id, date, text, metric, target_value, status) "
            "VALUES (%s, %s, %s, %s, %s, 'Pending')", (user_id, date, text, metric, target_value))

    def set_challenge_status(self, user_id, challenge_id, status):
        """Pending, Accepted, Completed or Skipped."""
        self.db.execute("UPDATE challenges SET status = %s WHERE challenge_id = %s AND user_id = %s",
                        (status, challenge_id, user_id))
