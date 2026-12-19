"""CalculationService: pure, deterministic calculation rules (Model/Service).

No database, no Flask. Every function here is unit tested (NFR-05).
Phase 4 covers FR-06 (calories), FR-09 (BMI), FR-08 (sleep rules) and the
progress percentage used by FR-04, FR-07 and FR-10. Wellness score, streaks,
badges and challenge rules are added in the final phase.
"""
import math
import re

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

    # FR-06: Calorie Expenditure Estimation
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

    # FR-09: Weight Tracking and BMI Calculation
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
