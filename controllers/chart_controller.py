"""ChartController: progress charts (FR-15).

Builds labelled series for the chosen metric and range (7/30/90 days) and
asks the pure SVG chart service to render them. Bar charts zero-fill missing
days; line charts only plot real points, and fewer than 2 points shows a
message instead of a chart.
"""
from datetime import date, timedelta

import config
from controllers import validation as v
from controllers.base import BaseController
from controllers.result import Result
from services.charts import bar_chart, line_chart
from services.reports import days_between
from services.wellness import wellness_score

BAR_METRICS = {"steps": ("Steps", "#2f7d4a"), "water": ("Water (ml)", "#1f66c1"),
               "sleep": ("Sleep (hours)", "#5d4a94")}
AGGREGATE_KEYS = {"steps": "steps", "water": "water_ml", "sleep": "sleep_hours"}


# FR-15: Progress Charts (7 / 30 / 90 days, server-side SVG)
class ChartController(BaseController):
    """Render one labelled progress chart as inline SVG (FR-15)."""

    def chart(self, metric, range_days):
        """SVG (or an explanatory message) for one metric and range."""
        if metric not in config.CHART_METRICS:
            return Result(False, "Please choose a metric from the list.",
                          field_errors={"metric": "Unknown chart metric."})
        try:
            days = int(range_days)
        except (TypeError, ValueError):
            days = 0
        if days not in config.CHART_RANGES:
            return Result(False, "Range must be 7, 30 or 90 days.",
                          field_errors={"range": "Range must be 7, 30 or 90 days."})
        end = date.today()
        start = end - timedelta(days=days - 1)
        labels = [d.isoformat() for d in days_between(start, end)]
        if metric == "weight":
            return self._weight(labels, start, end, days)
        if metric == "wellness":
            return self._wellness(labels, start, end, days)
        return self._bar(metric, labels, start, end, days)

    # helpers per chart family
    def _weight(self, labels, start, end, days):
        """Weight line chart over the range, with the active weight goal line."""
        series = dict(self.health.weight_series(self.uid, start.isoformat(),
                                                end.isoformat()))
        values = [series.get(label) for label in labels]
        if sum(1 for value in values if value is not None) < 2:
            return self._not_enough("Log your weight on at least 2 days in this range.")
        goal = next((g for g in reversed(self.repos.goals.list_goals(self.uid, "Active"))
                     if g["goal_type"] == "weight"), None)
        targets = [goal["target_value"]] * len(labels) if goal else None
        svg = line_chart(labels, values, f"Weight - last {days} days", "kg",
                         targets=targets, color="#0f5e54")
        return Result(True, data={"svg": svg, "metric": "weight", "range": days})

    def _wellness(self, labels, start, end, days):
        """Daily wellness-score line chart over the range."""
        aggregates = self.health.daily_aggregates(self.uid, start.isoformat(),
                                                  end.isoformat())
        if len(aggregates) < 2:
            return self._not_enough("Log records on at least 2 days in this range.")
        targets = self.targets_by_day(start, end)
        values = []
        for label in labels:
            if label not in aggregates:
                values.append(None)  # line charts leave gaps (bars zero-fill)
                continue
            data = aggregates[label]
            result = wellness_score(data["steps"], data["active_minutes"],
                                    data["water_ml"], data["sleep_hours"],
                                    targets.get(label, config.DEFAULT_TARGETS))
            values.append(result["score"])
        svg = line_chart(labels, values, f"Wellness score - last {days} days", "Score",
                         color="#b4501d")
        return Result(True, data={"svg": svg, "metric": "wellness", "range": days})

    def _bar(self, metric, labels, start, end, days):
        """Zero-filled bar chart for steps, water or sleep over the range."""
        label, color = BAR_METRICS[metric]
        key = AGGREGATE_KEYS[metric]
        aggregates = self.health.daily_aggregates(self.uid, start.isoformat(),
                                                  end.isoformat())
        rows = {"steps": "list_steps", "water": "list_water",
                "sleep": "list_sleep"}[metric]
        if len(getattr(self.health, rows)(self.uid, start.isoformat(),
                                          end.isoformat())) < 2:
            return self._not_enough(f"Log {label.lower()} on at least 2 days in "
                                    "this range.")
        values = [aggregates.get(day, {}).get(key, 0) for day in labels]
        targets_by_day = self.targets_by_day(start, end)
        targets = [targets_by_day.get(day, {}).get(key) for day in labels]
        svg = bar_chart(labels, values, f"{label} - last {days} days", label,
                        targets=targets, color=color)
        return Result(True, data={"svg": svg, "metric": metric, "range": days})

    @staticmethod
    def _not_enough(message):
        """FR-15: fewer than 2 data points shows a message, not a chart."""
        return Result(True, data={"svg": None, "message": message})
