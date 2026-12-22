"""InsightsEngagementView: goals, history, reminders, streaks, badges, reports, charts.

View layer: no SQL, no models; every action goes through a controller
(InsightController, HistoryController or EngagementController). The HTML is in
views/engagement/ and views/insight/. Covers FR-11, FR-14 to FR-20.
"""
import base64
from datetime import datetime
from functools import wraps

from flask import Response, abort, g, jsonify, redirect, render_template, request, session, url_for

import config
from controllers import validation as v
from views.common import flash_notices, login_required, number, show_status


def api_login_required(view):
    """Like login_required, but answers a script with 401 instead of a redirect."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        """Answer 401 JSON unless somebody is logged in."""
        if not g.session.is_logged_in:
            return jsonify(error="login required"), 401
        return view(*args, **kwargs)
    return wrapped


class InsightsEngagementView:
    """Pages that show progress and keep the user engaged."""

    def __init__(self, app):
        app.jinja_env.globals.update(goal_types=config.GOAL_TYPES, weekdays=config.WEEKDAYS,
                                     reminder_categories=config.REMINDER_CATEGORIES,
                                     poll_seconds=config.REMINDER_POLL_SECONDS)
        both = ["GET", "POST"]
        rules = (
            ("/goals", "goals", self.goals, both),
            ("/goals/<int:goal_id>/edit", "goal_edit", self.goal_edit, both),
            ("/goals/<int:goal_id>/delete", "goal_delete", self.goal_delete, both),
            ("/history", "history", self.history, ["GET"]),
            ("/history/<kind>/<int:record_id>/edit", "history_edit", self.history_edit, both),
            ("/history/<kind>/<int:record_id>/delete", "history_delete", self.history_delete, both),
            ("/reminders", "reminders", self.reminders, both),
            ("/reminders/<int:reminder_id>/edit", "reminder_edit", self.reminder_edit, both),
            ("/reminders/<int:reminder_id>/toggle", "reminder_toggle", self.reminder_toggle, ["POST"]),
            ("/reminders/<int:reminder_id>/delete", "reminder_delete", self.reminder_delete, both),
            ("/reminders/<int:reminder_id>/respond", "reminder_respond", self.reminder_respond, ["POST"]),
            ("/streaks", "streaks", self.streaks, both),
            ("/badges", "badges", self.badges, ["GET"]),
            ("/reports", "reports", self.reports, ["GET"]),
            ("/reports/download", "report_download", self.report_download, ["GET"]),
            ("/charts", "charts", self.charts, ["GET"]),
            ("/charts/download", "chart_download", self.chart_download, ["GET"]),
            ("/challenge/<action>", "challenge", self.challenge, ["POST"]),
        )
        for rule, name, handler, methods in rules:
            app.add_url_rule(rule, name, login_required(handler), methods=methods)
        app.add_url_rule("/api/reminders/due", "reminders_due", api_login_required(self.reminders_due))

    # FR-11 goals
    def goals(self):
        """Goal list with progress, plus the New goal form."""
        result = None
        if request.method == "POST":
            result = g.insight.create_goal(request.form.get("goal_type", ""),
                                           request.form.get("target", ""), request.form.get("deadline", ""))
            if result.ok:
                show_status(result)
                return redirect(url_for("goals"))
        listing = g.insight.list_goals()
        flash_notices(listing.data)
        return render_template("engagement/goals.html", goals=listing.data["goals"], result=result,
                               form=request.form if result else {})

    def goal_edit(self, goal_id):
        """Change the target and deadline of a goal."""
        goal = g.insight.get_goal(goal_id) or abort(404)
        result = None
        if request.method == "POST":
            result = g.insight.update_goal(goal_id, request.form.get("target", ""),
                                           request.form.get("deadline", ""))
            if result.ok:
                show_status(result)
                return redirect(url_for("goals"))
        values = request.form if result else {"target": number(goal["target_value"]),
                                              "deadline": goal["deadline"]}
        return render_template("engagement/goal_edit.html", goal=goal, values=values, result=result)

    def goal_delete(self, goal_id):
        """Ask first, then delete."""
        goal = g.insight.get_goal(goal_id) or abort(404)
        if request.method == "POST":
            show_status(g.insight.delete_goal(goal_id))
            return redirect(url_for("goals"))
        return render_template("engagement/confirm_delete.html", what=f"the goal \"{goal['label']}\"",
                               back=url_for("goals"))

    # FR-16 history
    def history(self):
        """Filter, search and sort the records; Edit and Delete links per row."""
        args = request.args
        result = g.history.list_history(args.get("kind", "all"), args.get("start", ""),
                                        args.get("end", ""), args.get("q", ""), args.get("order", "newest"))
        return render_template("engagement/history.html", result=result, args=args,
                               kinds=config.HISTORY_KINDS, rows=result.data.get("rows", []))

    @staticmethod
    def _edit_values(kind, record):
        """Form values for the edit page, taken from the stored record."""
        values = {"date": record["date"]}
        if kind == "steps":
            values["steps"] = record["step_count"]
        elif kind == "exercise":
            values.update(type=record["type_name"], minutes=record["duration_minutes"],
                          intensity=record["intensity"], note=record["note"] or "")
        elif kind == "water":
            values["amount"] = record["amount_ml"]
        elif kind == "sleep":
            values.update(mode="times" if record["bed_time"] else "hours", hours=number(record["total_hours"]),
                          bed_time=record["bed_time"] or "", wake_time=record["wake_time"] or "")
        else:
            values["weight"] = number(record["weight_kg"])
        return values

    def history_edit(self, kind, record_id):
        """Edit one record with the same rules as when it was created."""
        record = g.history.get_record(kind, record_id) or abort(404)
        result = None
        if request.method == "POST":
            result = g.history.update_record(kind, record_id, request.form)
            if result.ok:
                show_status(result)
                return redirect(url_for("history"))
        values = request.form if result else self._edit_values(kind, record)
        return render_template("engagement/history_edit.html", record=record, kind=kind, values=values,
                               result=result, types=g.history.exercise_type_names(),
                               intensities=config.INTENSITIES)

    def history_delete(self, kind, record_id):
        """Delete after a confirmation page; Cancel changes nothing."""
        record = g.history.get_record(kind, record_id) or abort(404)
        if request.method == "POST":
            show_status(g.history.delete_record(kind, record_id))
            return redirect(url_for("history"))
        what = f"the {record['kind_label'].lower()} record from {record['date']} ({record['summary']})"
        return render_template("engagement/confirm_delete.html", what=what, back=url_for("history"))

    # FR-17 reminders
    @staticmethod
    def _login_time():
        """When this login started (reminders before that count as missed)."""
        try:
            return datetime.fromisoformat(session.get("login_at", ""))
        except ValueError:
            return datetime.now()

    def reminders(self):
        """Reminder list, the Missed list and the New reminder form."""
        result = None
        if request.method == "POST":
            result = g.engagement.save_reminder(
                request.form.get("title", ""), request.form.get("time", ""),
                request.form.get("repeat", ""), request.form.getlist("days"),
                request.form.get("category", ""))
            if result.ok:
                show_status(result)
                return redirect(url_for("reminders"))
        return render_template("engagement/reminders.html", reminders=g.engagement.list_reminders(),
                               missed=g.engagement.missed_reminders(self._login_time()),
                               result=result, form=request.form if result else {}, days=request.form.getlist("days"))

    def reminder_edit(self, reminder_id):
        """Change a reminder."""
        reminder = g.engagement.get_reminder(reminder_id) or abort(404)
        result = None
        if request.method == "POST":
            result = g.engagement.save_reminder(
                request.form.get("title", ""), request.form.get("time", ""),
                request.form.get("repeat", ""), request.form.getlist("days"),
                request.form.get("category", ""), reminder_id)
            if result.ok:
                show_status(result)
                return redirect(url_for("reminders"))
        if result:
            form, days = request.form, request.form.getlist("days")
        else:
            every_day = reminder["repeat_days"] == "Daily"
            form = {"title": reminder["title"], "time": reminder["time_of_day"],
                    "category": reminder["category"], "repeat": "daily" if every_day else "days"}
            days = [] if every_day else reminder["repeat_days"].split(",")
        return render_template("engagement/reminder_edit.html", reminder=reminder, form=form,
                               days=days, result=result)

    def reminder_toggle(self, reminder_id):
        """Enable or disable a reminder."""
        show_status(g.engagement.set_reminder_enabled(reminder_id, request.form.get("enabled") == "yes"))
        return redirect(url_for("reminders"))

    def reminder_delete(self, reminder_id):
        """Ask first, then delete."""
        reminder = g.engagement.get_reminder(reminder_id) or abort(404)
        if request.method == "POST":
            show_status(g.engagement.delete_reminder(reminder_id))
            return redirect(url_for("reminders"))
        return render_template("engagement/confirm_delete.html",
                               what=f"the reminder \"{reminder['title']}\"", back=url_for("reminders"))

    def reminder_respond(self, reminder_id):
        """Done or Snooze 10 minutes (from the popup or the Missed list)."""
        result = g.engagement.respond_to_reminder(reminder_id, request.form.get("action", ""))
        if request.headers.get("X-Requested-With") == "fetch":
            return jsonify(ok=result.ok, message=result.message)
        show_status(result)
        return redirect(url_for("reminders"))

    def reminders_due(self):
        """JSON list of reminders to pop up now (asked every 30 seconds by the page)."""
        due = g.engagement.due_reminders(datetime.now(), self._login_time())
        return jsonify([{"id": r["reminder_id"], "title": r["title"], "category": r["category"],
                         "time": r["time_of_day"]} for r in due])

    # FR-18 streaks and FR-19 badges
    def streaks(self):
        """Current and longest streaks, the milestones and the streak rule."""
        if request.method == "POST":
            show_status(g.engagement.set_streak_criterion(request.form.get("criterion", "")))
            return redirect(url_for("streaks"))
        return render_template("engagement/streaks.html", data=g.engagement.get_streaks().data)

    def badges(self):
        """Gallery of earned and locked badges."""
        return render_template("engagement/badges.html", **g.engagement.get_badges().data)

    # FR-14 reports
    def reports(self):
        """Weekly or monthly report with a comparison to the previous period."""
        kind, anchor = request.args.get("kind", "weekly"), request.args.get("date", "")
        result = g.insight.build_report(kind, anchor)
        return render_template("insight/reports.html", result=result, kind=kind,
                               anchor=result.data.get("anchor", anchor),
                               report=result.data.get("report"))

    def report_download(self):
        """The same report as a text file."""
        result = g.insight.report_text(request.args.get("kind", "weekly"), request.args.get("date", ""))
        if not result.ok:
            abort(400)
        return Response(result.data["text"], mimetype="text/plain", headers={
            "Content-Disposition": f"attachment; filename={result.data['filename']}"})

    # FR-15 charts
    def charts(self):
        """Pick a metric and a range; the chart is drawn into the page."""
        metric, days = request.args.get("metric", "steps"), request.args.get("days", "7")
        result = g.insight.build_chart(metric, days)
        picture = base64.b64encode(result.data["png"]).decode() if result.ok else None
        return render_template("insight/charts.html", result=result, picture=picture,
                               metric=metric, days=days, metrics=config.CHART_METRICS,
                               ranges=config.CHART_RANGES)

    def chart_download(self):
        """The chart as a PNG file."""
        result = g.insight.build_chart(request.args.get("metric", ""), request.args.get("days", ""))
        if not result.ok:
            abort(400)
        return Response(result.data["png"], mimetype="image/png", headers={
            "Content-Disposition": f"attachment; filename={result.data['filename']}"})

    # FR-20 daily challenge
    def challenge(self, action):
        """Accept or skip today's challenge."""
        show_status(g.engagement.respond_to_challenge(action))
        return redirect(url_for("dashboard"))
