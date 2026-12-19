"""InsightController: home summary and daily targets (Phase 4 subset).

Phase 4 covers FR-10 (customizable daily targets) and a simple 'today at a
glance' summary used by the Home screen. The full dashboard with the wellness
score, goals, streaks and challenge (FR-11 to FR-15) is scheduled for the
final phase. No SQL and no Flask here.
"""
import config
from controllers import validation as v
from controllers.result import Result


class InsightController:
    """Coordinates the home summary and daily targets (FR-10)."""
    def __init__(self, session, user_model, health_model, calc_service, db):
        self.session = session
        self.users = user_model
        self.health = health_model
        self.calc = calc_service
        self.db = db

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    # home summary
    def get_day_summary(self, date_text=None):
        """Get day summary."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err)
        t = self.users.get_targets(self.uid, date)
        pct = self.calc.progress_percent
        steps = self.health.get_steps(self.uid, date) or 0
        minutes = self.health.get_daily_active_minutes(self.uid, date)
        water = self.health.get_daily_water_total(self.uid, date)
        sleep = self.health.get_sleep(self.uid, date)
        latest = self.health.get_latest_weight_record(self.uid)
        return Result(True, data={
            "date": date,
            "steps": {"current": steps, "target": t["steps"], "percent": pct(steps, t["steps"])},
            "active_minutes": {"current": minutes, "target": t["active_minutes"],
                               "percent": pct(minutes, t["active_minutes"])},
            "calories": self.health.get_daily_calories(self.uid, date),
            "water": {"current": water, "target": t["water_ml"], "percent": pct(water, t["water_ml"])},
            "sleep": {"current": sleep["total_hours"] if sleep else 0, "target": t["sleep_hours"],
                      "percent": pct(sleep["total_hours"], t["sleep_hours"]) if sleep else 0,
                      "status": sleep["status"] if sleep else None},
            "weight": latest,
        })

    # FR-10 targets
    def get_targets(self):
        """Get targets."""
        return self.users.get_targets(self.uid)

    def save_targets(self, steps_text, minutes_text, water_text, sleep_text):
        """Check the four targets and save them from today on."""
        limits = config.TARGET_LIMITS
        steps, err1 = v.parse_int(steps_text, "Daily steps target", *limits["steps"])
        minutes, err2 = v.parse_int(minutes_text, "Daily active minutes target", *limits["active_minutes"])
        water, err3 = v.parse_int(water_text, "Daily water target (ml)", *limits["water_ml"])
        sleep, err4 = v.parse_float(sleep_text, "Daily sleep target (hours)", *limits["sleep_hours"])
        errors = {}
        for key, err in (("steps", err1), ("active_minutes", err2), ("water_ml", err3), ("sleep_hours", err4)):
            if err:
                errors[key] = err
        if errors:
            return Result(False, list(errors.values())[0], field_errors=errors)
        self.users.save_targets(self.uid, steps, minutes, water, sleep, v.today_str())
        return Result(True, "Targets saved. They apply from today; earlier days keep their "
                      "original targets.", data=self.get_targets())

    def reset_targets(self):
        """Reset targets."""
        self.users.reset_targets(self.uid, v.today_str())
        return Result(True, "Targets reset to defaults.", data=self.get_targets())
