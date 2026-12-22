"""LoggingProfileView: the health logging pages and My profile (FR-03 to FR-09).

View layer: no SQL, no models; every action goes through a controller.
The HTML is in views/health/ (HealthController) and views/auth/profile.html
(AuthController).
"""
from flask import g, redirect, render_template, request, url_for

import config
from controllers import validation as v
from views.common import login_required, number, show_status

LOG_TABS = (("log_steps", "Steps"), ("log_exercise", "Exercise"), ("log_water", "Water"),
            ("log_sleep", "Sleep"), ("log_weight", "Weight"),
            ("log_calories", "Calorie calculator"))


def _fields(*names):
    """The submitted form values, in order ('' when a box was left out)."""
    return [request.form.get(name, "") for name in names]


class LoggingProfileView:
    """Logging pages and the profile page."""

    def __init__(self, app):
        app.jinja_env.globals["log_tabs"] = LOG_TABS
        pages = (("/log/steps", "log_steps", self.steps),
                 ("/log/exercise", "log_exercise", self.exercise),
                 ("/log/water", "log_water", self.water),
                 ("/log/sleep", "log_sleep", self.sleep),
                 ("/log/weight", "log_weight", self.weight),
                 ("/log/calories", "log_calories", self.calories),
                 ("/profile", "profile", self.profile))
        for rule, name, handler in pages:
            app.add_url_rule(rule, name, login_required(handler), methods=["GET", "POST"])
        app.add_url_rule("/profile/password", "change_password",
                         login_required(self.change_password), methods=["POST"])

    # shared helpers
    @staticmethod
    def _log_date():
        """The day the page is showing: from the form, the address bar, or today."""
        date, _ = v.parse_date(request.form.get("date") or request.args.get("date"))
        return date or v.today_str()

    def _page(self, template, result=None, **extra):
        date = self._log_date()
        return render_template(template, date=date, date_value=request.form.get("date") or date,
                               summary=g.insight.get_day_summary(date).data,
                               result=result, form=request.form, **extra)

    def _saved(self, page, result):
        """Reload after a save, so refreshing the browser cannot save twice."""
        show_status(result)
        return redirect(url_for(page, date=self._log_date()))

    # FR-04
    def steps(self):
        """Daily steps, with Replace / Add when the date already has a record."""
        result = None
        if request.method == "POST":
            mode = request.form.get("mode")
            result = g.health.save_steps(*_fields("date", "steps"),
                                         mode if mode in ("replace", "add") else None)
            if result.ok:
                return self._saved("log_steps", result)
        return self._page("health/steps.html", result)

    # FR-05
    def exercise(self):
        """Exercise sessions."""
        result = None
        if request.method == "POST":
            result = g.health.save_exercise(*_fields("date", "type", "minutes", "intensity", "note"))
            if result.ok:
                return self._saved("log_exercise", result)
        return self._page("health/exercise.html", result, types=g.health.get_exercise_type_names(),
                          intensities=config.INTENSITIES)

    # FR-07
    def water(self):
        """Water intake: quick-add buttons and a custom amount."""
        result = None
        if request.method == "POST":
            amount = request.form.get("quick") or request.form.get("amount", "")
            result = g.health.save_water(request.form.get("date", ""), amount)
            if result.ok:
                return self._saved("log_water", result)
        return self._page("health/water.html", result, quick_amounts=config.WATER_QUICK_ADD_ML,
                          notice_ml=config.WATER_DAILY_NOTICE_ML)

    # FR-08
    def sleep(self):
        """Sleep by bed and wake time, or by total hours."""
        result = None
        if request.method == "POST":
            result = g.health.save_sleep(
                *_fields("date", "mode", "bed_time", "wake_time", "hours"),
                replace=request.form.get("replace") == "yes")
            if result.ok:
                return self._saved("log_sleep", result)
        return self._page("health/sleep.html", result)

    # FR-09
    def weight(self):
        """Weight, BMI and net change."""
        result = None
        if request.method == "POST":
            result = g.health.save_weight(*_fields("date", "weight"))
            if result.ok:
                return self._saved("log_weight", result)
        return self._page("health/weight.html", result, record=g.health.get_weight_summary())

    # FR-06
    def calories(self):
        """Calorie calculator. Nothing is saved."""
        result = None
        if request.method == "POST":
            result = g.health.calculate_calories(*_fields("type", "minutes", "intensity"))
        return render_template("health/calories.html", result=result, form=request.form,
                               types=g.health.get_exercise_type_names(),
                               intensities=config.INTENSITIES)

    # FR-03
    def profile(self):
        """My profile."""
        result = None
        if request.method == "POST":
            result = g.auth.update_profile(
                *_fields("age", "gender", "height", "weight", "activity"))
            if result.ok:
                show_status(result)
                return redirect(url_for("profile"))
        return self._profile_page(result)

    def change_password(self):
        """Change password form on the profile page."""
        result = g.auth.change_password(*_fields("old", "new", "confirm"))
        if result.ok:
            show_status(result)
            return redirect(url_for("profile"))
        return self._profile_page(password_result=result)

    def _profile_page(self, result=None, password_result=None):
        saved = g.auth.get_profile()
        if result is not None:  # keep what was typed so it can be corrected
            values = request.form
        else:
            values = {"age": number(saved["age"]), "gender": saved["gender"] or "",
                      "height": number(saved["height_cm"]), "weight": number(saved["weight_kg"]),
                      "activity": saved["activity_level"] or ""}
        return render_template("auth/profile.html", values=values, saved=saved, result=result,
                               password_result=password_result, genders=config.GENDER_OPTIONS,
                               levels=config.ACTIVITY_LEVELS)
