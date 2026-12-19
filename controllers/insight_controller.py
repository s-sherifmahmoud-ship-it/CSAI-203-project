"""InsightController: day summary, wellness score and daily targets.

Covers FR-10 (customizable daily targets), the day summary used by the
logging screens, and FR-12 (Daily Wellness Score). The dashboard itself
(FR-13) is assembled by its route from this controller plus the goal,
progress and challenge controllers. No SQL and no Flask here.
"""
import config
from controllers import validation as v
from controllers.result import Result
from services.wellness import wellness_score


class InsightController:
    """Coordinates the home summary and daily targets (FR-10)."""
    def __init__(self, session, repos, calc, db):
        """Wire the shared collaborators for the summary screens."""
        self.session = session
        self.repos = repos
        self.users = repos.users
        self.health = repos.health
        self.calc = calc
        self.db = db

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    # home summary
    # FR-10: Customizable Daily Targets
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

    # FR-12 wellness score
    @staticmethod
    def wellness_of(summary):
        """Wellness result computed from an existing day summary."""
        return wellness_score(
            summary["steps"]["current"], summary["active_minutes"]["current"],
            summary["water"]["current"], summary["sleep"]["current"],
            {"steps": summary["steps"]["target"],
             "active_minutes": summary["active_minutes"]["target"],
             "water_ml": summary["water"]["target"],
             "sleep_hours": summary["sleep"]["target"]})

    def get_wellness(self, date_text=None):
        """Daily wellness score (0-100) with label, breakdown and disclaimer."""
        day = self.get_day_summary(date_text)
        if not day.ok:
            return day
        return Result(True, data=self.wellness_of(day.data))

    # FR-10 targets
    def get_targets(self):
        """Get targets."""
        return self.users.get_targets(self.uid)

    # FR-10: Customizable Daily Targets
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
