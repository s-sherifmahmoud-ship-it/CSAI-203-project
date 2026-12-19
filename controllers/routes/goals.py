"""Goal routes (FR-11): list, create, edit and delete fitness goals.

After create/edit the ProgressController recomputes everything that depends
on records, so completion notices, badges and streaks stay in step.
"""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import config
from controllers import validation as v
from views.common import login_required, show_status

bp = Blueprint("goals", __name__)


def _flash_progress():
    """Flash the goal/streak/badge/challenge notices after a change."""
    for message in g.progress.after_record_change().get("messages", []):
        flash(message, "ok")


def _form_values():
    """Goal form fields shared by create and edit."""
    return {"goal_type": request.form.get("goal_type", ""),
            "target": request.form.get("target", ""),
            "deadline": request.form.get("deadline", "")}


@bp.route("/goals", methods=["GET", "POST"], endpoint="index")
@login_required
def index():
    """The goal list with percentages, remaining days and status (FR-11)."""
    result = None
    if request.method == "POST":
        values = _form_values()
        result = g.goal.create(values["goal_type"], values["target"],
                               values["deadline"])
        if result.ok:
            show_status(result)
            _flash_progress()
            return redirect(url_for("goals.index"))
    return render_template("goals.html", goals=g.goal.list_goals(), result=result,
                           goal_types=config.GOAL_TYPES,
                           type_labels=config.GOAL_TYPE_LABELS,
                           units=config.GOAL_TARGET_UNITS, form=request.form,
                           today=v.today_str())


@bp.route("/goals/<int:goal_id>/edit", methods=["POST"], endpoint="edit")
@login_required
def edit(goal_id):
    """Change a goal's type, target and deadline (FR-11)."""
    values = _form_values()
    result = g.goal.edit(goal_id, values["goal_type"], values["target"],
                         values["deadline"])
    show_status(result)
    if result.ok:
        _flash_progress()
    return redirect(url_for("goals.index"))


@bp.route("/goals/<int:goal_id>/delete", methods=["POST"], endpoint="delete")
@login_required
def delete(goal_id):
    """Delete a goal after the confirmation prompt (FR-11)."""
    show_status(g.goal.delete(goal_id))
    return redirect(url_for("goals.index"))
