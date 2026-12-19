"""Streak tracking and milestones (FR-18).

Pure functions over plain dictionaries of per-day facts, so they can be unit
tested without a database (NFR-05). Two streaks are tracked:

* Consistency streak - consecutive days meeting the chosen criterion
  (default: >= 70% of the step target OR >= 20 active minutes).
* Logging streak - consecutive days with any record at all.
"""
from datetime import date, timedelta

import config


def qualifies(facts, criterion, steps_ratio=config.STREAK_STEPS_RATIO,
              active_minutes=config.STREAK_ACTIVE_MINUTES):
    """True when one day's facts meet the chosen streak criterion."""
    if not facts:
        return False
    if criterion == "steps":
        return facts.get("steps", 0) >= facts.get("step_target", 0) * steps_ratio
    if criterion == "active":
        return facts.get("active_minutes", 0) >= active_minutes
    return (facts.get("steps", 0) >= facts.get("step_target", 0) * steps_ratio
            or facts.get("active_minutes", 0) >= active_minutes)


def current_streak(days, today, predicate):
    """Walk backwards from today while ``predicate(day_key, facts)`` holds.

    ``days`` maps 'YYYY-MM-DD' to that day's facts. A missing or
    non-qualifying day breaks the streak immediately.
    """
    streak, cursor = 0, today
    while True:
        key = cursor.isoformat()
        if key not in days or not predicate(key, days[key]):
            return streak
        streak += 1
        cursor -= timedelta(days=1)


def longest_streak(days, first_day, today, predicate):
    """Longest run of consecutive qualifying days between first_day and today."""
    best = run = 0
    cursor = first_day
    while cursor <= today:
        key = cursor.isoformat()
        if key in days and predicate(key, days[key]):
            run += 1
            best = max(best, run)
        else:
            run = 0
        cursor += timedelta(days=1)
    return best


def consistency_predicate(criterion):
    """Return a (facts) -> bool predicate for the chosen criterion."""
    return lambda _key, facts: qualifies(facts, criterion)


def logging_predicate(_key, _facts):
    """Logging streak: the day is present in the record set at all."""
    return True


# FR-18: Streak Tracking and Progress Milestones (3/7/14/30/60)
def compute_streaks(day_facts, record_dates, today, criterion):
    """Current and longest values for both streaks in one call.

    ``day_facts`` maps dates with record data to {"steps", "step_target",
    "active_minutes"}; ``record_dates`` is the set of dates with any record.
    """
    log_days = {day: {} for day in record_dates}
    cons = consistency_predicate(criterion)
    first = (date.fromisoformat(min(record_dates))
             if record_dates else today)
    return {
        "consistency_current": current_streak(day_facts, today, cons),
        "consistency_longest": longest_streak(day_facts, first, today, cons),
        "logging_current": current_streak(log_days, today, logging_predicate),
        "logging_longest": longest_streak(log_days, first, today, logging_predicate),
    }


def next_milestone(current, announced):
    """Highest milestone newly reached at ``current`` days, or None.

    The caller persists ``announced`` (users.streak_milestone) and resets it
    to 0 when the streak breaks, so each milestone fires once per run.
    """
    reached = [m for m in config.STREAK_MILESTONES if m <= current]
    if reached and reached[-1] > announced:
        return reached[-1]
    return None
