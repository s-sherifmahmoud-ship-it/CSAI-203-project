"""Unit tests for the Daily Wellness Score (FR-12, NFR-05).

Rules under test: fixed point weights (30/25/20/25), proportion to target
capped at 100%, missing data counts as zero, round-half-up total, band
labels at their exact boundaries, four-line breakdown and disclaimer.
Pure tests: no database required.
"""
import unittest

import config
from services.wellness import (component_points, score_label, wellness_score)

TARGETS = {"steps": 8000, "active_minutes": 30, "water_ml": 2000,
           "sleep_hours": 8.0}


class ComponentTests(unittest.TestCase):
    """component_points: proportion, cap and missing data."""

    def test_proportional_points(self):
        self.assertEqual(component_points(4000, 8000, 30), 15.0)

    def test_boundary_cap_at_100_percent(self):
        self.assertEqual(component_points(16000, 8000, 30), 30.0)  # 200% -> full
        self.assertEqual(component_points(8000, 8000, 30), 30.0)

    def test_missing_and_invalid_count_zero(self):
        self.assertEqual(component_points(None, 8000, 30), 0.0)
        self.assertEqual(component_points(100, 0, 30), 0.0)
        self.assertEqual(component_points(-10, 8000, 30), 0.0)


class ScoreTests(unittest.TestCase):
    """wellness_score: totals, rounding, breakdown and disclaimer."""

    def test_all_targets_met_is_100_excellent(self):
        result = wellness_score(8000, 30, 2000, 8.0, TARGETS)
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["label"], "Excellent")

    def test_half_targets_is_50_fair(self):
        result = wellness_score(4000, 15, 1000, 4.0, TARGETS)
        self.assertEqual(result["score"], 50)
        self.assertEqual(result["label"], "Fair")

    def test_missing_data_counts_zero(self):
        result = wellness_score(None, None, None, None, TARGETS)
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["label"], "Needs Attention")

    def test_rounding_half_up(self):
        # steps 1/3 -> 10, active 1/3 -> 8.33, water 1/3 -> 6.67, sleep 1/3 -> 8.33
        result = wellness_score(8000 // 3, 10, 2000 // 3, 8.0 / 3, TARGETS)
        self.assertEqual(result["score"], 33)  # 33.33 rounds to 33

    def test_breakdown_is_four_lines_with_disclaimer(self):
        result = wellness_score(8000, 30, 2000, 8.0, TARGETS)
        self.assertEqual(len(result["breakdown"]), 4)
        self.assertIn("Steps: 30 of 30 points", result["breakdown"][0])
        self.assertEqual(result["disclaimer"], config.WELLNESS_DISCLAIMER)
        self.assertIn("not a medical assessment", result["disclaimer"])


class LabelBoundaryTests(unittest.TestCase):
    """score_label: exact band edges 85 / 60 / 30."""

    def test_excellent_from_85(self):
        self.assertEqual(score_label(85), "Excellent")
        self.assertEqual(score_label(84), "Good")

    def test_good_from_60(self):
        self.assertEqual(score_label(60), "Good")
        self.assertEqual(score_label(59), "Fair")

    def test_fair_from_30_and_needs_attention_below(self):
        self.assertEqual(score_label(30), "Fair")
        self.assertEqual(score_label(29), "Needs Attention")
        self.assertEqual(score_label(0), "Needs Attention")


if __name__ == "__main__":
    unittest.main()
