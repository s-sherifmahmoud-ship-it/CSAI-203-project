"""Report routes (FR-14): on-screen weekly/monthly report and text download."""
from flask import Blueprint, Response, g, render_template, request

import config
from views.common import login_required, show_status

bp = Blueprint("reports", __name__)


@bp.route("/reports", methods=["GET"], endpoint="index")
@login_required
def index():
    """Generate the report for the chosen period and date (FR-14)."""
    period = request.args.get("period", "week")
    date_text = request.args.get("date", "")
    result = g.report.build(period, date_text)
    if not result.ok:
        show_status(result)
        period, date_text = "week", ""
        result = g.report.build(period, date_text)
    return render_template("reports.html", report=result.data, period=period,
                           date=date_text, periods=config.REPORT_PERIODS)


@bp.route("/reports/download", methods=["GET"], endpoint="download")
@login_required
def download():
    """Download the current report as a text file (FR-14)."""
    period = request.args.get("period", "week")
    date_text = request.args.get("date", "")
    result = g.report.build(period, date_text)
    if not result.ok:
        return Response("No data available for this period.",
                        mimetype="text/plain")
    body = g.report.as_text(result.data)
    filename = f"shft_report_{period}_{result.data.get('start')}.txt"
    return Response(body, mimetype="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
