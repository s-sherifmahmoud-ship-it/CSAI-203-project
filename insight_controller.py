"""InsightController: dashboard, targets, goals, reports and charts.

Covers FR-10 (targets), FR-11 (goals), FR-12 and FR-13 (wellness score and
dashboard), FR-14 (reports) and FR-15 (charts). No SQL and no Flask here.
"""
from datetime import timedelta

import config
from controllers import validation as v
from controllers.result import Result


class InsightController:
    """Coordinates the dashboard, daily targets, goals, reports and charts."""

    def __init__(self, session, user_model, health_model, calc_service, db,
                 engagement_model=None, engagement=None, reports=None):
        self.session = session
        self.users = user_model
        self.health = health_model
        self.calc = calc_service
        self.db = db
        self.engagement_model = engagement_model
        self.engagement = engagement
        self.reports = reports

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    # today at a glance (used by the logging pages)
    def get_day_summary(self, date_text=None):
        """Totals and percentages of one day against that day's targets."""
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

    # FR-12 and FR-13
    def wellness_for(self, day):
        """Wellness score and its four-line breakdown for a day summary."""
        return self.calc.wellness_score(day["steps"]["percent"], day["active_minutes"]["percent"],
                                        day["water"]["percent"], day["sleep"]["percent"])

    def get_dashboard(self, date_text=None):
        """Everything the dashboard shows for one date (default today)."""
        date, err = v.parse_date(date_text)
        if err:
            return Result(False, err)
        today = v.today_str()
        notices = self.engagement.refresh_goals(today) if self.engagement else []
        day = self.get_day_summary(date).data
        data = {"day": day, "wellness": self.wellness_for(day), "is_today": date == today,
                "previous_date": (self.calc.to_date(date) - timedelta(days=1)).isoformat(),
                "next_date": None if date == today
                else (self.calc.to_date(date) + timedelta(days=1)).isoformat(),
                "goals": [g for g in self.goal_views(today) if g["status"] == "Active"],
                "notices": notices}
        if self.engagement:
            data["streaks"] = self.engagement.get_streaks().data
            if date == today:
                data["challenge"] = self.engagement.get_challenge(today).data
        return Result(True, data=data)

    # FR-10 targets
    def get_targets(self):
        """Targets in force today."""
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
        """Put the default targets back."""
        self.users.reset_targets(self.uid, v.today_str())
        return Result(True, "Targets reset to defaults.", data=self.get_targets())

    # FR-11 goals
    def goal_views(self, today=None):
        """Goals with a label, unit and the days left, newest first."""
        today = today or v.today_str()
        views = []
        for goal in self.engagement_model.list_goals(self.uid):
            label, unit, _ = config.GOAL_TYPES[goal["goal_type"]]
            views.append({**goal, "label": label, "unit": unit,
                          "remaining_days": self.calc.days_remaining(goal["deadline"], today)})
        return views

    def list_goals(self):
        """All goals after a fresh progress calculation."""
        notices = self.engagement.refresh_goals()
        return Result(True, data={"goals": self.goal_views(), "notices": notices})

    def get_goal(self, goal_id):
        """One goal with its label, or None."""
        goal = self.engagement_model.get_goal(self.uid, goal_id)
        if goal is None:
            return None
        label, unit, _ = config.GOAL_TYPES[goal["goal_type"]]
        return {**goal, "label": label, "unit": unit}

    def _check_goal(self, goal_type, target_text, deadline_text):
        """(target, deadline, errors) for the goal form."""
        errors = {}
        label, unit, (low, high) = config.GOAL_TYPES[goal_type]
        target, err = v.parse_float(target_text, f"Target ({unit})", low, high)
        if err:
            errors["target"] = err
        deadline, err = v.parse_date(deadline_text, allow_future=True)
        today = v.today_str()
        if err or not (deadline_text or "").strip():
            errors["deadline"] = err or "Deadline is required (YYYY-MM-DD)."
        elif deadline <= today:
            errors["deadline"] = "Deadline must be in the future."
        elif deadline > (self.calc.to_date(today) + timedelta(days=config.GOAL_DEADLINE_MAX_DAYS)).isoformat():
            errors["deadline"] = "Deadline must be within 10 years."
        return target, deadline, errors

    def _start_value(self, goal_type):
        """Baseline stored with a new goal (starting weight or steps logged so far)."""
        if goal_type == "weight":
            return self.health.get_latest_weight(self.uid)
        if goal_type == "total_steps":
            return self.health.get_total_steps(self.uid)
        return 0

    def create_goal(self, goal_type, target_text, deadline_text):
        """Validate and store a new goal."""
        if goal_type not in config.GOAL_TYPES:
            return Result(False, "Please choose a goal type from the list.",
                          field_errors={"goal_type": "Please choose a goal type from the list."})
        target, deadline, errors = self._check_goal(goal_type, target_text, deadline_text)
        start = self._start_value(goal_type)
        if goal_type == "weight" and not errors:
            if not start:
                errors["target"] = "Log your weight first so the goal has a starting point."
            elif target == start:
                errors["target"] = "The target weight must differ from your current weight."
        if errors:
            return Result(False, "Please correct the highlighted fields.", field_errors=errors)
        goal = {"goal_type": goal_type, "target_value": target, "start_value": start,
                "deadline": deadline, "status": "Active"}
        current = self.engagement.goal_progress_value(goal, v.today_str())
        percent = self.calc.goal_percent(goal_type, current, target, start)
        status = self.calc.goal_status("Active", percent, deadline, v.today_str())
        self.engagement_model.create_goal(self.uid, goal_type, target, start, deadline, percent, status)
        notices = self.engagement.after_record_change()
        return Result(True, "Goal created.", data={"notices": notices})

    def update_goal(self, goal_id, target_text, deadline_text):
        """Change the target and deadline of a goal; progress and status are recalculated."""
        goal = self.engagement_model.get_goal(self.uid, goal_id)
        if goal is None:
            return Result(False, "That goal was not found.")
        target, deadline, errors = self._check_goal(goal["goal_type"], target_text, deadline_text)
        if goal["goal_type"] == "weight" and not errors and target == goal["start_value"]:
            errors["target"] = "The target weight must differ from the starting weight."
        if errors:
            return Result(False, "Please correct the highlighted fields.", field_errors=errors)
        changed = {**goal, "target_value": target, "deadline": deadline, "status": "Active"}
        current = self.engagement.goal_progress_value(changed, v.today_str())
        percent = self.calc.goal_percent(goal["goal_type"], current, target, goal["start_value"])
        status = self.calc.goal_status("Active", percent, deadline, v.today_str())
        self.engagement_model.update_goal(self.uid, goal_id, target, deadline, percent, status)
        notices = self.engagement.after_record_change()
        return Result(True, "Goal saved.", data={"notices": notices})

    def delete_goal(self, goal_id):
        """Delete a goal."""
        if self.engagement_model.get_goal(self.uid, goal_id) is None:
            return Result(False, "That goal was not found.")
        self.engagement_model.delete_goal(self.uid, goal_id)
        return Result(True, "Goal deleted.")

    # FR-14 reports
    def _rows(self, start, end):
        series = self.health.get_daily_series(self.uid, start, end)
        return self.calc.day_rows(start, end, series, self.users.list_targets(self.uid))

    def build_report(self, kind, anchor_text):
        """Weekly or monthly report with a comparison to the previous period."""
        if kind not in config.REPORT_PERIODS:
            return Result(False, "Choose Weekly or Monthly.")
        anchor, err = v.parse_date(anchor_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        today = v.today_str()
        start, end = self.reports.period_bounds(kind, anchor)
        rows = self._rows(start, min(end, today))
        prev_start, prev_end = self.reports.previous_bounds(kind, start)
        report = self.reports.build_report(kind, start, end, rows, self._rows(prev_start, prev_end))
        return Result(True, data={"report": report, "anchor": anchor})

    def report_text(self, kind, anchor_text):
        """The report as plain text plus a file name for 'Save as Text File'."""
        result = self.build_report(kind, anchor_text)
        if not result.ok:
            return result
        report = result.data["report"]
        return Result(True, data={"text": self.reports.report_to_text(report),
                                  "filename": f"shft_{kind}_report_{report['start']}.txt"})

    # FR-15 charts
    def build_chart(self, metric, days_text):
        """PNG chart of one metric over the last 7, 30 or 90 days."""
        if metric not in config.CHART_METRICS:
            return Result(False, "Choose a metric from the list.")
        days, err = v.parse_int(days_text, "Range (days)", min(config.CHART_RANGES), max(config.CHART_RANGES))
        if err or days not in config.CHART_RANGES:
            return Result(False, "Range must be 7, 30 or 90 days.")
        today = v.today_str()
        start = (self.calc.to_date(today) - timedelta(days=days - 1)).isoformat()
        png, message = self.reports.make_chart(metric, days, self._rows(start, today))
        if png is None:
            return Result(False, message)
        return Result(True, data={"png": png, "filename": f"shft_{metric}_{days}days.png"})
