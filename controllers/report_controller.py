"""ReportController: weekly and monthly progress reports (FR-14).

Collects the date range (and the previous period for comparison) from the
repositories and hands it to the pure reporting service. Also renders the
report as a downloadable text file.
"""
from datetime import date, timedelta

import config
from controllers import validation as v
from controllers.base import BaseController
from controllers.result import Result
from services.reports import build_report, days_between


# FR-14: Weekly and Monthly Progress Reports
class ReportController(BaseController):
    """Generate on-screen and downloadable progress reports (FR-14)."""

    @staticmethod
    def _bounds(period, day):
        """(start, end) of the week (Mon-Sun) or calendar month of ``day``."""
        if period == "week":
            start = day - timedelta(days=day.weekday())
            return start, start + timedelta(days=6)
        start = day.replace(day=1)
        following = (start + timedelta(days=31)).replace(day=1)
        return start, following - timedelta(days=1)

    @staticmethod
    def _previous(period, start, end):
        """The week or month immediately before the chosen period."""
        if period == "week":
            return start - timedelta(days=7), start - timedelta(days=1)
        previous_end = start - timedelta(days=1)
        return previous_end.replace(day=1), previous_end

    def build(self, period, date_text=""):
        """Assemble the report for a chosen week or month."""
        if period not in config.REPORT_PERIODS:
            return Result(False, "Please choose week or month.",
                          field_errors={"period": "Unknown report period."})
        day, err = v.parse_date(date_text)
        if err:
            return Result(False, err, field_errors={"date": err})
        start, end = self._bounds(period, date.fromisoformat(day))
        prev_start, prev_end = self._previous(period, start, end)
        report = build_report(
            period, start, end,
            self.health.daily_aggregates(self.uid, start.isoformat(), end.isoformat()),
            self.targets_by_day(start, end),
            self.health.weight_series(self.uid, start.isoformat(), end.isoformat()),
            prev=(self.health.daily_aggregates(self.uid, prev_start.isoformat(),
                                               prev_end.isoformat()),
                  self.targets_by_day(prev_start, prev_end), prev_start, prev_end))
        return Result(True, data=report)

    def as_text(self, report):
        """Plain-text version of a report for the download button (FR-14)."""
        if not report.get("has_data"):
            return "No data available for this period."
        lines = [f"SHFT progress report - {report['period']} "
                 f"({report['start']} to {report['end']})", ""]
        lines.append("Metric totals and daily averages:")
        for name in ("steps", "active_minutes", "calories", "water_ml", "sleep_hours"):
            lines.append(f"  {name}: total {report['totals'][name]:,}, "
                         f"average {report['averages'][name]:,.1f} per day")
        lines.append(f"Average wellness score: {report['average_wellness']}")
        lines.append(f"Days each target was met: {report['days_met']}")
        lines.append(f"Weight change: {report['weight_change']}")
        lines.append("")
        lines.extend(report["summary"])
        return "\n".join(lines)
