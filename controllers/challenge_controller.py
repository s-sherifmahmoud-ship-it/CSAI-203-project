"""ChallengeController: the personalized daily challenge (FR-20).

On first view of each day it computes 7-day averages, finds the weakest
metric and stores one rule-based challenge for the day, plus up to three
activity suggestions. All text is general wellness guidance.
"""
from datetime import date, timedelta

from controllers.base import BaseController
from controllers.result import Result
from services.challenge import (build_challenge, seven_day_averages,
                                suggestions, weakest_metric)

SUGGESTION_DISCLAIMER = ("Suggestions are general wellness guidance, "
                         "not medical advice.")


# FR-20: Personalized Daily Challenge and Activity Suggestions
class ChallengeController(BaseController):
    """Ensure, accept, skip and evaluate the daily challenge (FR-20)."""

    def _averages(self, today):
        """7-day averages plus per-day targets ending today."""
        start = today - timedelta(days=6)
        aggregates = self.health.daily_aggregates(self.uid, start.isoformat(),
                                                  today.isoformat())
        targets = self.targets_by_day(start, today)
        return aggregates, targets, seven_day_averages(aggregates, targets, today)

    def ensure_today(self, today=None):
        """Create today's challenge on first view of the day."""
        today = today or date.today()
        row = self.repos.challenges.get_challenge(self.uid, today.isoformat())
        if row is not None:
            return row
        aggregates, targets, averages = self._averages(today)
        weakest = weakest_metric(averages)
        yesterday = aggregates.get((today - timedelta(days=1)).isoformat())
        challenge = build_challenge(weakest, averages, yesterday, targets)
        self.repos.challenges.create_challenge(
            self.uid, today.isoformat(), challenge["text"], challenge["metric"],
            challenge["target_value"])
        return self.repos.challenges.get_challenge(self.uid, today.isoformat())

    def card(self, today=None):
        """Everything the dashboard challenge card needs."""
        today = today or date.today()
        row = self.ensure_today(today)
        _aggregates, _targets, averages = self._averages(today)
        has_goal = any(g["goal_type"] == "weekly_exercise"
                       for g in self.repos.goals.list_goals(self.uid, "Active"))
        return {"challenge": row,
                "suggestions": suggestions(weakest_metric(averages), averages, has_goal),
                "disclaimer": SUGGESTION_DISCLAIMER}

    def accept(self, today=None):
        """Pending/Skipped -> Accepted."""
        return self._transition(today, ("Pending", "Skipped"), "Accepted",
                                "Challenge accepted. Good luck!")

    def skip(self, today=None):
        """Pending/Accepted -> Skipped."""
        return self._transition(today, ("Pending", "Accepted"), "Skipped",
                                "Challenge skipped for today.")

    def _transition(self, today, allowed, status, message):
        """Move today's challenge to ``status`` when it is in ``allowed``."""
        today = today or date.today()
        row = self.repos.challenges.get_challenge(self.uid, today.isoformat())
        if row is None:
            return Result(False, "There is no challenge for today yet.")
        if row["status"] not in allowed:
            return Result(False, f"This challenge is already {row['status']}.")
        self.repos.challenges.set_status(self.uid, today.isoformat(), status)
        return Result(True, message, data={"status": status})
