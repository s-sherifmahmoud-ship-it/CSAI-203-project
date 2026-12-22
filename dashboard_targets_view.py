"""DashboardTargetsView: the dashboard (FR-12, FR-13) and My targets (FR-10).

The dashboard shows one day: metric cards, wellness score, weight and BMI,
active goals, streaks and the daily challenge. The HTML is in views/insight/.
"""
from flask import flash, g, redirect, render_template, request, url_for

import config
from views.common import flash_notices, login_required, number, show_status

TARGET_FIELDS = (("steps", "Daily steps"), ("active_minutes", "Active minutes"),
                 ("water_ml", "Water (ml)"), ("sleep_hours", "Sleep (hours)"))


class DashboardTargetsView:
    """Home page and targets page."""

    def __init__(self, app):
        app.add_url_rule("/", "dashboard", login_required(self.home))
        app.add_url_rule("/targets", "targets", login_required(self.targets),
                         methods=["GET", "POST"])
        app.add_url_rule("/targets/reset", "reset_targets", login_required(self.reset),
                         methods=["POST"])

    def home(self):
        """Dashboard for the chosen date (today unless ?date= is given)."""
        result = g.insight.get_dashboard(request.args.get("date"))
        if not result.ok:
            flash(result.message, "error")
            result = g.insight.get_dashboard()
        flash_notices(result.data)
        return render_template("insight/dashboard.html", **result.data)

    def targets(self):
        """View and save the four daily targets."""
        result = None
        if request.method == "POST":
            result = g.insight.save_targets(*(request.form.get(name, "")
                                              for name, _ in TARGET_FIELDS))
            if result.ok:
                show_status(result)
                return redirect(url_for("targets"))
        if result is None:
            saved = g.insight.get_targets()
            values = {name: number(saved[name]) for name, _ in TARGET_FIELDS}
        else:
            values = request.form
        return render_template("insight/targets.html", fields=TARGET_FIELDS, values=values,
                               limits=config.TARGET_LIMITS, result=result)

    def reset(self):
        """Put the default targets back."""
        show_status(g.insight.reset_targets())
        return redirect(url_for("targets"))
