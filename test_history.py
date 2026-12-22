"""Record history: filter, search, sort, edit and delete (FR-16)."""
import unittest

from tests.support import DatabaseTestCase, day, load_fixture

EXPECTED_COUNTS = {"steps": 6, "exercise": 5, "water": 11, "sleep": 6, "weight": 4}


class HistoryCase(DatabaseTestCase):
    def setUp(self):
        self.s = self.stack()
        load_fixture(self.s)

    def rows(self, **kwargs):
        result = self.s.history.list_history(**kwargs)
        self.assertTrue(result.ok, result.message)
        return result.data["rows"]

    def first(self, kind):
        return self.rows(kind=kind)[0]


class TestListing(HistoryCase):
    def test_all_types_together(self):
        self.assertEqual(len(self.rows()), sum(EXPECTED_COUNTS.values()))

    def test_filter_by_each_type(self):
        for kind, count in EXPECTED_COUNTS.items():
            self.assertEqual(len(self.rows(kind=kind)), count, kind)

    def test_filter_by_date_range(self):
        rows = self.rows(kind="steps", start_text=day(-1), end_text=day(0))
        self.assertEqual({r["date"] for r in rows}, {day(-1), day(0)})

    def test_sorting_by_date(self):
        newest = self.rows(kind="steps", order="newest")
        oldest = self.rows(kind="steps", order="oldest")
        self.assertEqual((newest[0]["date"], oldest[0]["date"]), (day(0), day(-6)))
        self.assertEqual([r["date"] for r in newest], sorted((r["date"] for r in newest), reverse=True))

    def test_search_looks_through_exercise_sessions_by_type(self):
        self.assertEqual(len(self.rows(search="run")), 1)
        self.assertEqual(len(self.rows(search="WALK")), 2)
        self.assertEqual(self.rows(search="swim"), [])
        self.assertEqual({r["kind"] for r in self.rows(search="a")}, {"exercise"})

    def test_search_wildcards_are_taken_literally(self):
        self.assertEqual(self.rows(search="%"), [])
        self.assertEqual(self.rows(search="_"), [])

    def test_rows_have_a_readable_summary(self):
        row = self.first("exercise")
        self.assertIn("min", row["summary"])
        self.assertIn("kcal", row["detail"])
        self.assertIn("kg", self.first("weight")["summary"])

    def test_invalid_filters(self):
        self.assertFalse(self.s.history.list_history(kind="bogus").ok)
        self.assertFalse(self.s.history.list_history(start_text="bad").ok)
        self.assertFalse(self.s.history.list_history(start_text=day(0), end_text=day(-3)).ok)
        self.assertFalse(self.s.history.list_history(end_text=day(2)).ok)


