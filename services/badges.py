"""Achievement badge rules (FR-19).

Pure rule evaluation: given plain facts about the user's data, return the
condition keys that are satisfied. Persistence (award once, store the date)
lives in the repository; deleting records never revokes a badge.
"""
from datetime import date, timedelta

# condition_keys must match database/reference_data.sql
BADGE_RULES = ("first_log", "first_goal_completed", "streak_7", "hydration_hero",
               "sleep_champion", "steps_100k", "weight_goal_reached")


def met_target_dates(aggregates, targets_by_day, value_key, target_key):
    """Dates in ``aggregates`` where the daily value reached the day's target."""
    out = set()
    for day, values in aggregates.items():
        target = (targets_by_day.get(day) or {}).get(target_key)
        if target and values.get(value_key, 0) >= target:
            out.add(day)
    return out


def longest_run(dates):
    """Longest run of consecutive calendar days inside a set of dates."""
    if not dates:
        return 0
    best = run = 1
    ordered = sorted(date.fromisoformat(d) for d in dates)
    for previous, current in zip(ordered, ordered[1:]):
        run = run + 1 if current - previous == timedelta(days=1) else 1
        best = max(best, run)
    return best


# FR-19: Achievement Badges (7 rules, awarded once)
def evaluate(facts):
    """Return the badge condition keys satisfied by ``facts``.

    Recognised keys: any_records, goals_completed, consistency_streak,
    water_run, sleep_run, total_steps, weight_goal_completed.
    """
    earned = []
    if facts.get("any_records"):
        earned.append("first_log")
    if facts.get("goals_completed", 0) > 0:
        earned.append("first_goal_completed")
    if facts.get("consistency_streak", 0) >= 7:
        earned.append("streak_7")
    if facts.get("water_run", 0) >= 5:
        earned.append("hydration_hero")
    if facts.get("sleep_run", 0) >= 5:
        earned.append("sleep_champion")
    if facts.get("total_steps", 0) >= 100_000:
        earned.append("steps_100k")
    if facts.get("weight_goal_completed"):
        earned.append("weight_goal_reached")
    return earned
