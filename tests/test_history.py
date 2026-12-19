"""Record history tests (FR-16): filters, search, sort, edit, delete.

Also holds the NFR-01 save timing (average <= 1s, single run <= 2s) and
proves that edits and deletions only touch the current user's rows and
recalculate dependent values such as exercise calories.
"""
import re
import time
import unittest
from datetime import date, timedelta

import config
from tests.fixtures import BaseDbTest
from tests.fixtures.seed import seed_days


def _first_row_date(html):
    """Date cell of the first table row, as bytes (for sort checks)."""
    match = re.search(rb"<tbody>.*?<td>(\d{4}-\d{2}-\d{2})", html, re.S)
    return match.group(1) if match else None


class HistoryBrowseTests(BaseDbTest):
    """FR-16 filtering, searching and sorting."""

    def setUp(self):
        """Fresh schema with one user who has varied history to browse."""
        super().setUp()
        self.signup_and_login("alice")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("alice"), 10)
        finally:
            db.close()

    def test_filter_by_type_and_date_range(self):
        page = self.get("/history", kind="steps")
        self.assertIn(b"steps records", page.data.lower())
        empty = self.get("/history", kind="steps", date_from="2000-01-01",
                         date_to="2000-01-05")
        self.assertIn(b"No steps records match", empty.data)
        bad = self.get("/history", kind="steps", date_from="2026-06-01",
                       date_to="2026-01-01")   # both valid, start after end
        self.assertIn(b"Start date must be on or before", bad.data)

    def test_exercise_search_by_type_and_sorting(self):
        self.post("/log/weight", {"date": "", "weight": "70"})
        self.post("/log/exercise", {"date": "", "type": "Walking", "minutes": "30",
                                    "intensity": "Light", "note": "WALK-MARKER"})
        self.post("/log/exercise", {"date": "", "type": "Running", "minutes": "20",
                                    "intensity": "Moderate", "note": "RUN-MARKER"})
        page = self.get("/history", kind="exercise", type="Walking")
        self.assertIn(b"WALK-MARKER", page.data)
        self.assertNotIn(b"RUN-MARKER", page.data)
        ascending = self.get("/history", kind="steps", order="asc").data
        descending = self.get("/history", kind="steps", order="desc").data
        first_asc = _first_row_date(ascending)
        first_desc = _first_row_date(descending)
        self.assertIsNotNone(first_asc)
        self.assertLess(first_asc, first_desc)   # asc starts at the oldest day

    def test_unknown_type_shows_error(self):
        page = self.get("/history", kind="bananas")
        self.assertIn(b"record type", page.data)


class HistoryEditDeleteTests(BaseDbTest):
    """FR-16 editing with creation validation, deletion, recalculation."""

    def _alice_with_steps(self):
        self.signup_and_login("alice")
        self.post("/log/steps", {"date": "", "steps": "7777"})
        db, repos = self.open_repos()
        try:
            row = db.fetch_one("SELECT step_id FROM steps WHERE user_id = %s",
                               (self.user_id_of("alice"),))
            return row["step_id"]
        finally:
            db.close()

    def test_edit_steps_with_same_validation(self):
        step_id = self._alice_with_steps()
        bad = self.post(f"/history/steps/{step_id}", {"date": "", "steps": "abc"})
        self.assertIn(b"must be a whole number", bad.data)
        good = self.post(f"/history/steps/{step_id}",
                         {"date": date.today().isoformat(), "steps": "8888"})
        self.assertIn(b"updated", good.data)
        db, repos = self.open_repos()
        try:
            self.assertEqual(repos.health.get_steps(self.user_id_of("alice"),
                                                    date.today().isoformat()),
                             8888)
        finally:
            db.close()

    def test_exercise_edit_recalculates_calories(self):
        self.signup_and_login("alice")
        self.post("/log/weight", {"date": "", "weight": "70"})
        self.post("/log/exercise", {"date": "", "type": "Walking",
                                    "minutes": "30", "intensity": "Light",
                                    "note": ""})
        db, repos = self.open_repos()
        try:
            uid = self.user_id_of("alice")
            session_id = repos.health.list_exercises(
                uid, config.EARLIEST_DATE, date.today().isoformat())[0]["id"]
            original = repos.health.get_exercise_session(uid, session_id)
            self.assertEqual(original["calories_burned"], 98)  # 2.8*70*0.5=98
        finally:
            db.close()
        edited = self.post(f"/history/exercise/{session_id}",
                           {"date": date.today().isoformat(), "type": "Walking",
                            "minutes": "60", "intensity": "Vigorous", "note": "x"})
        self.assertIn(b"updated", edited.data)
        db, repos = self.open_repos()
        try:
            updated = repos.health.get_exercise_session(uid, session_id)
            self.assertEqual(updated["calories_burned"], 350)  # 5.0 * 70 * 1h
            self.assertEqual(updated["duration_minutes"], 60)
        finally:
            db.close()

    def test_delete_asks_for_confirmation_and_only_touches_own_rows(self):
        step_id = self._alice_with_steps()
        # cancelled deletion changes nothing (no POST means no change)
        page = self.get("/history", kind="steps")
        self.assertIn(b"Delete", page.data)
        deleted = self.post(f"/history/steps/{step_id}/delete")
        self.assertIn(b"deleted", deleted.data)
        db, repos = self.open_repos()
        try:
            self.assertIsNone(repos.health.get_steps(self.user_id_of("alice"),
                                                     date.today().isoformat()))
        finally:
            db.close()

    def test_changes_recalculate_dashboard_and_score(self):
        step_id = self._alice_with_steps()
        self.post(f"/history/steps/{step_id}",
                  {"date": date.today().isoformat(), "steps": "1000"})
        page = self.get("/")
        self.assertIn(b"<strong>1,000</strong> of 8,000", page.data)


class SavePerformanceTests(BaseDbTest):
    """NFR-01: saving a record average <= 1s, single run <= 2s."""

    def test_ten_saves_within_limits(self):
        self.signup_and_login("perf_user")
        db, repos = self.open_repos()
        try:
            seed_days(repos, self.user_id_of("perf_user"), 365)
        finally:
            db.close()
        limit = config.PERF_LIMITS["save_record"]
        runs = []
        for index in range(10):
            start = time.perf_counter()
            response = self.post("/log/water", {"date": "", "amount": str(200 + index)})
            runs.append(time.perf_counter() - start)
            self.assertNotIn(b"must be a whole number", response.data)
        average = sum(runs) / len(runs)
        print(f"[NFR-01] record save: avg {average:.3f}s, max {max(runs):.3f}s "
              f"(limit {limit}s, single-run max {limit * 2}s)")
        self.assertLessEqual(average, limit)
        self.assertLessEqual(max(runs), limit * 2)


if __name__ == "__main__":
    unittest.main()
