"""GoalController: fitness goals with completion percentage (FR-11).

Validates goal input, stores goals and recomputes their progress whenever a
related record changes. No SQL and no Flask here (MVC boundary rules).
"""
from datetime import date, timedelta

import config
from controllers import validation as v
from controllers.base import BaseController
from controllers.result import Result
from services.goals import goal_percent, goal_status


# FR-11: Fitness Goal Management and Completion Percentage
class GoalController(BaseController):
    """Create, edit, delete and recompute longer-term goals (FR-11)."""

    # reading
    def list_goals(self, status=None):
        """Goals of the logged-in user with labels and remaining days."""
        goals = self.repos.goals.list_goals(self.uid, status)
        today = date.today()
        for goal in goals:
            deadline = date.fromisoformat(str(goal["deadline"]))
            goal["days_left"] = (deadline - today).days
            goal["type_label"] = config.GOAL_TYPE_LABELS.get(goal["goal_type"],
                                                             goal["goal_type"])
            goal["unit"] = config.GOAL_TARGET_UNITS.get(goal["goal_type"], "")
        return goals

    def active_goals(self):
        """Only the goals still in progress, soonest deadline first."""
        return [g for g in self.list_goals("Active")]

    # validation shared by create and edit
    def _validate(self, goal_type, target_text, deadline_text, start_weight=None):
        """Validate goal form fields; returns (target, deadline, errors)."""
        errors = {}
        if goal_type not in config.GOAL_TYPES:
            errors["goal_type"] = "Please choose a goal type from the list."
            return None, None, errors
        low, high = config.GOAL_TARGET_LIMITS[goal_type]
        label = f"Target ({config.GOAL_TARGET_UNITS[goal_type]})"
        target, err = v.parse_float(target_text, label, low, high)
        if err:
            errors["target"] = err
        deadline, err = v.parse_date(deadline_text, allow_future=True)
        if err:
            errors["deadline"] = err
        elif deadline <= v.today_str():
            errors["deadline"] = "Deadline must be a date in the future."
        if goal_type == "weight" and not errors.get("target"):
            if start_weight is None:
                errors["target"] = ("Log your weight first so the goal can start "
                                    "from it.")
            elif abs(target - start_weight) < 0.05:
                errors["target"] = (f"Target weight must differ from your current "
                                    f"weight ({start_weight:g} kg).")
        return target, deadline, errors

    # FR-11 create / edit / delete
    def create(self, goal_type, target_text, deadline_text):
        """Store a new Active goal and compute its initial percentage."""
        weight = self.health.get_latest_weight(self.uid) if goal_type == "weight" else 0
        target, deadline, errors = self._validate(goal_type, target_text,
                                                  deadline_text, weight)
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)
        start = weight if goal_type == "weight" else 0
        with self.db.transaction():
            goal_id = self.repos.goals.create_goal(self.uid, goal_type, target,
                                                   start, deadline)
        goal = self.recompute(self.repos.goals.get_goal(self.uid, goal_id))
        return Result(True, f"Goal created: {goal['type_label']} - "
                      f"{goal['completion_percentage']:g}% complete.",
                      data={"goal": goal})

    def edit(self, goal_id, goal_type, target_text, deadline_text):
        """Change a goal's type, target and deadline, then recompute it."""
        goal = self.repos.goals.get_goal(self.uid, goal_id)
        if goal is None:
            return Result(False, "That goal does not exist.",
                          field_errors={"goal_type": "That goal does not exist."})
        weight = (self.health.get_latest_weight(self.uid)
                  if goal_type == "weight" else goal["start_value"])
        target, deadline, errors = self._validate(goal_type, target_text,
                                                  deadline_text, weight)
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)
        if not self.repos.goals.update_goal(self.uid, goal_id, goal_type,
                                            target, deadline):
            return Result(False, "That goal does not exist.")
        goal = self.recompute(self.repos.goals.get_goal(self.uid, goal_id))
        return Result(True, f"Goal updated: {goal['type_label']} - "
                      f"{goal['completion_percentage']:g}% complete.",
                      data={"goal": goal})

    def delete(self, goal_id):
        """Remove one goal (confirmation happens in the view)."""
        if not self.repos.goals.delete_goal(self.uid, goal_id):
            return Result(False, "That goal does not exist.")
        return Result(True, "Goal deleted.")

    # progress recomputation
    def _facts(self, goal):
        """Current facts for one goal's metric (transparent, rule-based)."""
        kind = goal["goal_type"]
        if kind == "weight":
            return {"current_weight": self.health.get_latest_weight(self.uid)}
        if kind == "total_steps":
            return {"total_steps": self.health.total_steps(self.uid)}
        if kind == "weekly_exercise":
            today = date.today()
            week_start = today - timedelta(days=today.weekday())
            aggregates = self.health.daily_aggregates(
                self.uid, week_start.isoformat(), today.isoformat())
            return {"weekly_minutes": sum(a["active_minutes"]
                                          for a in aggregates.values())}
        return self._sleep_facts()

    def _sleep_facts(self):
        """Average sleep over the last 7 days with a sleep record."""
        today = date.today()
        aggregates = self.health.daily_aggregates(
            self.uid, (today - timedelta(days=7)).isoformat(), today.isoformat())
        slept = [a["sleep_hours"] for a in aggregates.values() if a["sleep_hours"] > 0]
        return {"avg_sleep_hours": sum(slept) / len(slept) if slept else 0}

    def recompute(self, goal):
        """Recompute one goal's percentage and status; store changes.

        Completed goals stay frozen at their achieved state. Labels are
        attached here so freshly loaded rows (create/edit) carry them too.
        """
        if goal is None:
            return goal
        goal["type_label"] = config.GOAL_TYPE_LABELS.get(goal["goal_type"],
                                                         goal["goal_type"])
        goal["unit"] = config.GOAL_TARGET_UNITS.get(goal["goal_type"], "")
        if goal["status"] == "Completed":
            return goal
        percent = goal_percent(goal, self._facts(goal))
        status = goal_status(percent, goal["deadline"])
        if percent != goal["completion_percentage"] or status != goal["status"]:
            self.repos.goals.update_progress(self.uid, goal["goal_id"], percent, status)
            goal = dict(goal, completion_percentage=percent, status=status)
        return goal

    def recompute_all(self):
        """Recompute every Active goal. Returns the newly Completed ones."""
        completed = []
        for goal in self.list_goals("Active"):
            updated = self.recompute(goal)
            if updated and updated["status"] == "Completed":
                completed.append(updated)
        return completed
