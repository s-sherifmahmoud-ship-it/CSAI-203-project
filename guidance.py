"""Rule-based wording for the daily challenge and activity suggestions (FR-20).

Pure functions, no database and no Flask. No machine learning: every sentence
comes from a fixed template that is picked by simple rules.
"""
import math

import config

SUGGESTIONS = {
    "steps": ["Take a 10-minute walk after a meal.",
              "Use the stairs instead of the lift today.",
              "Get off one stop early, or park a little farther away."],
    "active_minutes": ["Try a gentle 15-minute walking session.",
                       "Follow a short stretching or yoga routine.",
                       "Do 10 minutes of easy cycling or light movement."],
    "water": ["Keep a water bottle within reach and sip through the day.",
              "Drink a glass of water with every meal.",
              "Add a water reminder on the Reminders page."],
    "sleep": ["Keep a regular bed time tonight.",
              "Put screens away 30 minutes before bed.",
              "Keep your bedroom cool, dark and quiet."],
}

METRIC_NAMES = {"steps": "steps", "active_minutes": "active minutes",
                "water": "water intake", "sleep": "sleep"}


def challenge_text(metric, target, average):
    """The challenge sentence for a metric, a target and the recent daily average."""
    if metric == "steps":
        more = max(int(target - average), 0)
        return f"Walk {target:,} steps today, {more:,} more than your recent daily average."
    if metric == "active_minutes":
        return f"Be active for {target} minutes today."
    if metric == "water":
        glasses = max(math.ceil((target - average) / config.GLASS_ML), 1)
        plural = "glass" if glasses == 1 else "glasses"
        return f"Drink {glasses} extra {plural} of water today ({target:,} ml in total)."
    return f"Aim for {target:g} hours of sleep tonight."


def starter_text(water_target):
    """Challenge used when there is no recent data yet."""
    return f"Start simple: drink {water_target:,} ml of water today."


def suggestions_for(metric, goals):
    """Up to three suggestions: two for the weakest metric, one linked to an active goal."""
    chosen = list(SUGGESTIONS.get(metric, SUGGESTIONS["water"]))[:2]
    active = [g for g in goals if g["status"] == "Active"]
    if active:
        goal = active[0]
        label = config.GOAL_TYPES[goal["goal_type"]][0]
        chosen.append(f"Your goal \"{label}\" is {goal['completion_percentage']:g}% complete. "
                      "A small step today keeps it moving.")
    else:
        chosen.append(SUGGESTIONS.get(metric, SUGGESTIONS["water"])[2])
    return chosen[:3]
