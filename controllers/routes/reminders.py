"""Reminder routes (FR-17): CRUD, the 30-second poll and popup actions.

The Flask adaptation of the Tkinter timer: while a page is open the browser
polls /reminders/poll every 30 seconds and shows due reminders in a popup.
"""
from flask import (Blueprint, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

import config
from views.common import login_required, show_status

bp = Blueprint("reminders", __name__)


def _fields(*names):
    """The submitted form values, in order."""
    return [request.form.get(name, "") for name in names]


def _repeat_from_form():
    """Repeat pattern from the Daily/weekdays choice (works without JavaScript)."""
    if request.form.get("repeat_choice", "Daily") == "weekdays":
        return ",".join(request.form.getlist("weekday"))
    return "Daily"


@bp.route("/reminders", methods=["GET", "POST"], endpoint="index")
@login_required
def index():
    """Reminder list with create/edit forms and the missed section (FR-17)."""
    result = None
    if request.method == "POST":
        result = g.reminder.create(request.form.get("title", ""),
                                   request.form.get("time_of_day", ""),
                                   _repeat_from_form(),
                                   request.form.get("category", ""))
        if result.ok:
            show_status(result)
            return redirect(url_for("reminders.index"))
    data = g.reminder.list_reminders()
    edit_id = request.args.get("edit", type=int)
    editing = next((r for r in data["reminders"] if r["reminder_id"] == edit_id),
                   None)
    return render_template("reminders.html", data=data, result=result,
                           form=request.form, categories=config.REMINDER_CATEGORIES,
                           weekdays=config.WEEKDAYS, edit_id=edit_id,
                           edit_reminder=editing,
                           remind_seconds=config.REMINDER_POLL_SECONDS)


@bp.route("/reminders/<int:reminder_id>/edit", methods=["POST"], endpoint="edit")
@login_required
def edit(reminder_id):
    """Change one reminder after validation (FR-17)."""
    result = g.reminder.edit(reminder_id, request.form.get("title", ""),
                             request.form.get("time_of_day", ""),
                             _repeat_from_form(), request.form.get("category", ""))
    show_status(result)
    return redirect(url_for("reminders.index"))


@bp.route("/reminders/<int:reminder_id>/toggle", methods=["POST"], endpoint="toggle")
@login_required
def toggle(reminder_id):
    """Enable or disable one reminder (FR-17)."""
    enabled = request.form.get("enabled") == "1"
    show_status(g.reminder.set_enabled(reminder_id, enabled))
    return redirect(url_for("reminders.index"))


@bp.route("/reminders/<int:reminder_id>/delete", methods=["POST"], endpoint="delete")
@login_required
def delete(reminder_id):
    """Delete one reminder (FR-17)."""
    show_status(g.reminder.delete(reminder_id))
    return redirect(url_for("reminders.index"))


@bp.route("/reminders/poll", methods=["GET"], endpoint="poll")
@login_required
def poll():
    """Due reminders for the 30-second background check (FR-17)."""
    first_run = "reminders_polled" not in session
    session["reminders_polled"] = True
    return jsonify(g.reminder.poll(first_run=first_run))


@bp.route("/reminders/<int:reminder_id>/done", methods=["POST"], endpoint="done")
@login_required
def done(reminder_id):
    """The popup's Done button (FR-17)."""
    g.reminder.acknowledge(reminder_id)
    return ("", 204)


@bp.route("/reminders/<int:reminder_id>/snooze", methods=["POST"], endpoint="snooze")
@login_required
def snooze(reminder_id):
    """The popup's 'Snooze 10 minutes' button (FR-17)."""
    g.reminder.snooze(reminder_id)
    return ("", 204)
