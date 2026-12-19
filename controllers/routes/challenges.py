"""Challenge routes (FR-20): accept or skip today's daily challenge."""
from flask import Blueprint, g, redirect, url_for

from views.common import login_required, show_status

bp = Blueprint("challenges", __name__)


@bp.route("/challenge/accept", methods=["POST"], endpoint="accept")
@login_required
def accept():
    """Pending/Skipped -> Accepted (FR-20)."""
    show_status(g.challenge.accept())
    return redirect(url_for("home.dashboard"))


@bp.route("/challenge/skip", methods=["POST"], endpoint="skip")
@login_required
def skip():
    """Pending/Accepted -> Skipped (FR-20)."""
    show_status(g.challenge.skip())
    return redirect(url_for("home.dashboard"))
