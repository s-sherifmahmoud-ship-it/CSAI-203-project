"""Report tests (FR-14) and chart tests (FR-15), plus their NFR-01 timings.

Pure aggregation/rendering tests run without a database; the HTTP class
checks the pages, the text download and the "No data available" path; the
performance class times a monthly report and a 90-day chart over seeded
history (average <= 3s each, single run <= 6s).
"""
import time
import unittest
from datetime import date, timedelta

import config
from services.charts import bar_chart, line_chart, nice_max
from services.reports import build_report
from tests.fixtures import BaseDbTest
from tests.fixtures.seed import seed_days

TARGETS = {"steps": 8000, "active_minutes": 30, "water_ml": 2000, "sleep_hours": 8.0}


def _day(steps=8000, active=30, water=2000, sleep=8.0, calories=400):
    """One day's aggregate row in the shape daily_aggregates produces."""
    return {"steps": steps, "active_minutes": active, "calories": calories,
            "water_ml": water, "sleep_hours": sleep}


class ReportMathTests(unittest.TestCase):
    """Pure report aggregation (FR-14)."""

    def test_period_without_data_reports_no_data(self):
        report = build_report("week", date.today(), date.today() + timedelta(days=6),
                              {}, {}, [])
        self.assertFalse(report["has_data"])

    def test_totals_averages_met_days_and_weight_change(self):
        start = date(2026, 12, 14)
        days = {(start + timedelta(days=i)).isoformat(): _day() for i in range(7)}
        days[(start + timedelta(days=3)).isoformat()] = _day(steps=4000, active=10,
                                                             water=1000, sleep=5)
        targets = {day: dict(TARGETS) for day in days}
        weights = [(days_day, 70.0 - index) for index, days_day in enumerate(days)]
        report = build_report("week", start, start + timedelta(days=6), days,
                              targets, weights)
        self.assertTrue(report["has_data"])
        self.assertEqual(report["totals"]["steps"], 6 * 8000 + 4000)
        self.assertAlmostEqual(report["averages"]["steps"],
                               (6 * 8000 + 4000) / 7, places=1)
        self.assertEqual(report["days_met"]["steps"], 6)
        self.assertEqual(report["days_met"]["water_ml"], 6)
        self.assertEqual(report["weight_change"], -6.0)
        self.assertIsNotNone(report["best_day"])
        self.assertIsNotNone(report["worst_day"])
        self.assertNotEqual(report["best_day"]["date"], report["worst_day"]["date"])

    def test_comparison_and_text_summary_rules(self):
        start = date(2026, 12, 14)
        current = {(start + timedelta(days=i)).isoformat(): _day(sleep=7.2)
                   for i in range(7)}
        previous_start = start - timedelta(days=7)
        previous = {(previous_start + timedelta(days=i)).isoformat(): _day(sleep=6.8)
                    for i in range(7)}
        targets = {day: dict(TARGETS) for day in list(current) + list(previous)}
        report = build_report("week", start, start + timedelta(days=6), current,
                              targets, [], prev=(previous, targets,
                                                 previous_start,
                                                 previous_start + timedelta(days=6)))
        self.assertEqual(report["comparisons"]["sleep_hours"], "increase")
        self.assertEqual(report["comparisons"]["steps"], "unchanged")
        summary = " ".join(report["summary"])
        self.assertIn("rose from 6.8 hours to 7.2 hours", summary)

    def test_missing_previous_period_gives_no_comparison(self):
        start = date(2026, 12, 14)
        days = {start.isoformat(): _day()}
        report = build_report("week", start, start + timedelta(days=6), days,
                              {start.isoformat(): dict(TARGETS)}, [],
                              prev=({}, {}, start - timedelta(days=7),
                                    start - timedelta(days=1)))
        self.assertEqual(report["comparisons"], {})       # nothing to compare
        weights_only = build_report("week", start, start + timedelta(days=6), {}, {},
                                    [(start, 70.0), (start + timedelta(days=1), 71.0)])
        self.assertIn("No previous period to compare with yet.",
                      " ".join(weights_only["summary"]))


