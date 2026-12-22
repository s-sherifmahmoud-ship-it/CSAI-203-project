"""ReportChartService: weekly/monthly reports (FR-14) and progress charts (FR-15).

Model/Service layer: no Flask and no SQL. The controller passes in the daily
rows (from CalculationService.day_rows); this class only builds the report,
the report text, and the chart image.
"""
import calendar
import io
from datetime import date, timedelta

import config

METRICS = (("steps", "Steps", "steps"), ("active_minutes", "Active minutes", "min"),
           ("calories", "Calories burned", "kcal"), ("water", "Water", "ml"),
           ("sleep", "Sleep", "h"))
TARGET_KEYS = (("steps", "steps", "Steps"), ("active_minutes", "active_minutes", "Active minutes"),
               ("water", "water_ml", "Water"), ("sleep", "sleep_hours", "Sleep"))
# (percent key, target key, display name) for the four daily targets


class ReportChartService:
    """Builds reports and charts from daily rows."""

    def __init__(self, calc):
        self.calc = calc

    # periods
    def period_bounds(self, kind, anchor):
        """First and last date (ISO) of the week (Mon-Sun) or month that contains anchor."""
        day = self.calc.to_date(anchor)
        if kind == "weekly":
            start = day - timedelta(days=day.weekday())
            return start.isoformat(), (start + timedelta(days=6)).isoformat()
        if kind == "monthly":
            last = calendar.monthrange(day.year, day.month)[1]
            return date(day.year, day.month, 1).isoformat(), date(day.year, day.month, last).isoformat()
        raise ValueError(f"Unknown report period: {kind!r}")

    def previous_bounds(self, kind, start):
        """The week or month right before the one that starts on 'start'."""
        before = self.calc.to_date(start) - timedelta(days=1)
        return self.period_bounds(kind, before)

    # FR-14 report
    def _metric_values(self, rows, key):
        """Values of one metric on the days that have records (sleep: the nights logged)."""
        if key == "sleep":
            return [r["sleep"] for r in rows if r["sleep"] is not None]
        return [r[key] for r in rows if r["has_data"]]

    def _average(self, rows, key):
        values = self._metric_values(rows, key)
        return sum(values) / len(values) if values else None

    def _metric_block(self, rows, prev_rows, key, name, unit):
        values = self._metric_values(rows, key)
        average = self._average(rows, key)
        prev_average = self._average(prev_rows, key) if prev_rows else None
        return {"key": key, "name": name, "unit": unit, "total": round(sum(values), 1),
                "average": None if average is None else round(average, 1),
                "previous_average": None if prev_average is None else round(prev_average, 1),
                "change": self.calc.compare(prev_average, average)}

    def _days_met(self, rows):
        return {key: sum(1 for r in rows if r["percents"][key] >= 100)
                for key, _, _ in TARGET_KEYS}

    def _weight_change(self, rows):
        weights = [(r["date"], r["weight"]) for r in rows if r["weight"] is not None]
        if len(weights) < 2:
            return None
        return {"first": weights[0][1], "last": weights[-1][1],
                "change": round(weights[-1][1] - weights[0][1], 1)}

    def build_report(self, kind, start, end, rows, prev_rows=None):
        """Report for the rows between start and end (rows end at today for a running period)."""
        with_data = [r for r in rows if r["has_data"]]
        report = {"kind": kind, "start": start, "end": end, "days_counted": len(rows),
                  "no_data": not with_data, "metrics": [], "summary": []}
        if report["no_data"]:
            report["message"] = "No data available"
            return report
        prev_rows = prev_rows or []
        report["metrics"] = [self._metric_block(rows, prev_rows, k, n, u) for k, n, u in METRICS]
        scores = [r["wellness"] for r in with_data]
        best = max(with_data, key=lambda r: (r["wellness"], r["date"]))
        worst = min(with_data, key=lambda r: (r["wellness"], r["date"]))
        report["average_wellness"] = round(sum(scores) / len(scores), 1)
        prev_scores = [r["wellness"] for r in prev_rows if r["has_data"]]
        report["previous_wellness"] = round(sum(prev_scores) / len(prev_scores), 1) if prev_scores else None
        report["wellness_change"] = self.calc.compare(report["previous_wellness"], report["average_wellness"])
        report["best_day"] = {"date": best["date"], "score": best["wellness"]}
        report["worst_day"] = {"date": worst["date"], "score": worst["wellness"]}
        report["days_met"] = self._days_met(rows)
        report["weight"] = self._weight_change(rows)
        report["summary"] = self.summary_lines(report)
        return report

    def summary_lines(self, report):
        """Short rule-based sentences (no machine learning)."""
        lines = []
        for m in report["metrics"]:
            if m["key"] not in ("steps", "active_minutes", "water", "sleep") or m["change"] is None:
                continue
            name = m["name"].lower()
            before, after = m["previous_average"], m["average"]
            if m["change"] == "Increase":
                lines.append(f"Your average {name} rose from {before:g} to {after:g} {m['unit']}.")
            elif m["change"] == "Decrease":
                lines.append(f"Your average {name} fell from {before:g} to {after:g} {m['unit']}.")
            else:
                lines.append(f"Your average {name} stayed at {after:g} {m['unit']}.")
        days = report["days_counted"]
        lines.append(f"You met your step target on {report['days_met']['steps']} of {days} days.")
        lines.append(f"Your best day was {report['best_day']['date']} (score {report['best_day']['score']}) "
                     f"and your lowest was {report['worst_day']['date']} (score {report['worst_day']['score']}).")
        if report["weight"]:
            lines.append(f"Your weight changed by {report['weight']['change']:+.1f} kg in this period.")
        return lines

    def report_to_text(self, report):
        """Plain-text version of the report for 'Save as Text File'."""
        title = "Weekly" if report["kind"] == "weekly" else "Monthly"
        out = [f"{config.APP_NAME}: {title} progress report",
               f"Period: {report['start']} to {report['end']}", ""]
        if report["no_data"]:
            return "\n".join(out + [report["message"], ""])
        out.append(f"{'Metric':<18}{'Total':>12}{'Daily avg':>12}{'Previous avg':>14}  Change")
        for m in report["metrics"]:
            prev = "-" if m["previous_average"] is None else f"{m['previous_average']:g}"
            avg = "-" if m["average"] is None else f"{m['average']:g}"
            out.append(f"{m['name']:<18}{m['total']:>12g}{avg:>12}{prev:>14}  {m['change'] or '-'}")
        out += ["", f"Average wellness score: {report['average_wellness']:g} / 100 "
                    f"({report['wellness_change'] or 'no previous data'})",
                f"Best day: {report['best_day']['date']} ({report['best_day']['score']})",
                f"Lowest day: {report['worst_day']['date']} ({report['worst_day']['score']})",
                "Days the target was met: " + ", ".join(
                    f"{name} {report['days_met'][key]}" for key, _, name in TARGET_KEYS)]
        if report["weight"]:
            out.append(f"Weight: {report['weight']['first']:g} kg to {report['weight']['last']:g} kg "
                       f"({report['weight']['change']:+.1f} kg)")
        out += ["", "Summary:"] + [f"- {line}" for line in report["summary"]]
        out += ["", config.WELLNESS_DISCLAIMER, ""]
        return "\n".join(out)

    # FR-15 charts
    def chart_points(self, metric, rows):
        """Values to draw and how many of them come from real records."""
        if metric == "weight":
            pts = [r for r in rows if r["weight"] is not None]
            return [(r["date"], r["weight"]) for r in pts], len(pts)
        if metric == "wellness":
            pts = [r for r in rows if r["has_data"]]
            return [(r["date"], r["wellness"]) for r in pts], len(pts)
        key = {"steps": "steps", "water": "water", "sleep": "sleep"}[metric]
        values = [(r["date"], r[key] or 0) for r in rows]  # missing days count as zero
        return values, sum(1 for r in rows if (r[key] or 0) > 0)

    def make_chart(self, metric, days, rows):
        """PNG bytes for a metric over the given daily rows, or (None, message)."""
        if metric not in config.CHART_METRICS:
            raise ValueError(f"Unknown chart metric: {metric!r}")
        points, real = self.chart_points(metric, rows)
        if real < config.CHART_MIN_POINTS:
            return None, ("Not enough data for this chart yet. Log at least "
                          f"{config.CHART_MIN_POINTS} days of {config.CHART_METRICS[metric].lower()}.")
        try:
            return self._draw(metric, days, points, rows), None
        except ImportError:
            return None, "Charts need the matplotlib package. Run: pip install -r requirements.txt"

    def _draw(self, metric, days, points, rows):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        colours = {"weight": "#0f5e54", "steps": "#2f7d4a", "water": "#1f66c1",
                   "sleep": "#5d4a94", "wellness": "#b4501d"}
        units = {"weight": "kg", "steps": "steps", "water": "ml", "sleep": "hours", "wellness": "points"}
        fig = Figure(figsize=(8, 4), dpi=110)
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(111)
        index = {r["date"]: i for i, r in enumerate(rows)}
        xs = [index[d] for d, _ in points]
        ys = [v for _, v in points]
        if metric in ("weight", "wellness"):
            ax.plot(xs, ys, color=colours[metric], marker="o", linewidth=2)
        else:
            ax.bar(xs, ys, color=colours[metric], width=0.8)
            target_key = {"steps": "steps", "water": "water_ml", "sleep": "sleep_hours"}[metric]
            ax.step(range(len(rows)), [r["targets"][target_key] for r in rows], where="mid",
                    color="#a3001c", linestyle="--", linewidth=1.5, label="Target")
            ax.legend(loc="upper left")
        if metric == "wellness":
            ax.set_ylim(0, 100)
        ax.set_title(f"{config.CHART_METRICS[metric]}: last {days} days")
        ax.set_xlabel("Date")
        ax.set_ylabel(units[metric].capitalize())
        every = max(1, len(rows) // 8)
        ticks = list(range(0, len(rows), every))
        ax.set_xticks(ticks)
        ax.set_xticklabels([rows[i]["date"][5:] for i in ticks], rotation=45, ha="right")
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        buffer = io.BytesIO()
        fig.savefig(buffer, format="png")
        return buffer.getvalue()
