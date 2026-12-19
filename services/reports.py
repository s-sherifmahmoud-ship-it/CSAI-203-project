"""Weekly and monthly progress reports (FR-14).

Pure aggregation and formatting over data already collected by the
repository: totals, daily averages, best/worst day, average wellness, days
each target was met, weight change, previous-period comparison and a short
rule-based text summary. Unit tested without a database (NFR-05).
"""
from datetime import timedelta

from services.wellness import wellness_score

METRICS = ("steps", "active_minutes", "calories", "water_ml", "sleep_hours")
METRIC_LABELS = {"steps": "steps", "active_minutes": "active minutes",
                 "calories": "calories", "water_ml": "water", "sleep_hours": "sleep"}
# Comparison precision per metric ("unchanged" is judged after rounding).
PRECISION = {"steps": 0, "active_minutes": 0, "calories": 0, "water_ml": 0,
             "sleep_hours": 1, "wellness": 1}


def days_between(start, end):
    """All calendar days from start to end, inclusive."""
    out, cursor = [], start
    while cursor <= end:
        out.append(cursor)
        cursor += timedelta(days=1)
    return out


def daily_wellness(aggregates, targets_by_day):
    """{date: wellness dict} for every day present in ``aggregates``."""
    out = {}
    for day, values in aggregates.items():
        out[day] = wellness_score(values["steps"], values["active_minutes"],
                                  values["water_ml"], values["sleep_hours"],
                                  targets_by_day.get(day, {}))
    return out


def _average(totals, day_count):
    """Per-metric daily averages over the calendar days of the period."""
    return {name: (totals[name] / day_count if day_count else 0) for name in METRICS}


def _totals(aggregates):
    """Sum each metric across the days that have data."""
    totals = {name: 0 for name in METRICS}
    for values in aggregates.values():
        for name in METRICS:
            totals[name] += values.get(name, 0)
    return totals


def _days_met(aggregates, targets_by_day):
    """Count days where each daily target was reached."""
    met = {name: 0 for name in ("steps", "active_minutes", "water_ml", "sleep_hours")}
    for day, values in aggregates.items():
        target = targets_by_day.get(day, {})
        for name in met:
            if target.get(name) and values.get(name, 0) >= target[name]:
                met[name] += 1
    return met


def _weight_change(weights):
    """First-to-last weight change inside the period, or None."""
    if len(weights) < 2:
        return None
    return round(weights[-1][1] - weights[0][1], 1)


def _compare(current, previous, name):
    """'increase', 'decrease', 'unchanged', or None when not comparable."""
    if previous is None:
        return None
    digits = PRECISION[name]
    a, b = round(current, digits), round(previous, digits)
    if a == b:
        return "unchanged"
    return "increase" if a > b else "decrease"


def _format_value(name, value):
    """Human-readable average for one metric (used in the text summary)."""
    digits = PRECISION[name]
    if name == "sleep_hours":
        return f"{value:,.{digits}f} hours"
    return f"{round(value):,} {METRIC_LABELS[name]}"


def text_summary(report):
    """Short rule-based sentences describing the period vs the previous one."""
    lines = []
    previous = report.get("previous_averages")
    for name in ("sleep_hours", "steps", "active_minutes", "water_ml", "calories"):
        if not previous:
            break
        current = report["averages"][name]
        before = previous[name]
        verb = {"increase": "rose", "decrease": "fell"}.get(
            report["comparisons"].get(name), "stayed at")
        if report["comparisons"].get(name) == "unchanged":
            lines.append(f"Your average {METRIC_LABELS[name]} stayed at "
                         f"{_format_value(name, before)}.")
        else:
            lines.append(f"Your average {METRIC_LABELS[name]} {verb} from "
                         f"{_format_value(name, before)} to {_format_value(name, current)}.")
    if report.get("best_day"):
        lines.append(f"Best day: {report['best_day']['date']} "
                     f"(wellness {report['best_day']['score']}).")
    if report.get("worst_day") and report["worst_day"] != report.get("best_day"):
        lines.append(f"Worst day: {report['worst_day']['date']} "
                     f"(wellness {report['worst_day']['score']}).")
    change = report.get("weight_change")
    if change is not None:
        direction = "up" if change > 0 else "down" if change < 0 else "steady"
        lines.append(f"Weight: {direction} {abs(change):g} kg in this period.")
    if previous is None:
        lines.append("No previous period to compare with yet.")
    return lines


def build_report(period, start, end, aggregates, targets_by_day, weights, prev=None):
    """Assemble one full report. ``prev`` is (aggregates, weights) of the
    previous period, or None. Periods with no data return has_data=False."""
    days = days_between(start, end)
    if not aggregates and not weights:
        return {"has_data": False, "period": period, "start": start, "end": end}
    totals = _totals(aggregates)
    averages = _average(totals, len(days))
    wellness = daily_wellness(aggregates, targets_by_day)
    scores = {day: result["score"] for day, result in wellness.items()}
    best = max(scores, key=scores.get) if scores else None
    worst = min(scores, key=scores.get) if scores else None
    averages["wellness"] = round(sum(scores.values()) / len(scores), 1) if scores else 0.0
    prev_averages = None
    comparisons = {}
    if prev is not None and (prev[0] or prev[1]):
        prev_days = len(days_between(prev[2], prev[3]))
        prev_averages = _average(_totals(prev[0]), prev_days)
        prev_scores = [r["score"] for r in daily_wellness(prev[0], prev[1]).values()]
        prev_averages["wellness"] = round(sum(prev_scores) / len(prev_scores), 1) \
            if prev_scores else 0.0
        for name in (*METRICS, "wellness"):
            comparisons[name] = _compare(averages[name], prev_averages[name], name)
    report = {
        "has_data": True, "period": period, "start": start, "end": end,
        "days": len(days), "totals": totals, "averages": averages,
        "days_met": _days_met(aggregates, targets_by_day),
        "weight_change": _weight_change(weights),
        "average_wellness": (round(sum(scores.values()) / len(scores), 1)
                             if scores else None),
        "best_day": {"date": best, "score": scores[best]} if best else None,
        "worst_day": {"date": worst, "score": scores[worst]} if worst else None,
        "previous_averages": prev_averages, "comparisons": comparisons,
    }
    report["summary"] = text_summary(report)
    return report
