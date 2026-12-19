"""ProgressController: keeps every derived value in step with the data.

After each saved, edited or deleted record it (1) recomputes Active goals
(FR-11), (2) recalculates both streaks and announces milestones (FR-18),
(3) evaluates and awards badge rules once (FR-19), and (4) marks the daily
challenge Completed when its condition is met (FR-20). No SQL and no Flask.
"""
from datetime import date

import config
from controllers.base import BaseController
from controllers.goal_controller import GoalController
from services import badges as badge_rules
from services.challenge import challenge_met
from services.streaks import compute_streaks, next_milestone

ZERO_STREAKS = {"consistency_current": 0, "consistency_longest": 0,
                "logging_current": 0, "logging_longest": 0}


class ProgressController(BaseController):
    """Recalculates dependent values after a record changes."""

    def __init__(self, session, repos, calc, db):
        """Build the shared collaborators plus the goal recompute helper."""
        super().__init__(session, repos, calc, db)
        self.goal_controller = GoalController(session, repos, calc, db)

    # shared day context (queried once per recalculation)
    def _context(self, today):
        """Aggregates, record dates and targets from the first record to today."""
        first = self.health.first_record_date(self.uid)
        if first is None:
            return None
        first_day = date.fromisoformat(first)
        return {
            "first": first_day,
            "record_dates": self.health.record_dates(self.uid, first, today.isoformat()),
            "aggregates": self.health.daily_aggregates(self.uid, first, today.isoformat()),
            "targets": self.targets_by_day(first_day, today),
        }

    # FR-18 streaks
    # FR-18: Streak Tracking and Progress Milestones (3/7/14/30/60)
    def streak_report(self, today=None, context=None):
        """Current and longest consistency/logging streaks."""
        today = today or date.today()
        context = context if context is not None else self._context(today)
        if context is None or not context["record_dates"]:
            return dict(ZERO_STREAKS)
        day_facts = {}
        for day, values in context["aggregates"].items():
            target = context["targets"].get(day, config.DEFAULT_TARGETS)
            day_facts[day] = {"steps": values["steps"],
                              "active_minutes": values["active_minutes"],
                              "step_target": target["steps"]}
        criterion = self.users.get_profile(self.uid)["streak_criterion"] or "default"
        return compute_streaks(day_facts, context["record_dates"], today, criterion)

    def apply_streaks(self, today, context):
        """Recalculate streaks and announce a milestone once per streak run."""
        report = self.streak_report(today, context)
        current = report["consistency_current"]
        announced = self.users.get_streak_milestone(self.uid)
        messages = []
        if current == 0 and announced:
            self.users.set_streak_milestone(self.uid, 0)  # streak broke
            announced = 0
        milestone = next_milestone(current, announced)
        if milestone:
            self.users.set_streak_milestone(self.uid, milestone)
            messages.append(f"Milestone reached: {milestone} days in a row. "
                            f"Current streak: {current} days.")
        return report, messages

    # FR-19 badges
    # FR-19: Achievement Badges (7 rules, awarded once)
    def award_badges(self, today, context, streaks):
        """Award every newly satisfied badge rule exactly once."""
        if context is None:
            return []
        definitions = {d["condition_key"]: d
                       for d in self.repos.badges.list_definitions()}
        earned_ids = self.repos.badges.earned_badges(self.uid)
        earned_keys = {d["condition_key"] for key in earned_ids
                       for d in definitions.values() if d["badge_id"] == key}
        facts = self._badge_facts(context, streaks, today)
        awarded = []
        for key in badge_rules.evaluate(facts):
            if key in earned_keys or key not in definitions:
                continue
            definition = definitions[key]
            if self.repos.badges.award(self.uid, definition["badge_id"],
                                       today.isoformat()):
                awarded.append(definition)
        return awarded

    def _badge_facts(self, context, streaks, today):
        """Collect the plain facts the badge rules need."""
        aggregates, targets = context["aggregates"], context["targets"]
        completed = self.repos.goals.list_goals(self.uid, "Completed")
        return {
            "any_records": bool(context["record_dates"]),
            "goals_completed": len(completed),
            "consistency_streak": max(streaks["consistency_current"],
                                      streaks["consistency_longest"]),
            "water_run": badge_rules.longest_run(badge_rules.met_target_dates(
                aggregates, targets, "water_ml", "water_ml")),
            "sleep_run": badge_rules.longest_run(badge_rules.met_target_dates(
                aggregates, targets, "sleep_hours", "sleep_hours")),
            "total_steps": self.health.total_steps(self.uid),
            "weight_goal_completed": any(g["goal_type"] == "weight" for g in completed),
        }

    # FR-20 challenge completion
    def check_challenge(self, today, context):
        """Mark today's challenge Completed when its data condition holds."""
        row = self.repos.challenges.get_challenge(self.uid, today.isoformat())
        if row is None or row["status"] not in ("Pending", "Accepted") or context is None:
            return False
        values = context["aggregates"].get(today.isoformat(), {})
        if challenge_met(row["metric"], row["target_value"], values):
            self.repos.challenges.set_status(self.uid, today.isoformat(), "Completed")
            return True
        return False

    # the entry point every save/edit/delete route calls (FR-11, 16, 18, 19, 20)
    def after_record_change(self, today=None):
        """Recompute goals, streaks, badges and the challenge; return notices."""
        today = today or date.today()
        context = self._context(today)
        messages, data = [], {}
        completed_goals = self.goal_controller.recompute_all()
        for goal in completed_goals:
            messages.append(f"Goal completed: {goal['type_label']}!")
        streaks, milestone_messages = self.apply_streaks(today, context)
        messages.extend(milestone_messages)
        new_badges = self.award_badges(today, context, streaks)
        for badge in new_badges:
            messages.append(f"Achievement Unlocked: {badge['name']}!")
        challenge_done = self.check_challenge(today, context)
        if challenge_done:
            messages.append("Daily challenge completed. Great work!")
        data.update({"messages": messages, "streaks": streaks,
                     "completed_goals": completed_goals, "new_badges": new_badges,
                     "milestone": milestone_messages, "challenge_completed": challenge_done})
        return data
