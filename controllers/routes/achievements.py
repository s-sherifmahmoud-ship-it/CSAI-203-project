"""Achievement routes (FR-18, FR-19): streak overview and badge gallery."""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

import config
from views.common import login_required, show_status

bp = Blueprint("achievements", __name__)


@bp.route("/achievements", methods=["GET"], endpoint="index")
@login_required
def index():
    """Current and longest streaks, milestones and the badge gallery."""
    return render_template("achievements.html", streaks=g.achievement.streaks(),
                           badges=g.achievement.badges(),
                           criteria=config.STREAK_CRITERION_LABELS)


@bp.route("/achievements/criterion", methods=["POST"], endpoint="criterion")
@login_required
def criterion():
    """Choose which streak criterion counts (FR-18)."""
    result = g.achievement.set_criterion(request.form.get("criterion", ""))
    show_status(result)
    if not result.ok:
        flash(result.message, "error")
    return redirect(url_for("achievements.index"))
