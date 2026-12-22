"""HealthController: validates and coordinates health logging.

Covers FR-04 (steps), FR-05 (exercise), FR-06 (calorie estimate),
FR-07 (water), FR-08 (sleep) and FR-09 (weight and BMI). After every save it
asks the EngagementController to refresh goals, streaks, badges and the
challenge. No SQL and no Flask here (MVC boundary rules).
"""
from datetime import datetime

import config
from controllers import record_rules as rules
from controllers import validation as v
from controllers.result import Result


class HealthController:
    """Validates and coordinates health logging (FR-04 to FR-09)."""

    def __init__(self, session, user_model, health_model, calc_service, db, engagement=None):
        self.session = session
        self.users = user_model
        self.health = health_model
        self.calc = calc_service
        self.db = db
        self.engagement = engagement

    # helpers
    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    def _fail(self, errors):
        return Result(False, rules.first_message(errors), field_errors=errors)

    def _done(self, result, date):
        """After a successful save: refresh goals, streaks, badges, challenge."""
        if self.engagement:
            result.data["notices"] = self.engagement.after_record_change(date)
        return result

    def _day_label(self, date, word):
        return f"{word} today" if date == v.today_str() else f"{word} on {date}"

    def _progress(self, current, target):
        return {"current": current, "target": target,
                "percent": self.calc.progress_percent(current, target)}

    # FR-04 steps
    def save_steps(self, date_text, steps_text, mode=None):
        """mode: None (ask if a record exists), 'replace' or 'add'."""
        values, errors = rules.check_steps(date_text, steps_text)
        if errors:
            return self._fail(errors)
        date, steps = values["date"], values["steps"]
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
        return self._done(Result(True, f"Steps saved. {label}", data=progress), date)

    # FR-05 exercise
    def get_exercise_type_names(self):
        """Names of the predefined exercise types."""
        return [t["name"] for t in self.health.list_exercise_types()]

    def estimate_for(self, type_name, minutes, intensity):
        """Return (kcal, error Result) for a validated session."""
        weight = self.health.get_latest_weight(self.uid)
        if not weight:
            return None, Result(False, "Please complete your profile (weight) first so "
                                "calories can be estimated.", data={"needs_profile": True})
        etype = self.health.get_exercise_type(type_name)
        met = self.calc.get_met(etype, intensity)
        return self.calc.estimate_calories(met, weight, minutes), None

    def save_exercise(self, date_text, type_name, minutes_text, intensity, note=""):
        """Save an exercise session with its estimated calories."""
        values, errors = rules.check_exercise(date_text, type_name, minutes_text, intensity,
                                              note, self.get_exercise_type_names())
        if errors:
            return self._fail(errors)
        date, minutes = values["date"], values["minutes"]
        kcal, problem = self.estimate_for(type_name, minutes, intensity)
        if problem:
            return problem
        etype = self.health.get_exercise_type(type_name)
        self.health.add_exercise(self.uid, etype["type_id"], date, minutes, intensity,
                                 values["note"], kcal)
        total = self.health.get_daily_active_minutes(self.uid, date)
        target = self.users.get_targets(self.uid, date)["active_minutes"]
        result = Result(True, f"Session saved. Estimated calories burned: {kcal} kcal (approximate). "
                        f"{self._day_label(date, 'Active minutes')}: {total} / {target}.",
                        data={"calories": kcal, **self._progress(total, target)})
        return self._done(result, date)

    # FR-06 calorie calculator (nothing is saved)
    def calculate_calories(self, type_name, minutes_text, intensity):
        """Estimate calories for a hypothetical session."""
        values, errors = rules.check_calculator(type_name, minutes_text, intensity,
                                                self.get_exercise_type_names())
        if errors:
            return self._fail(errors)
        kcal, problem = self.estimate_for(type_name, values["minutes"], intensity)
        if problem:
            return problem
        return Result(True, f"Estimated calories burned: {kcal} kcal (approximate).",
                      data={"calories": kcal})

    # FR-07 water
    def save_water(self, date_text, amount_text):
        """Add one water entry."""
        values, errors = rules.check_water(date_text, amount_text)
        if errors:
            return self._fail(errors)
        date = values["date"]
        self.health.add_water_entry(self.uid, date, datetime.now().isoformat(timespec="seconds"),
                                    values["amount"])
        total = self.health.get_daily_water_total(self.uid, date)
        target = self.users.get_targets(self.uid, date)["water_ml"]
        progress = self._progress(total, target)
        message = f"{total:,} / {target:,} ml ({progress['percent']}%)"
        if total > config.WATER_DAILY_NOTICE_ML:
            message += (f". Your total is above {config.WATER_DAILY_NOTICE_ML:,} ml for "
                        "the day; please check that the entries are correct.")
        return self._done(Result(True, message, data=progress), date)

    # FR-08 sleep
    def save_sleep(self, date_text, mode, bed_time="", wake_time="", hours_text="", replace=False):
        """mode: 'times' (bed + wake) or 'hours'. replace=True overwrites an existing record."""
        values, errors = rules.check_sleep(date_text, mode, bed_time, wake_time, hours_text, self.calc)
        if errors:
            return self._fail(errors)
        date, hours = values["date"], values["hours"]
        existing = self.health.get_sleep(self.uid, date)
        if existing and not replace:
            return Result(False, f"A sleep record already exists for {date} "
                          f"({existing['total_hours']:g} hours). Replace it?",
                          data={"existing": existing["total_hours"]}, needs_confirmation=True)
        target = self.users.get_targets(self.uid, date)["sleep_hours"]
        status = self.calc.classify_sleep(hours, target)
        self.health.save_sleep(self.uid, date, values["bed_time"], values["wake_time"], hours, status)
        result = Result(True, f"You slept {hours:g} hours ({status}).",
                        data={"hours": hours, "status": status, **self._progress(hours, target)})
        return self._done(result, date)

    # FR-09 weight and BMI
    def get_weight_summary(self):
        """Latest weight record plus the net change since the first one, or None."""
        latest = self.health.get_latest_weight_record(self.uid)
        if latest is None:
            return None
        first = self.health.get_first_weight_record(self.uid)
        return {**latest, "change": round(latest["weight_kg"] - first["weight_kg"], 1),
                "since": first["date"]}

    def bmi_for(self, weight):
        """(bmi, category) from the profile height, or (None, None) without a height."""
        height = self.users.get_profile(self.uid)["height_cm"]
        if not height:
            return None, None
        bmi = self.calc.calculate_bmi(weight, height)
        return bmi, self.calc.bmi_category(bmi)

    def save_weight(self, date_text, weight_text):
        """Save a weight and show BMI and the change since the first entry."""
        values, errors = rules.check_weight(date_text, weight_text)
        if errors:
            return self._fail(errors)
        date, weight = values["date"], values["weight"]
        bmi, category = self.bmi_for(weight)
        self.health.record_weight(self.uid, date, weight, bmi, category)
        first = self.health.get_first_weight_record(self.uid)
        latest = self.health.get_latest_weight_record(self.uid)
        change = round(latest["weight_kg"] - first["weight_kg"], 1)
        change_text = f"Weight change since first entry: {change:+.1f} kg."
        if bmi is None:
            result = Result(True, "Weight saved. Add your height in My Profile to see your BMI. "
                            + change_text, data={"bmi": None, "change": change})
        else:
            result = Result(True, f"BMI: {bmi} ({category} range). General indicator only, "
                            f"not a diagnosis. {change_text}",
                            data={"bmi": bmi, "category": category, "change": change})
        return self._done(result, date)
