"""HealthController: validates and coordinates health logging.

Covers FR-04 (steps), FR-05 (exercise), FR-06 (calorie estimate),
FR-07 (water), FR-08 (sleep) and FR-09 (weight and BMI).
No SQL and no Flask here (MVC boundary rules).
"""
from datetime import datetime

import config
from controllers import validation as v
from controllers.result import Result


class HealthController:
    """Validates and coordinates health logging (FR-04 to FR-09)."""
    def __init__(self, session, repos, calc, db):
        """Wire the shared collaborators for the logging screens."""
        self.session = session
        self.users = repos.users
        self.health = repos.health
        self.calc = calc
        self.db = db

    # helpers
    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    def _day_label(self, date, word):
        """Human label: 'today' when the date is today, otherwise the date."""
        return f"{word} today" if date == v.today_str() else f"{word} on {date}"

    def _progress(self, current, target):
        """Widget progress dict: current, target and percent of target."""
        return {"current": current, "target": target,
                "percent": self.calc.progress_percent(current, target)}

    # FR-04 steps
    # FR-04: Daily Step Logging
    def save_steps(self, date_text, steps_text, mode=None):
        """mode: None (ask if a record exists), 'replace' or 'add'."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        steps, err = v.parse_int(steps_text, "Steps", *config.STEPS_RANGE)
        if err:
            return Result(False, err, field_errors={"steps": err})

        existing = self.health.get_steps(self.uid, date)
        if existing is not None and not mode:
            return Result(False, f"A record already exists for {date} ({existing:,} steps). "
                          "Replace it or add to it?", data={"existing": existing},
                          needs_confirmation=True)
        total = steps + existing if (mode == "add" and existing is not None) else steps
        if total > config.STEPS_RANGE[1]:
            err = f"The total would be {total:,}; steps must be at most {config.STEPS_RANGE[1]:,}."
            return Result(False, err, field_errors={"steps": err})

        self.health.save_steps(self.uid, date, total)
        target = self.users.get_targets(self.uid, date)["steps"]
        progress = self._progress(total, target)
        label = f"{self._day_label(date, 'Steps')}: {total:,} / {target:,} ({progress['percent']}%)"
        return Result(True, f"Steps saved. {label}", data=progress)

    # FR-05 exercise
    def get_exercise_type_names(self):
        """Get exercise type names."""
        return [t["name"] for t in self.health.list_exercise_types()]

    def _estimate(self, type_name, minutes, intensity):
        """Return (kcal, error Result) for a validated session."""
        weight = self.health.get_latest_weight(self.uid)
        if not weight:
            return None, Result(False, "Please complete your profile (weight) first so "
                                "calories can be estimated.", data={"needs_profile": True})
        etype = self.health.get_exercise_type(type_name)
        met = self.calc.get_met(etype, intensity)
        return self.calc.estimate_calories(met, weight, minutes), None

    def _validate_session(self, type_name, minutes_text, intensity):
        """Validate type, duration and intensity; returns (type, minutes, intensity, errors)."""
        errors = {}
        if not self.health.get_exercise_type(type_name or ""):
            errors["type"] = "Please choose an exercise type from the list."
        minutes, err = v.parse_int(minutes_text, "Duration (minutes)", *config.EXERCISE_MINUTES_RANGE)
        if err:
            errors["minutes"] = err
        if intensity not in config.INTENSITIES:
            errors["intensity"] = "Intensity must be Light, Moderate or Vigorous."
        return minutes, errors

    # FR-05: Exercise Session Logging
    def save_exercise(self, date_text, type_name, minutes_text, intensity, note=""):
        """Save exercise."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        minutes, errors = self._validate_session(type_name, minutes_text, intensity)
        note = (note or "").strip()
        if len(note) > config.NOTE_MAX:
            errors["note"] = f"Note must be at most {config.NOTE_MAX} characters."
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)

        kcal, problem = self._estimate(type_name, minutes, intensity)
        if problem:
            return problem
        etype = self.health.get_exercise_type(type_name)
        self.health.add_exercise(self.uid, etype["type_id"], date, minutes, intensity, note, kcal)
        total = self.health.get_daily_active_minutes(self.uid, date)
        target = self.users.get_targets(self.uid, date)["active_minutes"]
        return Result(True, f"Session saved. Estimated calories burned: {kcal} kcal (approximate). "
                      f"{self._day_label(date, 'Active minutes')}: {total} / {target}.",
                      data={"calories": kcal, **self._progress(total, target)})

    # FR-06 calorie calculator (nothing is saved)
    def calculate_calories(self, type_name, minutes_text, intensity):
        """Calculate calories."""
        minutes, errors = self._validate_session(type_name, minutes_text, intensity)
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)
        kcal, problem = self._estimate(type_name, minutes, intensity)
        if problem:
            return problem
        return Result(True, f"Estimated calories burned: {kcal} kcal (approximate).",
                      data={"calories": kcal})

    # FR-07 water
    # FR-07: Water Intake Tracking
    def save_water(self, date_text, amount_text):
        """Save water."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        amount, err = v.parse_int(amount_text, "Water amount (ml)", *config.WATER_ML_RANGE)
        if err:
            return Result(False, err, field_errors={"amount": err})
        self.health.add_water_entry(self.uid, date, datetime.now().isoformat(timespec="seconds"), amount)
        total = self.health.get_daily_water_total(self.uid, date)
        target = self.users.get_targets(self.uid, date)["water_ml"]
        progress = self._progress(total, target)
        message = f"{total:,} / {target:,} ml ({progress['percent']}%)"
        if total > config.WATER_DAILY_NOTICE_ML:
            message += (f". Your total is above {config.WATER_DAILY_NOTICE_ML:,} ml for "
                        "the day; please check that the entries are correct.")
        return Result(True, message, data=progress)

    # FR-08 sleep
    # FR-08: Sleep Duration Logging
    def save_sleep(self, date_text, mode, bed_time="", wake_time="", hours_text="", replace=False):
        """mode: 'times' (bed + wake) or 'hours'. replace=True overwrites an existing record."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        low, high = config.SLEEP_HOURS_RANGE
        hours, bed_time, wake_time, err = v.parse_sleep(
            mode, bed_time, wake_time, hours_text, self.calc, low, high)
        if err:
            return Result(False, err, field_errors={"times" if mode == "times" else "hours": err})

        existing = self.health.get_sleep(self.uid, date)
        if existing and not replace:
            return Result(False, f"A sleep record already exists for {date} "
                          f"({existing['total_hours']:g} hours). Replace it?",
                          data={"existing": existing["total_hours"]}, needs_confirmation=True)
        target = self.users.get_targets(self.uid, date)["sleep_hours"]
        status = self.calc.classify_sleep(hours, target)
        self.health.save_sleep(self.uid, date, bed_time, wake_time, hours, status)
        return Result(True, f"You slept {hours:g} hours ({status}).",
                      data={"hours": hours, "status": status, **self._progress(hours, target)})

    # FR-09 weight and BMI
    def get_weight_summary(self):
        """Latest weight record plus the net change since the first one, or None."""
        latest = self.health.get_latest_weight_record(self.uid)
        if latest is None:
            return None
        first = self.health.get_first_weight_record(self.uid)
        return {**latest, "change": round(latest["weight_kg"] - first["weight_kg"], 1),
                "since": first["date"]}

    # FR-09: Weight Tracking and BMI Calculation
    def save_weight(self, date_text, weight_text):
        """Save weight."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        weight, err = v.parse_float(weight_text, "Weight (kg)", *config.WEIGHT_KG_RANGE)
        if err:
            return Result(False, err, field_errors={"weight": err})
        height = self.users.get_profile(self.uid)["height_cm"]
        bmi = category = None
        if height:
            bmi = self.calc.calculate_bmi(weight, height)
            category = self.calc.bmi_category(bmi)
        self.health.record_weight(self.uid, date, weight, bmi, category)

        first = self.health.get_first_weight_record(self.uid)
        latest = self.health.get_latest_weight_record(self.uid)
        change = round(latest["weight_kg"] - first["weight_kg"], 1)
        change_text = f"Weight change since first entry: {change:+.1f} kg."
        if bmi is None:
            return Result(True, "Weight saved. Add your height in My Profile to see your BMI. "
                          + change_text, data={"bmi": None, "change": change})
        return Result(True, f"BMI: {bmi} ({category} range). General indicator only, "
                      f"not a diagnosis. {change_text}",
                      data={"bmi": bmi, "category": category, "change": change})
