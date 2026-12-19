"""Chart routes (FR-15): metric and range selection plus inline SVG."""
from flask import Blueprint, g, render_template, request

import config
from views.common import login_required, show_status

bp = Blueprint("charts", __name__)


@bp.route("/charts", methods=["GET"], endpoint="index")
@login_required
def index():
    """Show the chosen progress chart (7/30/90 days, five metrics)."""
    metric = request.args.get("metric", "steps")
    range_text = request.args.get("range", "7")
    result = g.chart.chart(metric, range_text)
    if not result.ok:
        show_status(result)
        metric, range_text = "steps", "7"
        result = g.chart.chart(metric, range_text)
    return render_template("charts.html", data=result.data, metric=metric,
                           range_days=range_days(range_text),
                           metrics=config.CHART_METRICS, ranges=config.CHART_RANGES)


def range_days(text):
    """The selected range as an int (7, 30 or 90)."""
    try:
        value = int(text)
    except (TypeError, ValueError):
        value = 7
    return value if value in config.CHART_RANGES else 7
