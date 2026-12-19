"""Home routes: the daily summary dashboard (FR-13) and targets (FR-10).

The dashboard is the main screen after login: metric cards for the chosen
date, wellness score, active goals, streak, the daily challenge with
suggestions and quick actions. Records are re-read on every visit, so the
widgets always reflect the latest save.
"""
from datetime import date, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import config
from controllers import validation as v
from views.common import login_required, number, show_status

bp = Blueprint("home", __name__)

TARGET_FIELDS = (("steps", "Daily steps"), ("active_minutes", "Active minutes"),
                 ("water_ml", "Water (ml)"), ("sleep_hours", "Sleep (hours)"))


def _dashboard_date():
    """Selected date from the address bar, clamped to today (default today)."""
    day, err = v.parse_date(request.args.get("date", ""))
    if err or not day:
        day = v.today_str()
    return date.fromisoformat(day)


# FR-13: Daily Summary Dashboard
@bp.route("/", endpoint="dashboard")
@login_required
def dashboard():
    """The daily summary dashboard (FR-13)."""
    day_of_month = _dashboard_date()
    summary = g.insight.get_day_summary(day_of_month.isoformat())
    if not summary.ok:
        flash(summary.message, "error")
        summary = g.insight.get_day_summary()
        day_of_month = date.fromisoformat(summary.data["date"])
    today = date.today()
    return render_template(
        "insight/dashboard.html",
        day=summary.data,
        wellness=g.insight.wellness_of(summary.data),
        goals=g.goal.active_goals(),
        streaks=g.progress.streak_report(),
        challenge=g.challenge.card(),
        date=day_of_month,
        prev_date=(day_of_month - timedelta(days=1)).isoformat(),
        next_date=(min(day_of_month + timedelta(days=1), today)).isoformat(),
        next_disabled=day_of_month >= today,
        today=today.isoformat(),
        criterion_label=config.STREAK_CRITERION_LABELS.get(_criterion(), _criterion()))


def _criterion():
    """The user's chosen streak criterion label (FR-18)."""
    profile = g.auth.get_profile()
    return profile["streak_criterion"] or "default"


@bp.route("/targets", methods=["GET", "POST"], endpoint="targets")
@login_required
def targets():
    """View and save the four daily targets (FR-10)."""
    result = None
    if request.method == "POST":
        result = g.insight.save_targets(*(request.form.get(name, "")
                                          for name, _ in TARGET_FIELDS))
        if result.ok:
            show_status(result)
            return redirect(url_for("home.targets"))
    if result is None:
        saved = g.insight.get_targets()
        values = {name: number(saved[name]) for name, _ in TARGET_FIELDS}
    else:
        values = request.form
    return render_template("insight/targets.html", fields=TARGET_FIELDS,
                           values=values, limits=config.TARGET_LIMITS, result=result)


@bp.route("/targets/reset", methods=["POST"], endpoint="reset_targets")
@login_required
def reset_targets():
    """Put the default targets back (FR-10)."""
    show_status(g.insight.reset_targets())
    return redirect(url_for("home.targets"))
