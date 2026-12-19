"""Personalized daily challenge and activity suggestions (FR-20).

Rule-based and transparent: 7-day averages pick the weakest metric, a
predefined template turns it into today's challenge with a target slightly
above the recent average, and up to three suggestions are derived the same
way. All text is general wellness guidance (disclaimer rendered by the view).
"""
import math
from datetime import timedelta

# Order used both for "weakest metric" ties and for suggestion priority.
METRIC_ORDER = ("steps", "active_minutes", "water_ml", "sleep_hours")

LABELS = {"steps": "steps", "active_minutes": "active minutes",
          "water_ml": "ml of water", "sleep_hours": "hours of sleep"}


def seven_day_averages(aggregates, targets_by_day, today, days=7):
    """Average per metric over the ``days`` days ending at ``today``.

    Returns {metric: {"average": float, "percent": int, "target": number}}.
    Missing days count as zero, matching the wellness score rules.
    """
    keys = {"steps": "steps", "active_minutes": "active_minutes",
            "water_ml": "water_ml", "sleep_hours": "sleep_hours"}
    totals = {name: 0.0 for name in keys}
    for offset in range(days):
        day = (today - timedelta(days=days - 1 - offset)).isoformat()
        values = aggregates.get(day, {})
        for name, key in keys.items():
            totals[name] += values.get(key, 0)
    out = {}
    for name, key in keys.items():
        average = totals[name] / days
        target = (targets_by_day.get(today.isoformat()) or {}).get(key) or 0
        percent = int(round(average / target * 100)) if target else 0
        out[name] = {"average": average, "percent": percent, "target": target}
    return out


def weakest_metric(averages):
    """Metric with the lowest percentage of its target (ties: METRIC_ORDER)."""
    return min(METRIC_ORDER, key=lambda name: (averages[name]["percent"],
                                               METRIC_ORDER.index(name)))


def build_challenge(weakest, averages, yesterday, targets):
    """Pick today's challenge text and target from the predefined rule list.

    ``yesterday`` is the previous day's aggregate (or None); the target is set
    slightly above the recent average, per the specification.
    """
    avg = averages[weakest]
    if weakest == "steps":
        base = yesterday.get("steps", 0) if yesterday else avg["average"]
        target = int(math.ceil(base + 1_000))
        return {"metric": weakest, "target_value": target,
                "text": f"Walk {target:,} steps today"}
    if weakest == "water_ml":
        target = int(math.ceil((avg["average"] + 750) / 50) * 50)  # 3 extra glasses
        return {"metric": weakest, "target_value": target,
                "text": f"Drink {target:,} ml of water today"}
    if weakest == "active_minutes":
        target = int(math.ceil(avg["average"] / 5) * 5 + 10)
        return {"metric": weakest, "target_value": target,
                "text": f"Be active for {target} minutes today"}
    target = round(min(avg["target"] or 8.0, avg["average"] + 0.5), 1)
    return {"metric": weakest, "target_value": target,
            "text": f"Sleep at least {target:g} hours tonight"}


def suggestions(weakest, averages, has_active_goal):
    """Up to three rule-based activity suggestions for the day."""
    tips = {
        "steps": "Take a short walk after a meal to add easy steps.",
        "active_minutes": "Try a gentle 15-minute walk or stretching session today.",
        "water_ml": "Keep a bottle on your desk and sip regularly through the day.",
        "sleep_hours": "Aim to go to bed 30 minutes earlier tonight.",
    }
    out = [tips[weakest]]
    if averages["active_minutes"]["percent"] < 100:
        out.append("Stand up and move for a few minutes every hour.")
    if has_active_goal:
        out.append("Your weekly exercise goal is waiting - a short session keeps it on track.")
    elif len(out) < 3:
        out.append("Take a five-minute stretch break this afternoon.")
    return out[:3]


def challenge_met(metric, target_value, today_values):
    """True when today's data already satisfies the challenge condition."""
    return float(today_values.get(metric) or 0) >= float(target_value)