class ChartRenderingTests(unittest.TestCase):
    """Pure SVG chart rendering (FR-15)."""

    def test_nice_axis_maximum(self):
        self.assertEqual(nice_max(0), 1.0)
        self.assertEqual(nice_max(1.2), 2)
        self.assertEqual(nice_max(7), 10)
        self.assertEqual(nice_max(950), 1000)

    def test_bar_chart_has_axes_title_labels_and_target(self):
        labels = [f"2026-12-{day:02d}" for day in range(1, 8)]
        svg = bar_chart(labels, [8000, 0, 4000, 8000, 8000, 8000, 8000],
                        "Steps - last 7 days", "Steps",
                        targets=[8000] * 7, color="#2f7d4a")
        self.assertIn("<svg", svg)
        self.assertIn("Steps - last 7 days", svg)
        self.assertIn("Date", svg)
        self.assertEqual(svg.count('rx="2"'), 7)      # one bar per day, incl. zero
        self.assertIn("Target", svg)
        self.assertIn('aria-label="Steps - last 7 days"', svg)

    def test_line_chart_skips_missing_points_and_escapes_titles(self):
        labels = ["d1", "d2", "d3"]
        svg = line_chart(labels, [70.0, None, 69.0], "Weight <script>", "kg")
        self.assertEqual(svg.count("<circle"), 2)     # gap not plotted
        self.assertIn("&lt;script&gt;", svg)          # title escaped
        self.assertNotIn("<script>", svg)


class ReportAndChartHttpTests(BaseDbTest):
    """Pages, download and fallbacks (FR-14, FR-15)."""

    def test_empty_period_shows_no_data_message(self):
        self.signup_and_login("alice")
        page = self.get("/reports")
        self.assertIn(b"No data available", page.data)

    def test_weekly_report_with_data_and_download(self):
        self.signup_and_login("alice")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("alice"), 20)
        finally:
            db.close()
        page = self.get("/reports", period="week")
        self.assertIn(b"report:", page.data)
        self.assertIn(b"Daily average", page.data)
        self.assertIn(b"Save as text file", page.data)
        self.assertIn(b"Your average", page.data)      # text_summary rendered
        monthly = self.get("/reports", period="month")
        self.assertIn(b"report:", monthly.data)
        download = self.get("/reports/download", period="week")
        self.assertEqual(download.status_code, 200)
        self.assertIn("text/plain", download.headers["Content-Type"])
        self.assertIn("attachment", download.headers["Content-Disposition"])
        self.assertIn(b"progress report", download.data)

    def test_invalid_period_falls_back_to_week(self):
        self.signup_and_login("alice")
        page = self.get("/reports", period="fortnight")
        self.assertIn(b"report", page.data.lower())

    def test_chart_needs_two_points_then_renders(self):
        self.signup_and_login("alice")
        page = self.get("/charts", metric="weight", range="7")
        self.assertIn(b"at least 2 days", page.data)
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("alice"), 10)
        finally:
            db.close()
        page = self.get("/charts", metric="weight", range="30")
        self.assertIn(b"<svg", page.data)
        self.assertIn(b"Save as PNG image", page.data)
        page = self.get("/charts", metric="bogus", range="9999")
        self.assertIn(b"<svg", page.data)   # falls back to a valid chart
        self.assertEqual(page.data.count(b'rx="2"'), 7)   # ...which is a bar chart

    def test_bar_chart_zero_fills_missing_days(self):
        self.signup_and_login("alice")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("alice"), 3)
        finally:
            db.close()
        page = self.get("/charts", metric="steps", range="30")
        self.assertIn(b"<svg", page.data)
        self.assertIn(b"Steps", page.data)
        self.assertEqual(page.data.count(b'rx="2"'), 30)   # one bar per day slot

    def test_weight_chart_renders_line_svg(self):
        self.signup_and_login("alice")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("alice"), 5)
        finally:
            db.close()
        page = self.get("/charts", metric="weight", range="7")
        self.assertIn(b"<polyline", page.data)
        self.assertGreaterEqual(page.data.count(b"<circle"), 2)


class ReportChartPerformanceTests(BaseDbTest):
    """NFR-01: monthly report and 90-day chart averages <= 3s, max <= 6s."""

    def setUp(self):
        """Fresh schema with one year of seeded records, logged in."""
        super().setUp()
        self.signup_and_login("perf_user")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("perf_user"), 400)
        finally:
            db.close()

    def _timed_get(self, url, limit, label, **params):
        runs = []
        for _ in range(10):
            start = time.perf_counter()
            response = self.get(url, **params)
            runs.append(time.perf_counter() - start)
            self.assertEqual(response.status_code, 200)
        average = sum(runs) / len(runs)
        print(f"[NFR-01] {label}: avg {average:.3f}s, max {max(runs):.3f}s "
              f"(limit {limit}s, single-run max {limit * 2}s)")
        self.assertLessEqual(average, limit)
        self.assertLessEqual(max(runs), limit * 2)

    def test_monthly_report_within_limit(self):
        self._timed_get("/reports", config.PERF_LIMITS["report"], "monthly report",
                        period="month")

    def test_ninety_day_chart_within_limit(self):
        self._timed_get("/charts", config.PERF_LIMITS["chart"], "90-day chart",
                        metric="steps", range="90")


if __name__ == "__main__":
    unittest.main()
