"""Weekly/monthly reports and progress charts (FR-14, FR-15)."""
import unittest
from datetime import timedelta

import config
from services.analytics import CalculationService
from services.reporting import ReportChartService
from tests.support import DatabaseTestCase, day, last_sunday, load_fixture

CALC = CalculationService()
SERVICE = ReportChartService(CALC)
PNG = b"\x89PNG\r\n\x1a\n"
TARGETS = [{"steps": 8000, "active_minutes": 30, "water_ml": 2000, "sleep_hours": 8.0,
            "effective_from": "2026-01-01"}]


def rows_for(series, start="2026-03-02", end="2026-03-08"):
    return CALC.day_rows(start, end, series, TARGETS)


def metrics(steps=0, minutes=0, water=0, sleep=None, weight=None):
    return {"steps": steps, "active_minutes": minutes, "calories": minutes * 5, "water": water,
            "sleep": sleep, "sleep_status": None, "weight": weight}


class TestPeriods(unittest.TestCase):
    def test_weekly_period_runs_monday_to_sunday(self):
        self.assertEqual(SERVICE.period_bounds("weekly", "2026-12-17"), ("2026-12-14", "2026-12-20"))
        self.assertEqual(SERVICE.period_bounds("weekly", "2026-12-14"), ("2026-12-14", "2026-12-20"))
        self.assertEqual(SERVICE.period_bounds("weekly", "2026-12-20"), ("2026-12-14", "2026-12-20"))

    def test_monthly_period_handles_month_lengths(self):
        self.assertEqual(SERVICE.period_bounds("monthly", "2028-02-10"), ("2028-02-01", "2028-02-29"))
        self.assertEqual(SERVICE.period_bounds("monthly", "2026-12-31"), ("2026-12-01", "2026-12-31"))

    def test_previous_period(self):
        self.assertEqual(SERVICE.previous_bounds("weekly", "2026-12-14"), ("2026-12-07", "2026-12-13"))
        self.assertEqual(SERVICE.previous_bounds("monthly", "2026-01-01"), ("2025-12-01", "2025-12-31"))

    def test_unknown_period_is_an_error(self):
        with self.assertRaises(ValueError):
            SERVICE.period_bounds("yearly", "2026-12-17")


class TestReportBuilding(unittest.TestCase):
    def setUp(self):
        self.series = {"2026-03-02": metrics(8000, 30, 2000, 8.0, 70.0),
                       "2026-03-04": metrics(4000, 0, 1000, 6.0),
                       "2026-03-06": metrics(6000, 30, 1500, 7.0, 69.0)}
        self.prev = {"2026-02-23": metrics(2000, 0, 500, 6.0), "2026-02-25": metrics(4000, 10, 1000, 7.0)}
        self.report = SERVICE.build_report("weekly", "2026-03-02", "2026-03-08", rows_for(self.series),
                                           rows_for(self.prev, "2026-02-23", "2026-03-01"))

    def metric(self, key):
        return next(m for m in self.report["metrics"] if m["key"] == key)

    def test_totals_and_daily_averages_count_days_with_records(self):
        steps = self.metric("steps")
        self.assertEqual((steps["total"], steps["average"]), (18000, 6000))
        sleep = self.metric("sleep")
        self.assertEqual(sleep["average"], 7.0)

    def test_comparison_with_the_previous_period(self):
        steps = self.metric("steps")
        self.assertEqual((steps["previous_average"], steps["change"]), (3000, "Increase"))
        self.assertEqual(self.metric("sleep")["change"], "Increase")

    def test_best_and_worst_day_and_average_score(self):
        self.assertEqual(self.report["best_day"]["date"], "2026-03-02")
        self.assertEqual(self.report["worst_day"]["date"], "2026-03-04")
        self.assertGreater(self.report["best_day"]["score"], self.report["worst_day"]["score"])
        self.assertIsNotNone(self.report["average_wellness"])

    def test_days_each_target_was_met(self):
        self.assertEqual(self.report["days_met"]["steps"], 1)
        self.assertEqual(self.report["days_met"]["water"], 1)

    def test_weight_change_in_the_period(self):
        self.assertEqual(self.report["weight"], {"first": 70.0, "last": 69.0, "change": -1.0})

    def test_one_weight_record_gives_no_change(self):
        single = {"2026-03-02": metrics(100, weight=70.0)}
        report = SERVICE.build_report("weekly", "2026-03-02", "2026-03-08", rows_for(single))
        self.assertIsNone(report["weight"])

    def test_summary_sentences_are_rule_based(self):
        text = " ".join(self.report["summary"])
        self.assertIn("Your average sleep rose from 6.5 to 7 h.", text)
        self.assertIn("best day was 2026-03-02", text)

    def test_unchanged_and_decrease_wording(self):
        same = SERVICE.build_report("weekly", "2026-03-02", "2026-03-08", rows_for(self.series),
                                    rows_for(self.series, "2026-03-02", "2026-03-08"))
        self.assertTrue(all(m["change"] == "Unchanged" for m in same["metrics"] if m["average"] is not None))
        quiet = {"2026-03-03": metrics(1000, 0, 500, 5.0)}
        less = SERVICE.build_report("weekly", "2026-03-02", "2026-03-08", rows_for(quiet), rows_for(self.series))
        self.assertEqual(next(m for m in less["metrics"] if m["key"] == "steps")["change"], "Decrease")

    def test_no_data_message(self):
        report = SERVICE.build_report("weekly", "2026-03-02", "2026-03-08", rows_for({}))
        self.assertTrue(report["no_data"])
        self.assertEqual(report["message"], "No data available")
        self.assertIn("No data available", SERVICE.report_to_text(report))

    def test_report_without_a_previous_period(self):
        report = SERVICE.build_report("weekly", "2026-03-02", "2026-03-08", rows_for(self.series))
        self.assertIsNone(report["wellness_change"])
        self.assertTrue(all(m["change"] is None for m in report["metrics"]))

    def test_text_export(self):
        text = SERVICE.report_to_text(self.report)
        for part in ("Weekly progress report", "Period: 2026-03-02 to 2026-03-08", "Steps", "Summary:",
                     "not a medical assessment"):
            self.assertIn(part, text)


