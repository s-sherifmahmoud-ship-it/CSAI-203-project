"""History routes (FR-16): filter, search, sort, edit and delete records."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import config
from controllers.history_controller import KINDS
from views.common import login_required, show_status

bp = Blueprint("history", __name__)


def _flash_progress():
    """Recalculate goals, streaks, badges and the challenge after a change."""
    for message in g.progress.after_record_change().get("messages", []):
        flash(message, "ok")


@bp.route("/history", methods=["GET"], endpoint="index")
@login_required
def index():
    """Filterable, sortable record table (FR-16)."""
    kind = request.args.get("kind", "steps")
    result = g.history.list_records(kind, request.args.get("date_from", ""),
                                    request.args.get("date_to", ""),
                                    request.args.get("type", ""),
                                    request.args.get("order", "desc"))
    if not result.ok:
        show_status(result)
        result = g.history.list_records("steps", "", "", "", "desc")
        kind = "steps"
    return render_template("history.html", data=result.data, kind=kind,
                           kinds=KINDS, types=g.health.get_exercise_type_names(),
                           filters=request.args)


@bp.route("/history/<kind>/<int:record_id>", methods=["GET"], endpoint="edit")
@login_required
def edit(kind, record_id):
    """The edit form for one record, prefilled (FR-16)."""
    record = g.history.get_record(kind, record_id)
    if record is None:
        flash("That record does not exist.", "error")
        return redirect(url_for("history.index"))
    return render_template("history_edit.html", kind=kind, record=record,
                           types=g.health.get_exercise_type_names(),
                           intensities=config.INTENSITIES,
                           result=None, form=None)


@bp.route("/history/<kind>/<int:record_id>", methods=["POST"], endpoint="update")
@login_required
def update(kind, record_id):
    """Validate and store an edit with the same rules as creation (FR-16)."""
    result = g.history.edit(kind, record_id, request.form)
    if not result.ok:
        record = g.history.get_record(kind, record_id)
        return render_template("history_edit.html", kind=kind, record=record,
                               types=g.health.get_exercise_type_names(),
                               intensities=config.INTENSITIES,
                               result=result, form=request.form)
    show_status(result)
    _flash_progress()
    return redirect(url_for("history.index", kind=kind))


@bp.route("/history/<kind>/<int:record_id>/delete", methods=["POST"],
          endpoint="delete")
@login_required
def delete(kind, record_id):
    """Delete one record after the confirmation prompt (FR-16)."""
    result = g.history.delete(kind, record_id)
    show_status(result)
    if result.ok:
        _flash_progress()
    return redirect(url_for("history.index", kind=kind))
