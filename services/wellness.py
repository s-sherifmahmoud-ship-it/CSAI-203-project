"""Daily Wellness Score (FR-12): transparent, rule-based, 0 to 100.

Pure functions: no database, no Flask. Every rule is explainable in the
breakdown shown to the user, and every function is unit tested (NFR-05).
"""
import math

import config


def component_points(current, target, weight):
    """Points earned by one component: weight x min(current / target, 1).

    Missing data (None) or a non-positive target counts as zero. Returns a
    float; callers round for display.
    """
    if current is None or not target or target <= 0:
        return 0.0
    ratio = max(0.0, min(current / target, 1.0))
    return weight * ratio


def score_label(score):
    """Map a whole score to its band label (Excellent / Good / Fair / Needs Attention)."""
    for floor, label in config.WELLNESS_BANDS:
        if score >= floor:
            return label
    return config.WELLNESS_BANDS[-1][1]


# FR-12: Daily Wellness Score (0-100, fixed weights 30/25/20/25)
def wellness_score(steps, active_minutes, water_ml, sleep_hours, targets):
    """Compute the full wellness result for one day.

    Returns {"score", "label", "breakdown" (four lines), "disclaimer"}.
    The score is the rounded sum of the four weighted components.
    """
    parts = (
        ("Steps", steps, targets.get("steps"), config.WELLNESS_COMPONENTS["steps"], "{:,}"),
        ("Active minutes", active_minutes, targets.get("active_minutes"),
         config.WELLNESS_COMPONENTS["active_minutes"], "{:,}"),
        ("Water", water_ml, targets.get("water_ml"), config.WELLNESS_COMPONENTS["water_ml"],
         "{:,}"),
        ("Sleep", sleep_hours, targets.get("sleep_hours"),
         config.WELLNESS_COMPONENTS["sleep_hours"], "{:g}"),
    )
    breakdown, total = [], 0.0
    for name, current, target, weight, fmt in parts:
        current = current or 0
        points = component_points(current, target, weight)
        total += points
        breakdown.append(
            f"{name}: {round(points):g} of {weight:g} points "
            f"({fmt.format(current)} of {fmt.format(target or 0)})")
    score = int(math.floor(total + 0.5))  # round half up, like the calorie estimate
    return {"score": score, "label": score_label(score), "breakdown": breakdown,
            "disclaimer": config.WELLNESS_DISCLAIMER}