class TestEditing(HistoryCase):
    def edit(self, kind, record_id, **form):
        return self.s.history.update_record(kind, record_id, form)

    def test_edit_steps(self):
        row = self.first("steps")
        result = self.edit("steps", row["id"], date=row["date"], steps="1234")
        self.assertTrue(result.ok)
        self.assertEqual(self.s.history.get_record("steps", row["id"])["step_count"], 1234)

    def test_edit_uses_the_same_validation_as_creating(self):
        row = self.first("steps")
        result = self.edit("steps", row["id"], date=row["date"], steps="100001")
        self.assertFalse(result.ok)
        self.assertIn("steps", result.field_errors)
        self.assertEqual(self.s.history.get_record("steps", row["id"])["step_count"], 8200)
        self.assertFalse(self.edit("steps", row["id"], date=day(5), steps="10").ok)

    def test_a_date_that_already_has_a_record_is_refused(self):
        row = self.first("steps")
        result = self.edit("steps", row["id"], date=day(-1), steps="10")
        self.assertFalse(result.ok)
        self.assertIn("date", result.field_errors)

    def test_edit_exercise_recalculates_the_calories(self):
        row = self.first("exercise")
        weight = self.s.health_model.get_latest_weight(self.s.uid)
        result = self.edit("exercise", row["id"], date=row["date"], type="Running", minutes="45",
                           intensity="Vigorous", note="changed")
        self.assertTrue(result.ok)
        record = self.s.history.get_record("exercise", row["id"])
        self.assertEqual(record["calories_burned"], round(11.8 * weight * 0.75))
        self.assertEqual((record["type_name"], record["note"]), ("Running", "changed"))

    def test_edit_water_sleep_and_weight(self):
        water = self.first("water")
        self.assertTrue(self.edit("water", water["id"], date=water["date"], amount="123").ok)
        self.assertEqual(self.s.history.get_record("water", water["id"])["amount_ml"], 123)
        sleep = self.first("sleep")
        self.assertTrue(self.edit("sleep", sleep["id"], date=sleep["date"], mode="times",
                                  bed_time="23:00", wake_time="05:00").ok)
        changed = self.s.history.get_record("sleep", sleep["id"])
        self.assertEqual((changed["total_hours"], changed["status"]), (6.0, "Below target"))
        weight = self.first("weight")
        self.assertTrue(self.edit("weight", weight["id"], date=weight["date"], weight="67").ok)
        self.assertEqual(self.s.users.get_profile(self.s.uid)["weight_kg"], 67)  # latest weight follows

    def test_an_edit_updates_goals_and_streaks(self):
        self.s.insight.create_goal("total_steps", "10000", day(30))
        before = self.s.insight.list_goals().data["goals"][0]["completion_percentage"]
        row = self.first("steps")
        self.edit("steps", row["id"], date=row["date"], steps="9000")
        after = self.s.insight.list_goals().data["goals"][0]["completion_percentage"]
        self.assertEqual(before, 0)
        self.assertEqual(after, 8.0)  # 800 more steps than before the edit, of a 10,000 goal

    def test_an_exercise_edit_needs_a_weight(self):
        fresh = self.stack()
        fresh.complete_profile()
        fresh.health.save_exercise("", "Running", "30", "Light")
        row = fresh.history.list_history("exercise").data["rows"][0]
        fresh.db.execute("DELETE FROM weights WHERE user_id = %s", (fresh.uid,))
        fresh.db.execute("UPDATE users SET weight_kg = NULL WHERE user_id = %s", (fresh.uid,))
        result = fresh.history.update_record("exercise", row["id"], {
            "date": row["date"], "type": "Running", "minutes": "20", "intensity": "Light"})
        self.assertFalse(result.ok)
        self.assertTrue(result.data["needs_profile"])

    def test_unknown_record(self):
        self.assertFalse(self.edit("steps", 999999, date=day(), steps="1").ok)
        self.assertFalse(self.edit("bogus", 1, date=day()).ok)


class TestDeleting(HistoryCase):
    def test_delete_removes_only_that_record(self):
        row = self.first("water")
        self.assertTrue(self.s.history.delete_record("water", row["id"]).ok)
        self.assertIsNone(self.s.history.get_record("water", row["id"]))
        self.assertEqual(len(self.rows(kind="water")), EXPECTED_COUNTS["water"] - 1)

    def test_deleting_the_latest_weight_goes_back_to_the_one_before(self):
        row = self.first("weight")
        self.s.history.delete_record("weight", row["id"])
        self.assertEqual(self.s.users.get_profile(self.s.uid)["weight_kg"], 69.0)

    def test_streaks_are_recalculated(self):
        self.assertEqual(self.s.engagement.get_streaks().data["consistency"]["current"], 3)
        self.s.history.delete_record("steps", self.first("steps")["id"])
        for row in self.rows(kind="exercise"):
            if row["date"] == day(0):
                self.s.history.delete_record("exercise", row["id"])
        self.assertEqual(self.s.engagement.get_streaks().data["consistency"]["current"], 2)

    def test_earned_badges_are_kept_after_every_record_is_deleted(self):
        before = [b["name"] for b in self.s.engagement.get_badges().data["earned"]]
        self.assertIn("First Log", before)
        for row in self.rows():
            self.s.history.delete_record(row["kind"], row["id"])
        self.assertEqual(self.rows(), [])
        after = [b["name"] for b in self.s.engagement.get_badges().data["earned"]]
        self.assertEqual(before, after)

    def test_deleting_twice_fails_cleanly(self):
        row = self.first("steps")
        self.s.history.delete_record("steps", row["id"])
        self.assertFalse(self.s.history.delete_record("steps", row["id"]).ok)


class TestOwnership(HistoryCase):
    def test_another_user_cannot_read_edit_or_delete_my_records(self):
        row = self.first("steps")
        other = self.stack()
        other.complete_profile()
        self.assertIsNone(other.history.get_record("steps", row["id"]))
        self.assertFalse(other.history.update_record("steps", row["id"], {"date": row["date"], "steps": "1"}).ok)
        self.assertFalse(other.history.delete_record("steps", row["id"]).ok)
        self.assertEqual(self.s.history.get_record("steps", row["id"])["step_count"], 8200)


if __name__ == "__main__":
    unittest.main()
