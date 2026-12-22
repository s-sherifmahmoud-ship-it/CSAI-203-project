"""EngagementController: goal refresh, streaks, badges, challenge and reminders.

Covers FR-17 (reminders), FR-18 (streaks), FR-19 (badges), FR-20 (daily
challenge) and the 'refresh everything after a record changes' step that
FR-11 and FR-16 need. No SQL and no Flask here (MVC boundary rules).
"""
from datetime import datetime, timedelta

import config
from controllers import validation as v
from controllers.result import Result
from services import guidance


class EngagementController:
    """Keeps goals, streaks, badges and the daily challenge up to date."""

    def __init__(self, session, user_model, health_model, engagement_model, calc_service, db):
        self.session = session
        self.users = user_model
        self.health = health_model
        self.engagement = engagement_model
        self.calc = calc_service
        self.db = db

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    # shared data
    def _day_rows(self, start, end):
        series = self.health.get_daily_series(self.uid, start, end)
        return self.calc.day_rows(start, end, series, self.users.list_targets(self.uid))

    def _history_rows(self, today):
        """One row per day from the first record up to today (empty if nothing is logged)."""
        first = self.health.get_first_record_date(self.uid)
        return self._day_rows(first, today) if first else []

    # after every save, edit or delete
    def after_record_change(self, date_text=None):
        """Refresh goals, streaks, badges and the challenge. Returns notices to show."""
        today = v.today_str()
        notices = self.refresh_goals(today)
        rows = self._history_rows(today)
        notices += self._update_milestone(rows, today)
        notices += self._award_badges(rows, today)
        self._complete_challenge(today, rows[-1] if rows else None)
        return notices

    # FR-11 goal progress
    def goal_progress_value(self, goal, today):
        """Current value of a goal: what the progress is measured against."""
        kind = goal["goal_type"]
        if kind == "weight":
            weight = self.health.get_latest_weight(self.uid)
            return weight if weight else goal["start_value"]
        if kind == "total_steps":
            return max(self.health.get_total_steps(self.uid) - goal["start_value"], 0)
        week_start = (self.calc.to_date(today) - timedelta(days=6)).isoformat()
        series = self.health.get_daily_series(self.uid, week_start, today)
        if kind == "weekly_exercise":
            return sum(day["active_minutes"] for day in series.values())
        nights = [day["sleep"] for day in series.values() if day["sleep"] is not None]
        return sum(nights) / len(nights) if nights else 0

    def refresh_goals(self, today=None):
        """Recompute every goal's percentage and status. Returns 'goal completed' notices."""
        today = today or v.today_str()
        notices = []
        for goal in self.engagement.list_goals(self.uid):
            if goal["status"] == "Completed":
                continue
            current = self.goal_progress_value(goal, today)
            percent = self.calc.goal_percent(goal["goal_type"], current, goal["target_value"],
                                             goal["start_value"])
            status = self.calc.goal_status(goal["status"], percent, goal["deadline"], today)
            if (percent, status) != (goal["completion_percentage"], goal["status"]):
                self.engagement.set_goal_progress(self.uid, goal["goal_id"], percent, status)
            if status == "Completed":
                label = config.GOAL_TYPES[goal["goal_type"]][0]
                notices.append(f"Goal completed: {label}. Well done!")
        return notices

    # FR-18 streaks
    def _streak_data(self, rows, today):
        profile = self.users.get_profile(self.uid)
        criterion = profile["streak_criterion"]
        consistency = [r["date"] for r in rows if self.calc.day_qualifies(criterion, r)]
        logging = [r["date"] for r in rows if r["has_data"]]
        current, longest = self.calc.streak_lengths(consistency, today)
        log_current, log_longest = self.calc.streak_lengths(logging, today)
        return {"criterion": criterion, "criterion_label": config.STREAK_CRITERIA[criterion],
                "consistency": {"current": current, "longest": longest},
                "logging": {"current": log_current, "longest": log_longest},
                "last_milestone": profile["last_milestone"]}

    def get_streaks(self):
        """Current and longest consistency and logging streaks."""
        today = v.today_str()
        data = self._streak_data(self._history_rows(today), today)
        current = data["consistency"]["current"]
        upcoming = [m for m in config.STREAK_MILESTONES if m > current]
        data["next_milestone"] = upcoming[0] if upcoming else None
        data["options"] = config.STREAK_CRITERIA
        data["milestones"] = config.STREAK_MILESTONES
        return Result(True, data=data)

    def _update_milestone(self, rows, today):
        """Announce a new milestone once; forget it again if the streak breaks."""
        data = self._streak_data(rows, today)
        reached = self.calc.milestone_reached(data["consistency"]["current"])
        if reached > data["last_milestone"]:
            self.users.set_last_milestone(self.uid, reached)
            return [f"Milestone reached: a {reached}-day streak! Current streak: "
                    f"{data['consistency']['current']} days."]
        if reached < data["last_milestone"]:
            self.users.set_last_milestone(self.uid, reached)
        return []

    def set_streak_criterion(self, criterion):
        """Choose which rule counts for the consistency streak."""
        if criterion not in config.STREAK_CRITERIA:
            return Result(False, "Please choose one of the listed streak rules.")
        self.users.set_streak_criterion(self.uid, criterion)
        notices = self.after_record_change()
        return Result(True, "Streak rule saved.", data={"notices": notices})

    # FR-19 badges
    def _badge_checks(self, rows, today):
        data = self._streak_data(rows, today)
        days = config.BADGE_STREAK_DAYS
        water_met = [r["percents"]["water"] >= 100 for r in rows]
        sleep_met = [r["sleep"] is not None and r["sleep_status"] != "Below target" for r in rows]
        return {"first_log": any(r["has_data"] for r in rows),
                "first_goal_completed": self.engagement.count_completed_goals(self.uid) > 0,
                "streak_7": data["consistency"]["longest"] >= config.BADGE_WEEK_STREAK,
                "hydration_hero": self.calc.longest_run(water_met) >= days,
                "sleep_champion": self.calc.longest_run(sleep_met) >= days,
                "steps_100k": sum(r["steps"] for r in rows) >= config.BADGE_TOTAL_STEPS,
                "weight_goal_reached": self.engagement.count_completed_goals(self.uid, "weight") > 0}

    def _award_badges(self, rows, today):
        """Insert badges whose rules are met. Earned badges are never taken back."""
        notices = []
        for key, met in self._badge_checks(rows, today).items():
            if met:
                badge = self.engagement.award_badge(self.uid, key, today)
                if badge:
                    notices.append(f"Achievement unlocked: {badge['name']}. {badge['description']}")
        return notices

    def get_badges(self):
        """All badges: earned ones with a date, locked ones with their unlock condition."""
        badges = self.engagement.list_badges(self.uid)
        return Result(True, data={"earned": [b for b in badges if b["date_earned"]],
                                  "locked": [b for b in badges if not b["date_earned"]]})

    # FR-20 daily challenge
    def _recent_averages(self, today):
        end = (self.calc.to_date(today) - timedelta(days=1)).isoformat()
        start = (self.calc.to_date(today) - timedelta(days=config.CHALLENGE_HISTORY_DAYS)).isoformat()
        rows = self._day_rows(start, end)
        if not any(r["has_data"] for r in rows):
            return None
        nights = [r["sleep"] for r in rows if r["sleep"] is not None]
        count = len(rows)
        return {"steps": sum(r["steps"] for r in rows) / count,
                "active_minutes": sum(r["active_minutes"] for r in rows) / count,
                "water": sum(r["water"] for r in rows) / count,
                "sleep": sum(nights) / len(nights) if nights else 0}

    def _new_challenge(self, today):
        """(text, metric, target) chosen from the 7-day averages."""
        targets = self.users.get_targets(self.uid, today)
        goals = {"steps": targets["steps"], "active_minutes": targets["active_minutes"],
                 "water": targets["water_ml"], "sleep": targets["sleep_hours"]}
        averages = self._recent_averages(today)
        if averages is None:
            return guidance.starter_text(targets["water_ml"]), "water", targets["water_ml"]
        percents = {k: self.calc.progress_percent(averages[k], goals[k]) for k in goals}
        metric = self.calc.weakest_metric(percents)
        target = self.calc.challenge_target(metric, averages[metric], goals[metric])
        return guidance.challenge_text(metric, target, averages[metric]), metric, target

    def get_challenge(self, today=None):
        """Today's challenge, created on the first visit of the day. Returns a Result with suggestions."""
        today = today or v.today_str()
        if self.engagement.get_challenge(self.uid, today) is None:
            text, metric, target = self._new_challenge(today)
            self.engagement.create_challenge(self.uid, today, text, metric, target)
        rows = self._day_rows(today, today)
        self._complete_challenge(today, rows[0])
        challenge = self.engagement.get_challenge(self.uid, today)
        goals = self.engagement.list_goals(self.uid)
        return Result(True, data={**challenge,
                                  "suggestions": guidance.suggestions_for(challenge["metric"], goals),
                                  "guidance": config.WELLNESS_GUIDANCE})

    def _complete_challenge(self, today, row):
        """Mark the challenge Completed once the day's value reaches its target."""
        challenge = self.engagement.get_challenge(self.uid, today)
        if row is None or challenge is None or challenge["status"] not in ("Pending", "Accepted"):
            return
        value = {"steps": row["steps"], "active_minutes": row["active_minutes"],
                 "water": row["water"], "sleep": row["sleep"] or 0}[challenge["metric"]]
        if value >= challenge["target_value"]:
            self.engagement.set_challenge_status(self.uid, challenge["challenge_id"], "Completed")

    def respond_to_challenge(self, action):
        """Accept or skip today's challenge."""
        today = v.today_str()
        challenge = self.engagement.get_challenge(self.uid, today)
        if challenge is None or action not in ("accept", "skip"):
            return Result(False, "There is no challenge to answer.")
        if challenge["status"] in ("Completed", "Skipped"):
            return Result(False, f"This challenge is already {challenge['status'].lower()}.")
        status = "Accepted" if action == "accept" else "Skipped"
        self.engagement.set_challenge_status(self.uid, challenge["challenge_id"], status)
        return Result(True, "Challenge accepted. Good luck!" if action == "accept"
                      else "Challenge skipped. A new one arrives tomorrow.")

    # FR-17 reminders
    def list_reminders(self):
        """All reminders of the user."""
        return self.engagement.list_reminders(self.uid)

    def get_reminder(self, reminder_id):
        """One reminder, or None."""
        return self.engagement.get_reminder(self.uid, reminder_id)

    def _check_reminder(self, title, time_text, repeat, days, category):
        errors = {}
        title = (title or "").strip()
        if not title or len(title) > config.REMINDER_TITLE_MAX:
            errors["title"] = f"Title is required (up to {config.REMINDER_TITLE_MAX} characters)."
        if self.calc.parse_time(time_text) is None:
            errors["time"] = "Time must be in HH:MM format (for example 07:30)."
        chosen = [d for d in config.WEEKDAYS if d in (days or [])]
        if repeat not in ("daily", "days"):
            errors["repeat"] = "Choose Daily or selected weekdays."
        elif repeat == "days" and not chosen:
            errors["days"] = "Choose at least one weekday."
        if category not in config.REMINDER_CATEGORIES:
            errors["category"] = "Please choose a category from the list."
        stored = "Daily" if repeat == "daily" else ",".join(chosen)
        return title, stored, errors

    def save_reminder(self, title, time_text, repeat, days, category, reminder_id=None, now=None):
        """Create a reminder, or change one when reminder_id is given."""
        title, stored, errors = self._check_reminder(title, time_text, repeat, days, category)
        if errors:
            return Result(False, "Please correct the highlighted fields.", field_errors=errors)
        if reminder_id is None:
            self.engagement.create_reminder(self.uid, title, time_text, stored, category,
                                            now or datetime.now())
            return Result(True, "Reminder created.")
        if self.engagement.get_reminder(self.uid, reminder_id) is None:
            return Result(False, "That reminder was not found.")
        self.engagement.update_reminder(self.uid, reminder_id, title, time_text, stored, category)
        return Result(True, "Reminder saved.")

    def delete_reminder(self, reminder_id):
        """Delete a reminder."""
        if self.engagement.get_reminder(self.uid, reminder_id) is None:
            return Result(False, "That reminder was not found.")
        self.engagement.delete_reminder(self.uid, reminder_id)
        return Result(True, "Reminder deleted.")

    def set_reminder_enabled(self, reminder_id, enabled, now=None):
        """Turn a reminder on or off."""
        if self.engagement.get_reminder(self.uid, reminder_id) is None:
            return Result(False, "That reminder was not found.")
        self.engagement.set_reminder_enabled(self.uid, reminder_id, enabled, now or datetime.now())
        return Result(True, "Reminder turned on." if enabled else "Reminder turned off.")

    def _latest_slot(self, reminder, now):
        """Most recent scheduled time (today or yesterday) that is not after 'now'."""
        hours, minutes = divmod(self.calc.parse_time(reminder["time_of_day"]), 60)
        days = reminder["repeat_days"]
        for back in (0, 1):
            day = now.date() - timedelta(days=back)
            if days != "Daily" and config.WEEKDAYS[day.weekday()] not in days.split(","):
                continue
            slot = datetime(day.year, day.month, day.day, hours, minutes)
            if slot <= now:
                return slot
        return None

    @staticmethod
    def _as_datetime(value):
        return datetime.fromisoformat(value) if isinstance(value, str) else value

    def _is_due(self, reminder, now, since):
        """Due now: a snooze ended, or today's slot passed while the user was logged in."""
        if reminder["snoozed_until"]:
            return now >= self._as_datetime(reminder["snoozed_until"])
        slot = self._latest_slot(reminder, now)
        if slot is None or slot.date() != now.date() or slot < since:
            return False
        shown = reminder["last_triggered"]
        return shown is None or self._as_datetime(shown) < slot

    def due_reminders(self, now=None, since=None):
        """Reminders whose popup should be shown now (each slot is shown once)."""
        now = now or datetime.now()
        since = since or now - timedelta(seconds=config.REMINDER_POLL_SECONDS * 2)
        due = []
        for reminder in self.engagement.list_reminders(self.uid):
            if reminder["is_enabled"] and self._is_due(reminder, now, since):
                self.engagement.mark_reminder_shown(self.uid, reminder["reminder_id"], now)
                due.append(reminder)
        return due

    def missed_reminders(self, since, now=None):
        """Reminders that came due before 'since' (login) while the user was away."""
        now = now or datetime.now()
        missed = []
        for reminder in self.engagement.list_reminders(self.uid):
            slot = self._latest_slot(reminder, now)
            if not reminder["is_enabled"] or slot is None or slot >= since or reminder["snoozed_until"]:
                continue
            shown = reminder["last_triggered"]
            if shown is None or self._as_datetime(shown) < slot:
                missed.append({**reminder, "missed_at": slot.strftime("%Y-%m-%d %H:%M")})
        return missed

    def respond_to_reminder(self, reminder_id, action, now=None):
        """'done' closes the reminder (also a missed one); 'snooze' repeats it later."""
        now = now or datetime.now()
        if self.engagement.get_reminder(self.uid, reminder_id) is None:
            return Result(False, "That reminder was not found.")
        if action == "snooze":
            until = now + timedelta(minutes=config.SNOOZE_MINUTES)
            self.engagement.snooze_reminder(self.uid, reminder_id, until)
            return Result(True, f"Snoozed for {config.SNOOZE_MINUTES} minutes.")
        if action == "done":
            self.engagement.mark_reminder_shown(self.uid, reminder_id, now)
            return Result(True, "Reminder done.")
        return Result(False, "Unknown action.")
