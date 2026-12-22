"""HistoryController: list, search, edit and delete past records (FR-16).

Edits use the same field rules as new records (controllers/record_rules.py).
After an edit or delete the dashboard values, goals, streaks and challenge are
recalculated through the EngagementController; earned badges are kept.
No SQL and no Flask here (MVC boundary rules).
"""
import config
from controllers import record_rules as rules
from controllers import validation as v
from controllers.result import Result
from db_manager import DuplicateKeyError


class HistoryController:
    """History table with filters, edit and delete."""

    def __init__(self, session, user_model, health_model, calc_service, db, engagement=None):
        self.session = session
        self.users = user_model
        self.health = health_model
        self.calc = calc_service
        self.db = db
        self.engagement = engagement

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    # list
    @staticmethod
    def describe(kind, row):
        """Short text for the table: a summary and a detail line."""
        if kind == "steps":
            return f"{row['step_count']:,} steps", ""
        if kind == "exercise":
            detail = f"{row['calories_burned']} kcal" + (f". {row['note']}" if row["note"] else "")
            return f"{row['type_name']}, {row['duration_minutes']} min, {row['intensity']}", detail
        if kind == "water":
            return f"{row['amount_ml']:,} ml", f"logged at {str(row['timestamp'])[11:16]}"
        if kind == "sleep":
            times = f"{row['bed_time']} to {row['wake_time']}. " if row["bed_time"] else ""
            return f"{row['total_hours']:g} hours", f"{times}{row['status']}"
        bmi = f"BMI {row['bmi']:g} ({row['bmi_category']})" if row["bmi"] else "no BMI (height missing)"
        return f"{row['weight_kg']:g} kg", bmi

    def list_history(self, kind="all", start_text="", end_text="", search="", order="newest"):
        """Records between two dates, filtered by type, optionally searched by exercise type."""
        if kind != "all" and kind not in config.HISTORY_KINDS:
            return Result(False, "Choose a record type from the list.")
        start, end, errors = self._range(start_text, end_text)
        if errors:
            return Result(False, rules.first_message(errors), field_errors=errors)
        search = (search or "").strip()
        kinds = list(config.HISTORY_KINDS) if kind == "all" else [kind]
        if search:  # the search box looks through exercise sessions only
            kinds = [k for k in kinds if k == "exercise"]
        newest = order != "oldest"
        rows = []
        for one in kinds:
            for row in self.health.list_history(one, self.uid, start, end, search, newest,
                                                config.HISTORY_ROW_LIMIT):
                summary, detail = self.describe(one, row)
                rows.append({"kind": one, "kind_label": config.HISTORY_KINDS[one], "id": row["id"],
                             "date": row["date"], "summary": summary, "detail": detail})
        rows.sort(key=lambda r: (r["date"], r["id"]), reverse=newest)
        return Result(True, data={"rows": rows[:config.HISTORY_ROW_LIMIT], "start": start_text,
                                  "end": end_text, "kind": kind, "search": search, "order": order,
                                  "truncated": len(rows) > config.HISTORY_ROW_LIMIT})

    @staticmethod
    def _range(start_text, end_text):
        errors = {}
        start, end = config.EARLIEST_DATE, v.today_str()
        if (start_text or "").strip():
            start, err = v.parse_date(start_text)
            if err:
                errors["start"] = "From date: " + err
        if (end_text or "").strip():
            end, err = v.parse_date(end_text)
            if err:
                errors["end"] = "To date: " + err
        if not errors and start > end:
            errors["end"] = "The 'to' date must not be before the 'from' date."
        return start, end, errors

    # one record
    def get_record(self, kind, record_id):
        """The record to edit or delete (None when it is not this user's)."""
        if kind not in config.HISTORY_KINDS:
            return None
        row = self.health.get_record(kind, self.uid, record_id)
        if row is None:
            return None
        summary, detail = self.describe(kind, row)
        return {**row, "kind": kind, "kind_label": config.HISTORY_KINDS[kind],
                "summary": summary, "detail": detail}

    def exercise_type_names(self):
        """Names for the exercise type drop-down of the edit form."""
        return [t["name"] for t in self.health.list_exercise_types()]

    # edit
    def update_record(self, kind, record_id, form):
        """Validate an edit like a new record, save it and refresh dependent values."""
        if self.get_record(kind, record_id) is None:
            return Result(False, "That record was not found.")
        values, errors = self._check(kind, form)
        if errors:
            return Result(False, rules.first_message(errors), field_errors=errors)
        try:
            with self.db.transaction():
                self._save(kind, record_id, values)
        except DuplicateKeyError:
            err = "Another record already exists for that date."
            return Result(False, err, field_errors={"date": err})
        except LookupError as problem:
            return Result(False, str(problem), data={"needs_profile": True})
        notices = self.engagement.after_record_change(values["date"]) if self.engagement else []
        return Result(True, "Record saved.", data={"notices": notices})

    def _check(self, kind, form):
        get = lambda name: form.get(name, "")
        if kind == "steps":
            return rules.check_steps(get("date"), get("steps"))
        if kind == "exercise":
            return rules.check_exercise(get("date"), get("type"), get("minutes"), get("intensity"),
                                        get("note"), self.exercise_type_names())
        if kind == "water":
            return rules.check_water(get("date"), get("amount"))
        if kind == "sleep":
            return rules.check_sleep(get("date"), get("mode") or "hours", get("bed_time"),
                                     get("wake_time"), get("hours"), self.calc)
        return rules.check_weight(get("date"), get("weight"))

    def _save(self, kind, record_id, values):
        uid, date = self.uid, values["date"]
        if kind == "steps":
            self.health.update_steps(uid, record_id, date, values["steps"])
        elif kind == "exercise":
            self._save_exercise(record_id, values)
        elif kind == "water":
            self.health.update_water(uid, record_id, date, values["amount"])
        elif kind == "sleep":
            target = self.users.get_targets(uid, date)["sleep_hours"]
            status = self.calc.classify_sleep(values["hours"], target)
            self.health.update_sleep(uid, record_id, date, values["bed_time"], values["wake_time"],
                                     values["hours"], status)
        else:
            height = self.users.get_profile(uid)["height_cm"]
            bmi = self.calc.calculate_bmi(values["weight"], height) if height else None
            category = self.calc.bmi_category(bmi) if bmi else None
            self.health.update_weight(uid, record_id, date, values["weight"], bmi, category)

    def _save_exercise(self, record_id, values):
        """Calories are recalculated with the latest weight when a session changes."""
        weight = self.health.get_latest_weight(self.uid)
        if not weight:
            raise LookupError("Please complete your profile (weight) first so calories can be estimated.")
        etype = self.health.get_exercise_type(values["type"])
        met = self.calc.get_met(etype, values["intensity"])
        kcal = self.calc.estimate_calories(met, weight, values["minutes"])
        self.health.update_exercise(self.uid, record_id, etype["type_id"], values["date"],
                                    values["minutes"], values["intensity"], values["note"], kcal)

    # delete
    def delete_record(self, kind, record_id):
        """Delete one record (the view asks for confirmation first)."""
        row = self.get_record(kind, record_id)
        if row is None:
            return Result(False, "That record was not found.")
        self.health.delete_record(kind, self.uid, record_id)
        notices = self.engagement.after_record_change(row["date"]) if self.engagement else []
        return Result(True, "Record deleted.", data={"notices": notices})
