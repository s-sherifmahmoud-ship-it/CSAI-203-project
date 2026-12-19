"""Daily summary dashboard tests (FR-13) and its NFR-01 timing budget.

The dashboard must be the main screen after login, show every required
widget for the selected date, move between dates, and refresh whenever a
record changes. The performance class seeds three years of daily records
(per the NFR-01 methodology) and times ten loads.
"""
import time
import unittest
from datetime import date, timedelta

import config
from tests.fixtures import BaseDbTest
from tests.fixtures.seed import seed_days


class DashboardContentTests(BaseDbTest):
    """FR-13 widgets, date navigation and refresh."""

    def test_dashboard_is_the_main_screen_after_login(self):
        self.signup_and_login("alice")
        page = self.get("/")
        self.assertEqual(page.status_code, 200)
        for text in (b"Dashboard", b"Steps", b"Active minutes", b"Water",
                     b"Sleep", b"Wellness Score", b"Streaks", b"Active goals",
                     b"Today's challenge", b"Quick actions", b"Weekly report"):
            self.assertIn(text, page.data, text)

    def test_date_navigation_and_future_rejection(self):
        self.signup_and_login("alice")
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.post("/log/steps", {"date": yesterday, "steps": "6543"})
        page = self.get("/", date=yesterday)
        self.assertIn(b"6,543", page.data)               # that day's widget
        self.assertIn(b"Previous", page.data)
        self.assertIn(b"Next", page.data)
        future = (date.today() + timedelta(days=3)).isoformat()
        page = self.get("/", date=future)                # clamped back to today
        self.assertIn(date.today().isoformat().encode(), page.data)

    def test_percentages_are_computed_against_targets(self):
        self.signup_and_login("alice")
        self.post("/log/steps", {"date": "", "steps": "4000"})   # 4000/8000
        page = self.get("/")
        self.assertIn(b"<strong>4,000</strong> of 8,000", page.data)
        # The hint is literal template text, so the apostrophe is NOT escaped.
        self.assertIn(b"50% of the day's target", page.data)

    def test_widgets_refresh_after_a_record_changes(self):
        self.signup_and_login("alice")
        before = self.get("/")
        self.assertNotIn(b"<strong>1,750</strong> of 2,000", before.data)
        self.post("/log/water", {"date": "", "amount": "1750"})
        after = self.get("/")
        self.assertIn(b"<strong>1,750</strong> of 2,000", after.data)

    def test_wellness_breakdown_and_disclaimer_shown(self):
        self.signup_and_login("alice")
        page = self.get("/")
        self.assertIn(b"How is this calculated?", page.data)
        self.assertIn(b"not a medical assessment", page.data)
        self.assertIn(b"Steps:", page.data)


class DashboardPerformanceTests(BaseDbTest):
    """NFR-01: dashboard load average <= 2s, no run above 2x (4s)."""

    def setUp(self):
        """Fresh schema plus one user with three years of daily records."""
        super().setUp()
        self.signup_and_login("perf_user")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("perf_user"), 1095)
        finally:
            db.close()

    def test_dashboard_ten_runs_within_limits(self):
        limit = config.PERF_LIMITS["dashboard"]
        runs = []
        for _ in range(10):
            start = time.perf_counter()
            response = self.get("/")
            runs.append(time.perf_counter() - start)
            self.assertEqual(response.status_code, 200)
        average = sum(runs) / len(runs)
        print(f"[NFR-01] dashboard load: avg {average:.3f}s, max {max(runs):.3f}s "
              f"(limit {limit}s, single-run max {limit * 2}s)")
        self.assertLessEqual(average, limit)
        self.assertLessEqual(max(runs), limit * 2)


if __name__ == "__main__":
    unittest.main()
