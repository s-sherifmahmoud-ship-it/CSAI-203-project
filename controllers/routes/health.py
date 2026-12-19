"""Health logging routes: steps, exercise, water, sleep, weight, calories.

Thin HTTP layer over HealthController (FR-04 to FR-09). After a successful
save the ProgressController recomputes goals, streaks, badges and the
challenge (FR-11, FR-18, FR-19, FR-20) and its notices are flashed.
"""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import config
from controllers import validation as v
from views.common import login_required, show_status

bp = Blueprint("health", __name__)

LOG_TABS = (("health.log_steps", "Steps"), ("health.log_exercise", "Exercise"),
            ("health.log_water", "Water"), ("health.log_sleep", "Sleep"),
            ("health.log_weight", "Weight"), ("health.log_calories",
                                              "Calorie calculator"))


def _fields(*names):
    """The submitted form values, in order ('' when a box was left out)."""
    return [request.form.get(name, "") for name in names]


def _progress_notices():
    """Flash the goal/streak/badge/challenge notices after a save (FR-11..20)."""
    for message in g.progress.after_record_change().get("messages", []):
        flash(message, "ok")


def _log_date():
    """The day the page is showing: from the form, the address bar, or today."""
    date, _ = v.parse_date(request.form.get("date") or request.args.get("date"))
    return date or v.today_str()


def _page(template, result=None, **extra):
    """Render one logging page with the day's summary."""
    date = _log_date()
    return render_template(template, date=date,
                           date_value=request.form.get("date") or date,
                           summary=g.insight.get_day_summary(date).data,
                           result=result, form=request.form, **extra)


def _saved(page, result, progress=False):
    """Redirect after a save, so refreshing the browser cannot save twice."""
    show_status(result)
    if progress:
        _progress_notices()
    return redirect(url_for(page, date=_log_date()))


@bp.route("/log/steps", methods=["GET", "POST"], endpoint="log_steps")
@login_required
def log_steps():
    """Daily steps, with Replace / Add when the date already has a record (FR-04)."""
    result = None
    if request.method == "POST":
        mode = request.form.get("mode")
        result = g.health.save_steps(*_fields("date", "steps"),
                                     mode if mode in ("replace", "add") else None)
        if result.ok:
            return _saved("health.log_steps", result, progress=True)
    return _page("health/steps.html", result)


@bp.route("/log/exercise", methods=["GET", "POST"], endpoint="log_exercise")
@login_required
def log_exercise():
    """Exercise sessions (FR-05)."""
    result = None
    if request.method == "POST":
        result = g.health.save_exercise(*_fields("date", "type", "minutes",
                                                 "intensity", "note"))
        if result.ok:
            return _saved("health.log_exercise", result, progress=True)
    return _page("health/exercise.html", result,
                 types=g.health.get_exercise_type_names(),
                 intensities=config.INTENSITIES)


@bp.route("/log/water", methods=["GET", "POST"], endpoint="log_water")
@login_required
def log_water():
    """Water intake: quick-add buttons and a custom amount (FR-07)."""
    result = None
    if request.method == "POST":
        amount = request.form.get("quick") or request.form.get("amount", "")
        result = g.health.save_water(request.form.get("date", ""), amount)
        if result.ok:
            return _saved("health.log_water", result, progress=True)
    return _page("health/water.html", result,
                 quick_amounts=config.WATER_QUICK_ADD_ML,
                 notice_ml=config.WATER_DAILY_NOTICE_ML)


@bp.route("/log/sleep", methods=["GET", "POST"], endpoint="log_sleep")
@login_required
def log_sleep():
    """Sleep by bed and wake time, or by total hours (FR-08)."""
    result = None
    if request.method == "POST":
        result = g.health.save_sleep(
            *_fields("date", "mode", "bed_time", "wake_time", "hours"),
            replace=request.form.get("replace") == "yes")
        if result.ok:
            return _saved("health.log_sleep", result, progress=True)
    return _page("health/sleep.html", result)


@bp.route("/log/weight", methods=["GET", "POST"], endpoint="log_weight")
@login_required
def log_weight():
    """Weight, BMI and net change (FR-09)."""
    result = None
    if request.method == "POST":
        result = g.health.save_weight(*_fields("date", "weight"))
        if result.ok:
            return _saved("health.log_weight", result, progress=True)
    return _page("health/weight.html", result,
                 record=g.health.get_weight_summary())


@bp.route("/log/calories", methods=["GET", "POST"], endpoint="log_calories")
@login_required
def log_calories():
    """Calorie calculator. Nothing is saved (FR-06)."""
    result = None
    if request.method == "POST":
        result = g.health.calculate_calories(*_fields("type", "minutes", "intensity"))
    return render_template("health/calories.html", result=result, form=request.form,
                           types=g.health.get_exercise_type_names(),
                           intensities=config.INTENSITIES)