class TestChartService(unittest.TestCase):
    def rows(self, count=7):
        series = {f"2026-03-{d:02d}": metrics(5000 + d * 100, 20, 1500, 7.0, 70.0 - d * 0.1)
                  for d in range(1, count + 1)}
        return CALC.day_rows("2026-03-01", f"2026-03-{count:02d}", series, TARGETS)

    def test_every_metric_draws_a_png(self):
        for metric in config.CHART_METRICS:
            png, message = SERVICE.make_chart(metric, 7, self.rows())
            self.assertTrue(png.startswith(PNG), metric)
            self.assertIsNone(message)

    def test_not_enough_data_gives_a_message_not_a_chart(self):
        one_day = CALC.day_rows("2026-03-01", "2026-03-01", {"2026-03-01": metrics(5000)}, TARGETS)
        png, message = SERVICE.make_chart("steps", 7, one_day)
        self.assertIsNone(png)
        self.assertIn("Not enough data", message)

    def test_weight_needs_two_weight_records(self):
        series = {"2026-03-01": metrics(5000, weight=70.0), "2026-03-02": metrics(5000)}
        rows = CALC.day_rows("2026-03-01", "2026-03-02", series, TARGETS)
        self.assertIsNone(SERVICE.make_chart("weight", 7, rows)[0])

    def test_bar_charts_fill_missing_days_with_zero(self):
        series = {"2026-03-01": metrics(5000), "2026-03-05": metrics(6000)}
        rows = CALC.day_rows("2026-03-01", "2026-03-07", series, TARGETS)
        points, real = SERVICE.chart_points("steps", rows)
        self.assertEqual([v for _, v in points], [5000, 0, 0, 0, 6000, 0, 0])
        self.assertEqual(real, 2)

    def test_unknown_metric(self):
        with self.assertRaises(ValueError):
            SERVICE.make_chart("mood", 7, self.rows())


class TestReportController(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        self.week_end = last_sunday()
        load_fixture(self.s, "previous_week.json", end=self.week_end - timedelta(days=7))
        load_fixture(self.s, "sample_week.json", end=self.week_end)

    def report(self, kind="weekly", anchor=None):
        return self.s.insight.build_report(kind, anchor or self.week_end.isoformat())

    def test_weekly_report_of_the_fixture_week(self):
        report = self.report().data["report"]
        steps = next(m for m in report["metrics"] if m["key"] == "steps")
        self.assertEqual((report["days_counted"], steps["total"], steps["average"]), (7, 46200, 7700))
        self.assertEqual(report["weight"]["change"], -1.2)
        self.assertEqual(report["days_met"]["steps"], 4)

    def test_it_compares_with_the_previous_week(self):
        report = self.report().data["report"]
        steps = next(m for m in report["metrics"] if m["key"] == "steps")
        self.assertEqual((steps["previous_average"], steps["change"]), (4000, "Increase"))
        self.assertEqual(report["wellness_change"], "Increase")

    def test_any_day_of_the_week_gives_the_same_report(self):
        monday = (self.week_end - timedelta(days=6)).isoformat()
        self.assertEqual(self.report(anchor=monday).data["report"]["start"], monday)

    def test_a_period_with_no_records(self):
        result = self.report(anchor="2001-03-14")
        self.assertTrue(result.data["report"]["no_data"])
        self.assertEqual(result.data["report"]["message"], "No data available")

    def test_monthly_report_exists_for_the_month_of_the_fixture(self):
        result = self.report("monthly")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["report"]["kind"], "monthly")

    def test_invalid_input(self):
        self.assertFalse(self.s.insight.build_report("yearly", "").ok)
        self.assertFalse(self.s.insight.build_report("weekly", "bad").ok)
        self.assertFalse(self.s.insight.build_report("weekly", day(3)).ok)

    def test_text_export_has_a_file_name(self):
        result = self.s.insight.report_text("weekly", self.week_end.isoformat())
        self.assertTrue(result.data["filename"].endswith(".txt"))
        self.assertIn("Weekly progress report", result.data["text"])

    def test_other_users_do_not_see_these_records(self):
        other = self.stack()
        self.assertTrue(other.insight.build_report("weekly", self.week_end.isoformat()).data["report"]["no_data"])


class TestChartController(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        load_fixture(self.s)

    def test_every_metric_and_range_makes_a_png(self):
        for metric in config.CHART_METRICS:
            for days in config.CHART_RANGES:
                result = self.s.insight.build_chart(metric, str(days))
                self.assertTrue(result.ok, (metric, days, result.message))
                self.assertTrue(result.data["png"].startswith(PNG))
                self.assertTrue(result.data["filename"].endswith(".png"))

    def test_invalid_metric_or_range(self):
        self.assertFalse(self.s.insight.build_chart("mood", "7").ok)
        for days in ("10", "0", "abc", "91", ""):
            self.assertFalse(self.s.insight.build_chart("steps", days).ok, days)

    def test_a_new_user_gets_a_message_instead_of_a_chart(self):
        fresh = self.stack()
        fresh.complete_profile()
        fresh.health.save_steps("", "5000")
        result = fresh.insight.build_chart("steps", "7")
        self.assertFalse(result.ok)
        self.assertIn("Not enough data", result.message)


if __name__ == "__main__":
    unittest.main()
