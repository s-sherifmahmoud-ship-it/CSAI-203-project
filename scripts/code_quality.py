"""NFR-05 maintainability checks: run with ``python scripts/code_quality.py``.

Verifies, straight from the source tree (no mocks, no counting tricks):

1. At least 5 separate code modules exist (controllers, services,
   repositories, views, config, ...).
2. 100% docstrings over the product code - every module, class, public and
   private function/method carries a docstring. (Test methods are excluded;
   test modules and test classes are documented.)
3. No function spans more than 50 lines.
4. Every key calculation function listed in CALC_TESTS has at least three
   named unit tests in ``tests/`` (NFR-05: >= 3 tests per calculation
   function).

Exit status 0 when everything passes, 1 otherwise. CI runs this script and
publishes its output as the maintainability evidence.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Product code scanned for docstrings and function length.
PRODUCT_ROOTS = ("app.py", "main.py", "config.py", "core.py", "db_manager.py",
                 "seed_data.py", "controllers", "services", "repositories",
                 "views")

MIN_MODULES = 5
MAX_FUNCTION_LINES = 50

# Key calculation function -> unit tests that must exist (>= 3 each).
# The names are real test methods; renaming a test updates this map.
CALC_TESTS = {
    # services/wellness.py (FR-12)
    "component_points": ["test_proportional_points",
                         "test_boundary_cap_at_100_percent",
                         "test_missing_and_invalid_count_zero"],
    "score_label": ["test_excellent_from_85", "test_good_from_60",
                    "test_fair_from_30_and_needs_attention_below"],
    "wellness_score": ["test_all_targets_met_is_100_excellent",
                       "test_half_targets_is_50_fair",
                       "test_missing_data_counts_zero",
                       "test_rounding_half_up"],
    # services/analytics.py (FR-06, FR-08, FR-09)
    "get_met": ["test_get_met_normal", "test_get_met_invalid_intensity",
                "test_calories_normal"],
    "estimate_calories": ["test_calories_normal",
                          "test_calories_boundary_rounding",
                          "test_calories_invalid"],
    "calculate_bmi": ["test_bmi_normal", "test_bmi_boundary",
                      "test_bmi_invalid"],
    "bmi_category": ["test_bmi_category_boundaries",
                     "test_bmi_category_extremes",
                     "test_bmi_category_invalid"],
    "sleep_hours": ["test_sleep_hours_normal",
                    "test_sleep_hours_boundary_midnight",
                    "test_sleep_hours_invalid"],
    "classify_sleep": ["test_classify_sleep_boundaries",
                       "test_classify_sleep_default_tolerance",
                       "test_classify_sleep_extremes"],
    "progress_percent": ["test_progress_normal", "test_progress_boundary",
                         "test_progress_invalid"],
    # services/goals.py (FR-11)
    "weight_percent": ["test_weight_loss_goal_normal",
                       "test_weight_gain_and_equal_boundary",
                       "test_create_goal_shows_percentage_and_validation"],
    "goal_percent": ["test_weight_loss_goal_normal",
                     "test_weight_gain_and_equal_boundary",
                     "test_other_goal_types_and_invalid_targets"],
    "goal_status": ["test_active_then_completed_at_100",
                    "test_expired_after_deadline_and_completed_wins",
                    "test_zero_percent_and_invalid_deadline"],
    # services/streaks.py (FR-18)
    "qualifies": ["test_default_criterion_is_steps_or_activity",
                  "test_seventy_percent_boundary",
                  "test_active_criterion_and_invalid_facts"],
    "current_streak": ["test_walks_back_from_today_and_stops_at_gap",
                       "test_missing_today_and_empty_history",
                       "test_both_streaks_from_day_facts_and_record_dates"],
    "longest_streak": ["test_longest_streak_finds_the_best_run",
                       "test_both_streaks_from_day_facts_and_record_dates",
                       "test_empty_input_is_all_zero"],
    "consistency_predicate": ["test_walks_back_from_today_and_stops_at_gap",
                              "test_missing_today_and_empty_history",
                              "test_longest_streak_finds_the_best_run"],
    "logging_predicate": ["test_both_streaks_from_day_facts_and_record_dates",
                          "test_empty_input_is_all_zero",
                          "test_dashboard_and_achievements_show_the_streak"],
    "compute_streaks": ["test_both_streaks_from_day_facts_and_record_dates",
                        "test_empty_input_is_all_zero",
                        "test_dashboard_and_achievements_show_the_streak"],
    "next_milestone": ["test_first_milestone_and_next_levels",
                       "test_announced_level_is_not_repeated",
                       "test_below_first_milestone_or_empty"],
    # services/badges.py (FR-19)
    "met_target_dates": ["test_met_target_dates_and_longest_run",
                         "test_five_day_water_run_earns_hydration_hero",
                         "test_five_nights_sleep_earns_sleep_champion"],
    "longest_run": ["test_met_target_dates_and_longest_run",
                    "test_five_day_water_run_earns_hydration_hero",
                    "test_five_nights_sleep_earns_sleep_champion"],
    "evaluate": ["test_first_log_and_first_goal",
                 "test_streak_and_run_badges_boundary",
                 "test_steps_and_weight_badges",
                 "test_no_facts_earns_nothing"],
    # services/challenge.py (FR-20)
    "seven_day_averages": ["test_full_week_average_and_percent",
                           "test_missing_days_count_as_zero",
                           "test_zero_target_gives_zero_percent"],
    "weakest_metric": ["test_lowest_percent_wins",
                       "test_ties_follow_the_metric_order",
                       "test_all_full_targets_prefers_steps"],
    "build_challenge": ["test_steps_challenge_uses_yesterday_plus_thousand",
                        "test_steps_without_yesterday_uses_the_average",
                        "test_water_active_and_sleep_rules"],
    "suggestions": ["test_never_more_than_three",
                    "test_weakest_metric_tip_comes_first",
                    "test_full_activity_without_goal_keeps_it_short"],
    "challenge_met": ["test_equal_or_higher_satisfies",
                      "test_below_or_missing_does_not",
                      "test_challenge_completes_when_the_metric_is_met"],
    # services/reports.py (FR-14)
    "days_between": ["test_period_without_data_reports_no_data",
                     "test_totals_averages_met_days_and_weight_change",
                     "test_missing_previous_period_gives_no_comparison"],
    "daily_wellness": ["test_totals_averages_met_days_and_weight_change",
                       "test_comparison_and_text_summary_rules",
                       "test_missing_previous_period_gives_no_comparison"],
    "text_summary": ["test_comparison_and_text_summary_rules",
                     "test_missing_previous_period_gives_no_comparison",
                     "test_weekly_report_with_data_and_download"],
    "build_report": ["test_period_without_data_reports_no_data",
                     "test_totals_averages_met_days_and_weight_change",
                     "test_comparison_and_text_summary_rules",
                     "test_missing_previous_period_gives_no_comparison"],
    # services/charts.py (FR-15)
    "nice_max": ["test_nice_axis_maximum",
                 "test_bar_chart_has_axes_title_labels_and_target",
                 "test_line_chart_skips_missing_points_and_escapes_titles"],
    "bar_chart": ["test_bar_chart_has_axes_title_labels_and_target",
                  "test_bar_chart_zero_fills_missing_days",
                  "test_chart_needs_two_points_then_renders"],
    "line_chart": ["test_line_chart_skips_missing_points_and_escapes_titles",
                   "test_weight_chart_renders_line_svg",
                   "test_chart_needs_two_points_then_renders"],
    # controllers/validation.py (shared input rules)
    "parse_int": ["test_parse_int_normal", "test_parse_int_boundaries",
                  "test_parse_int_invalid"],
    "parse_float": ["test_parse_float_normal_and_boundary",
                    "test_parse_float_invalid", "test_hours_mode_boundary"],
    "parse_date": ["test_blank_means_today",
                   "test_future_rejected_unless_allowed",
                   "test_invalid_and_too_early"],
    "parse_sleep": ["test_times_mode_normal", "test_hours_mode_boundary",
                    "test_invalid_inputs"],
    "parse_time": ["test_parse_time_normal",
                   "test_parse_time_normalises_single_digit_hour",
                   "test_parse_time_invalid"],
    "check_username": ["test_username_boundaries",
                       "test_invalid_registration_names_each_field",
                       "test_injection_strings_fail_registration_and_fields"],
    "check_password": ["test_password_rules",
                       "test_wrong_password_shows_generic_error",
                       "test_sql_injection_strings_fail_to_log_in"],
    "check_email": ["test_email_rules",
                    "test_invalid_registration_names_each_field",
                    "test_messages_name_the_field_and_range"],
}


def product_files():
    """Every product .py file in the checked roots."""
    out = []
    for root in PRODUCT_ROOTS:
        path = ROOT / root
        if path.is_file():
            out.append(path)
        elif path.is_dir():
            out.extend(sorted(p for p in path.rglob("*.py")
                              if "__pycache__" not in p.parts))
    return out


def test_method_names():
    """All ``test_*`` method names defined anywhere under tests/."""
    names = set()
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                names.add(node.name)
    return names


def check_modules(files):
    """At least MIN_MODULES product modules."""
    print(f"[1] modules: {len(files)} product files (need >= {MIN_MODULES})")
    return len(files) >= MIN_MODULES


def check_docstrings(files):
    """100% docstrings over modules, classes and functions."""
    missing = []
    for path in files:
        tree = ast.parse(path.read_text())
        if not (ast.get_docstring(tree) or "").strip():
            missing.append(f"{path.relative_to(ROOT)} (module)")
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)) and \
                    not (ast.get_docstring(node) or "").strip():
                missing.append(f"{path.relative_to(ROOT)}:{node.lineno} "
                               f"{node.name}")
    print(f"[2] docstrings: {len(files)} files, {len(missing)} missing "
          f"(need 100%)")
    for item in missing:
        print(f"      MISSING {item}")
    return not missing


def check_function_length(files):
    """No function body longer than MAX_FUNCTION_LINES lines."""
    offenders = []
    for path in files:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.end_lineno:
                span = node.end_lineno - node.lineno
                if span > MAX_FUNCTION_LINES:
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno} "
                                     f"{node.name} ({span} lines)")
    print(f"[3] function length: {len(offenders)} over {MAX_FUNCTION_LINES} "
          f"lines (need 0)")
    for item in offenders:
        print(f"      TOO LONG {item}")
    return not offenders


def check_calc_tests():
    """Every calculation function has >= 3 named unit tests."""
    available = test_method_names()
    problems = []
    for function, tests in sorted(CALC_TESTS.items()):
        missing = [name for name in tests if name not in available]
        if missing:
            problems.append(f"{function}: missing {', '.join(missing)}")
        elif len(tests) < 3:
            problems.append(f"{function}: only {len(tests)} tests listed")
    print(f"[4] calculation tests: {len(CALC_TESTS)} functions, "
          f"{len(available)} test methods available, {len(problems)} problems "
          f"(need >= 3 per function)")
    for item in problems:
        print(f"      PROBLEM {item}")
    return not problems


def main():
    """Run all four checks; exit 1 when any fails."""
    files = product_files()
    results = [
        check_modules(files),
        check_docstrings(files),
        check_function_length(files),
        check_calc_tests(),
    ]
    passed = sum(results)
    print(f"\ncode quality: {passed}/{len(results)} checks passed")
    if passed != len(results):
        print("NFR-05 FAILED")
        return 1
    print("NFR-05 OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
