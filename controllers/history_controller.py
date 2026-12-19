"""HistoryController: browse, edit and delete past records (FR-16).

Edits apply the same validation as creation, recalculations run after every
change (calories for exercise, BMI for weight, goals/streaks/badges via the
ProgressController), and every statement is scoped to the current user.
"""
import config
from controllers import validation as v
from controllers.base import BaseController
from controllers.result import Result
from db_manager import DuplicateKeyError

KINDS = ("steps", "exercise", "water", "sleep", "weight")


# FR-16: Record History, Editing, and Deletion
class HistoryController(BaseController):
    """Filter, edit and delete the logged-in user's records (FR-16)."""

    # reading
    def list_records(self, kind, date_from, date_to, type_name="", order="desc"):
        """Rows for the history table, filtered by type, range and order."""
        if kind not in KINDS:
            return Result(False, "Please choose a record type from the list.",
                          field_errors={"kind": "Unknown record type."})
        start, err = self._bound(date_from, config.EARLIEST_DATE)
        if err:
            return Result(False, err, field_errors={"date_from": err})
        end, err = self._bound(date_to, v.today_str())
        if err:
            return Result(False, err, field_errors={"date_to": err})
        if start > end:
            return Result(False, "Start date must be on or before the end date.",
                          field_errors={"date_from": "Start date must be on or "
                                                     "before the end date."})
        direction = "asc" if order == "asc" else "desc"
        rows = self._query(kind, start, end, type_name, direction)
        return Result(True, data={"rows": rows, "kind": kind, "start": start,
                                  "end": end, "order": direction})

    def _bound(self, text, default):
        """A date filter value, defaulting to ``default`` when left blank."""
        text = (text or "").strip()
        if not text:
            return default, None
        return v.parse_date(text)

    def _query(self, kind, start, end, type_name, order):
        """Dispatch to the repository method of one record type."""
        if kind == "exercise":
            return self.health.list_exercises(self.uid, start, end,
                                              type_name or None, order)
        method = {"steps": "list_steps", "water": "list_water",
                  "sleep": "list_sleep", "weight": "list_weights"}[kind]
        return getattr(self.health, method)(self.uid, start, end, order)

    def get_record(self, kind, record_id):
        """One row for the edit form, or None."""
        if kind == "steps":
            return self.health.get_steps_row(self.uid, record_id)
        table = {"exercise": "get_exercise_session", "water": "get_water_entry",
                 "sleep": "get_sleep_by_id", "weight": "get_weight_record"}
        method = getattr(self.health, table[kind], None)
        return method(self.uid, record_id) if method else None

    # editing (same validation as creation)
    def edit(self, kind, record_id, form):
        """Validate and store an edit for one record."""
        handler = {"steps": self._edit_steps, "exercise": self._edit_exercise,
                   "water": self._edit_water, "sleep": self._edit_sleep,
                   "weight": self._edit_weight}.get(kind)
        if handler is None:
            return Result(False, "Unknown record type.")
        existing = self.get_record(kind, record_id)
        if existing is None:
            return Result(False, "That record does not exist.")
        return handler(record_id, form)

    def _edit_steps(self, record_id, form):
        """Validate and store an edited steps record."""
        date, err = v.parse_date(form.get("date", ""))
        if err:
            return Result(False, err, field_errors={"date": err})
        steps, err = v.parse_int(form.get("steps", ""), "Steps", *config.STEPS_RANGE)
        if err:
            return Result(False, err, field_errors={"steps": err})
        return self._store("steps", record_id,
                           lambda: self.health.update_steps(self.uid, record_id,
                                                            date, steps),
                           f"Steps for {date} updated.")

    def _edit_exercise(self, record_id, form):
        """Validate and store an edited exercise session (calories recalculated)."""
        date, err = v.parse_date(form.get("date", ""))
        if err:
            return Result(False, err, field_errors={"date": err})
        minutes, errors = self._session_fields(form)
        if errors:
            return Result(False, next(iter(errors.values())), field_errors=errors)
        kcal, problem = self._calories(form.get("type", ""), minutes,
                                       form.get("intensity", ""))
        if problem:
            return problem
        etype = self.health.get_exercise_type(form.get("type", ""))
        note = (form.get("note", "") or "").strip()[:config.NOTE_MAX]
        ok = self.health.update_exercise(self.uid, record_id, etype["type_id"], date,
                                         minutes, form.get("intensity", ""), note, kcal)
        message = f"Session updated. Estimated calories burned: {kcal} kcal (approximate)."
        return self._store_result(ok, message)

    def _session_fields(self, form):
        """Shared exercise validation: type, duration, intensity, note."""
        errors = {}
        if not self.health.get_exercise_type(form.get("type", "") or ""):
            errors["type"] = "Please choose an exercise type from the list."
        minutes, err = v.parse_int(form.get("minutes", ""), "Duration (minutes)",
                                   *config.EXERCISE_MINUTES_RANGE)
        if err:
            errors["minutes"] = err
        if form.get("intensity") not in config.INTENSITIES:
            errors["intensity"] = "Intensity must be Light, Moderate or Vigorous."
        return minutes, errors

    def _calories(self, type_name, minutes, intensity):
        """Re-estimate calories after an exercise edit (FR-16)."""
        weight = self.health.get_latest_weight(self.uid)
        if not weight:
            return None, Result(False, "Please complete your profile (weight) first "
                                "so calories can be estimated.",
                                data={"needs_profile": True})
        met = self.calc.get_met(self.health.get_exercise_type(type_name), intensity)
        return self.calc.estimate_calories(met, weight, minutes), None

    def _edit_water(self, record_id, form):
        """Validate and store an edited water entry."""
        date, err = v.parse_date(form.get("date", ""))
        if err:
            return Result(False, err, field_errors={"date": err})
        amount, err = v.parse_int(form.get("amount", ""), "Water amount (ml)",
                                  *config.WATER_ML_RANGE)
        if err:
            return Result(False, err, field_errors={"amount": err})
        return self._store("water", record_id,
                           lambda: self.health.update_water_entry(self.uid, record_id,
                                                                  date, amount),
                           f"Water entry for {date} updated.")

    def _edit_sleep(self, record_id, form):
        """Validate and store an edited sleep record (classification refreshed)."""
        date, err = v.parse_date(form.get("date", ""))
        if err:
            return Result(False, err, field_errors={"date": err})
        low, high = config.SLEEP_HOURS_RANGE
        hours, bed, wake, err = v.parse_sleep(form.get("mode", "hours"), form.get("bed_time", ""),
                                              form.get("wake_time", ""), form.get("hours", ""),
                                              self.calc, low, high)
        if err:
            key = "times" if form.get("mode") == "times" else "hours"
            return Result(False, err, field_errors={key: err})
        target = self.users.get_targets(self.uid, date)["sleep_hours"]
        status = self.calc.classify_sleep(hours, target)
        return self._store("sleep", record_id,
                           lambda: self.health.update_sleep(self.uid, record_id, date,
                                                            bed, wake, hours, status),
                           f"Sleep for {date} updated ({hours:g} hours, {status}).")

    def _edit_weight(self, record_id, form):
        """Validate and store an edited weight record (BMI refreshed)."""
        date, err = v.parse_date(form.get("date", ""))
        if err:
            return Result(False, err, field_errors={"date": err})
        weight, err = v.parse_float(form.get("weight", ""), "Weight (kg)",
                                    *config.WEIGHT_KG_RANGE)
        if err:
            return Result(False, err, field_errors={"weight": err})
        height = self.users.get_profile(self.uid)["height_cm"]
        bmi = category = None
        if height:
            bmi = self.calc.calculate_bmi(weight, height)
            category = self.calc.bmi_category(bmi)
        ok = self.health.update_weight(self.uid, record_id, date, weight, bmi, category)
        return self._store_result(ok, f"Weight for {date} updated."
                                  + (f" BMI: {bmi} ({category})." if bmi else ""))

    # deletion
    def delete(self, kind, record_id):
        """Delete one record after the view's confirmation prompt."""
        method = {"steps": "delete_steps", "exercise": "delete_exercise",
                  "water": "delete_water_entry", "sleep": "delete_sleep",
                  "weight": "delete_weight"}.get(kind)
        if method is None:
            return Result(False, "Unknown record type.")
        if not getattr(self.health, method)(self.uid, record_id):
            return Result(False, "That record does not exist.")
        return Result(True, f"{kind.capitalize()} record deleted.")

    # helpers
    def _store(self, kind, record_id, action, message):
        """Run an update, mapping a date clash to a friendly field error."""
        try:
            if not action():
                return Result(False, "That record does not exist.")
        except DuplicateKeyError:
            err = "A record already exists for that date. Change the date first."
            return Result(False, err, field_errors={"date": err})
        return Result(True, message)

    def _store_result(self, ok, message):
        """Wrap a boolean repository result into a Result."""
        if not ok:
            return Result(False, "That record does not exist.")
        return Result(True, message)
