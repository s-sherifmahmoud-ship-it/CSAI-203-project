"""Fitness goal completion rules (FR-11).

Pure functions: given a goal row and the current facts, they return the
completion percentage and the Active / Completed / Expired status.
Unit tested with normal, boundary and invalid inputs (NFR-05).
"""
from datetime import date


def _clamp_percent(value):
    """Whole percentage between 0 and 100."""
    if value != value:  # NaN guard
        return 0
    return max(0, min(int(round(value)), 100))


def weight_percent(target, start, current):
    """Progress from the starting weight towards the target weight.

    Losing weight: (start - current) / (start - target). Gaining weight:
    (current - start) / (target - start). A target equal to the start means
    the goal is already satisfied.
    """
    if start is None or current is None:
        return 0
    if target == start:
        return 100
    if target < start:  # weight loss goal
        return _clamp_percent((start - current) / (start - target) * 100)
    return _clamp_percent((current - start) / (target - start) * 100)  # gain


def goal_percent(goal, facts):
    """Completion percentage for one goal given current facts.

    ``goal`` needs goal_type, target_value and start_value; ``facts`` holds
    current_weight, total_steps, weekly_minutes and avg_sleep_hours.
    """
    target = float(goal["target_value"])
    if target <= 0:
        return 0
    kind = goal["goal_type"]
    if kind == "weight":
        return weight_percent(target, goal.get("start_value"), facts.get("current_weight"))
    if kind == "weekly_exercise":
        return _clamp_percent((facts.get("weekly_minutes") or 0) / target * 100)
    if kind == "total_steps":
        return _clamp_percent((facts.get("total_steps") or 0) / target * 100)
    if kind == "nightly_sleep":
        return _clamp_percent((facts.get("avg_sleep_hours") or 0) / target * 100)
    return 0


def goal_status(percent, deadline, today=None, already_completed=False):
    """Active, Completed or Expired.

    Reaching 100% completes the goal for good (even after the deadline);
    only goals still Active can expire.
    """
    today = today or date.today()
    if already_completed or percent >= 100:
        return "Completed"
    deadline_date = date.fromisoformat(str(deadline))
    if deadline_date < today:
        return "Expired"
    return "Active"
