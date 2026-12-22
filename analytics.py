"""CalculationService: pure, deterministic calculation rules (Model/Service).

No database, no Flask. Every function here is unit tested (NFR-05).
Covers FR-06 (calories), FR-08 (sleep rules), FR-09 (BMI), the progress
percentage used by FR-04, FR-07 and FR-10, and the Phase 5 rules: goal
progress (FR-11), wellness score (FR-12), daily rows (FR-13 to FR-15),
streaks (FR-18), badges (FR-19) and the daily challenge (FR-20).
"""
import math
import re
from datetime import date, datetime, timedelta

import config

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_MET_COLUMN = {"Light": "light_met", "Moderate": "moderate_met",
               "Vigorous": "vigorous_met"}


class CalculationService:
    """Stateless calculation helpers."""

    # FR-06 calories
    @staticmethod
    def get_met(exercise_type, intensity):
        """Return the MET value for an exercise_types row and an intensity."""
        if intensity not in _MET_COLUMN:
            raise ValueError(f"Unknown intensity: {intensity!r}")
        return float(exercise_type[_MET_COLUMN[intensity]])

    @staticmethod
    def estimate_calories(met, weight_kg, duration_minutes):
        """calories = MET x weight (kg) x duration (hours), rounded to a whole number."""
        if met <= 0 or weight_kg <= 0 or duration_minutes <= 0:
            raise ValueError("MET, weight and duration must be positive.")
        return int(math.floor(met * weight_kg * (duration_minutes / 60.0) + 0.5))  # half-up

    # FR-09 BMI
    @staticmethod
    def calculate_bmi(weight_kg, height_cm):
        """BMI = weight (kg) / height (m) squared, rounded to 1 decimal."""
        if weight_kg <= 0 or height_cm <= 0:
            raise ValueError("Weight and height must be positive.")
        height_m = height_cm / 100.0
        return round(weight_kg / (height_m ** 2), 1)

    @staticmethod
    def bmi_category(bmi):
        """Standard adult category (WHO thresholds)."""
        if bmi < config.BMI_UNDERWEIGHT_BELOW:
            return "Underweight"
        if bmi < config.BMI_NORMAL_BELOW:
            return "Normal"
        if bmi < config.BMI_OVERWEIGHT_BELOW:
            return "Overweight"
        return "Obese"

    # FR-08 sleep
    @staticmethod
    def parse_time(text):
        """Parse 'HH:MM' (24h) into minutes after midnight, or None if invalid."""
        match = _TIME_RE.match((text or "").strip())
        if not match:
            return None
        return int(match.group(1)) * 60 + int(match.group(2))

    @classmethod
    def sleep_hours(cls, bed_time, wake_time):
        """Hours between bed and wake time; a wake time before bed time means next day."""
        bed, wake = cls.parse_time(bed_time), cls.parse_time(wake_time)
        if bed is None or wake is None:
            raise ValueError("Times must be in HH:MM format.")
        minutes = (wake - bed) % (24 * 60)
        return round(minutes / 60.0, 2)

    @staticmethod
    def classify_sleep(hours, target_hours, tolerance=config.SLEEP_TOLERANCE_HOURS):
        """Below target / On target / Above target (within +/- tolerance hours)."""
        if hours < target_hours - tolerance:
            return "Below target"
        if hours > target_hours + tolerance:
            return "Above target"
        return "On target"

    # shared progress
    @staticmethod
    def progress_percent(current, target):
        """Whole-number percentage of target reached (not capped); 0 if no target."""
        if target is None or target <= 0 or current is None or current < 0:
            return 0
        return int(round(current / target * 100))

    # shared date helpers
    @staticmethod
    def to_date(value):
        """Accept a date, a datetime or an ISO 'YYYY-MM-DD' string."""
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()

    @classmethod
    def date_range(cls, start, end):
        """Every date from start to end, inclusive, as ISO strings (empty if end < start)."""
        first, last = cls.to_date(start), cls.to_date(end)
        return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]

    @classmethod
    def pick_targets(cls, target_rows, on_date):
        """Targets in force on a date from a list of rows sorted by effective_from."""
        if not target_rows:
            return dict(config.DEFAULT_TARGETS)
        chosen = target_rows[0]
        for row in target_rows:
            if cls.to_date(row["effective_from"]) <= cls.to_date(on_date):
                chosen = row
        return {"steps": chosen["steps"], "active_minutes": chosen["active_minutes"],
                "water_ml": chosen["water_ml"], "sleep_hours": chosen["sleep_hours"]}

    # FR-12 wellness score
    @staticmethod
    def wellness_label(score):
        """Excellent / Good / Fair / Needs Attention for a 0 to 100 score."""
        for lowest, label in config.WELLNESS_LABELS:
            if score >= lowest:
                return label
        return config.WELLNESS_LABELS[-1][1]

    @classmethod
    def wellness_score(cls, steps_pct, minutes_pct, water_pct, sleep_pct):
        """0 to 100 score: each component earns points in proportion to its % of target (max 100%)."""
        percents = {"steps": steps_pct, "active_minutes": minutes_pct,
                    "water": water_pct, "sleep": sleep_pct}
        names = {"steps": "Steps", "active_minutes": "Active minutes",
                 "water": "Water intake", "sleep": "Sleep"}
        parts, total = [], 0.0
        for key, maximum in config.WELLNESS_POINTS.items():
            capped = min(max(percents[key] or 0, 0), 100)
            points = maximum * capped / 100.0
            total += points
            parts.append({"key": key, "name": names[key], "percent": capped,
                          "points": round(points, 1), "max": maximum})
        score = int(math.floor(total + 0.5))
        return {"score": score, "label": cls.wellness_label(score), "components": parts,
                "disclaimer": config.WELLNESS_DISCLAIMER}

    # FR-13 to FR-15: one row per day
    @classmethod
    def day_rows(cls, start, end, series, target_rows):
        """Metrics, percentages and wellness score for each day from start to end."""
        rows = []
        for day in cls.date_range(start, end):
            raw = series.get(day, {})
            targets = cls.pick_targets(target_rows, day)
            steps, minutes = raw.get("steps", 0), raw.get("active_minutes", 0)
            water, sleep = raw.get("water", 0), raw.get("sleep")
            pct = cls.progress_percent
            percents = {"steps": pct(steps, targets["steps"]),
                        "active_minutes": pct(minutes, targets["active_minutes"]),
                        "water": pct(water, targets["water_ml"]),
                        "sleep": pct(sleep or 0, targets["sleep_hours"])}
            wellness = cls.wellness_score(percents["steps"], percents["active_minutes"],
                                          percents["water"], percents["sleep"])
            rows.append({"date": day, "steps": steps, "active_minutes": minutes,
                         "calories": raw.get("calories", 0), "water": water, "sleep": sleep,
                         "sleep_status": raw.get("sleep_status"), "weight": raw.get("weight"),
                         "has_data": bool(raw), "targets": targets, "percents": percents,
                         "wellness": wellness["score"]})
        return rows

    @staticmethod
    def compare(previous, current, digits=1):
        """Increase / Decrease / Unchanged between two averages (None if either is missing)."""
        if previous is None or current is None:
            return None
        before, after = round(previous, digits), round(current, digits)
        if after > before:
            return "Increase"
        return "Decrease" if after < before else "Unchanged"

    # FR-11 goals
    @staticmethod
    def goal_percent(goal_type, current, target, start=None):
        """Completion percentage (0 to 100, one decimal) for a goal."""
        if goal_type == "weight":
            if start is None:
                raise ValueError("A weight goal needs a starting weight.")
            if start == target:
                return 100.0 if current == target else 0.0
            share = (start - current) / (start - target)
        else:
            if target is None or target <= 0:
                raise ValueError("The goal target must be positive.")
            share = current / target
        return round(min(max(share, 0.0), 1.0) * 100, 1)

    @classmethod
    def goal_status(cls, status, percent, deadline, today):
        """Active, Completed or Expired. A completed goal stays completed."""
        if status == "Completed" or percent >= 100:
            return "Completed"
        if cls.to_date(today) > cls.to_date(deadline):
            return "Expired"
        return "Active"

    @classmethod
    def days_remaining(cls, deadline, today):
        """Whole days left until the deadline (never below 0)."""
        return max((cls.to_date(deadline) - cls.to_date(today)).days, 0)

    # FR-18 streaks
    @classmethod
    def day_qualifies(cls, criterion, row):
        """True when a day row reaches the chosen consistency-streak criterion."""
        steps_ok = row["percents"]["steps"] >= config.STREAK_STEPS_PERCENT
        active_ok = row["active_minutes"] >= config.STREAK_ACTIVE_MINUTES
        if criterion == "steps_70":
            return steps_ok
        if criterion == "active_20":
            return active_ok
        if criterion == "water_100":
            return row["percents"]["water"] >= 100
        return steps_ok or active_ok

    @classmethod
    def streak_lengths(cls, qualifying_dates, today):
        """(current, longest) run of consecutive days.

        The current run ends today, or yesterday while today has not qualified
        yet, so a streak is only lost after a whole day is missed.
        """
        last_day = cls.to_date(today)
        days = {cls.to_date(d) for d in qualifying_dates if cls.to_date(d) <= last_day}
        if not days:
            return 0, 0
        longest = run = 0
        previous = None
        for day in sorted(days):
            run = run + 1 if previous and (day - previous).days == 1 else 1
            longest = max(longest, run)
            previous = day
        cursor = last_day if last_day in days else last_day - timedelta(days=1)
        current = 0
        while cursor in days:
            current += 1
            cursor -= timedelta(days=1)
        return current, longest

    @staticmethod
    def milestone_reached(length):
        """Highest milestone (3, 7, 14, 30, 60) that a streak length has reached, or 0."""
        reached = [m for m in config.STREAK_MILESTONES if length >= m]
        return max(reached) if reached else 0

    @staticmethod
    def longest_run(flags):
        """Longest run of consecutive True values in a list."""
        best = run = 0
        for flag in flags:
            run = run + 1 if flag else 0
            best = max(best, run)
        return best

    # FR-20 daily challenge
    @staticmethod
    def weakest_metric(percents):
        """Metric with the lowest % of target (ties go to the first in the list)."""
        order = ("steps", "active_minutes", "water", "sleep")
        return min(order, key=lambda key: (percents.get(key, 0), order.index(key)))

    @staticmethod
    def challenge_target(metric, average, daily_target):
        """A target slightly above the recent average (never above the daily target)."""
        bump = config.CHALLENGE_BUMPS
        if metric == "steps":
            raw, step = average + bump["steps"], 100
        elif metric == "active_minutes":
            raw, step = average + bump["active_minutes"], 1
        elif metric == "water":
            raw, step = average + bump["water_ml"], 50
        else:
            raw, step = average + bump["sleep_hours"], 0.5
        value = min(raw, daily_target)
        value = max(value, average)  # a target below the average would be no challenge
        rounded = math.ceil(value / step) * step
        return rounded if metric == "sleep" else int(rounded)
