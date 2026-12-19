# Requirements Traceability Checklist - SHFT (CSAI-203, Phase 5)

Every functional and non-functional requirement of the SRS and the Phase 5
outline, mapped to the code that implements it and the test that proves it.
Status is only **Done** when the implementation and its test both exist in
this repository.

## Functional requirements

| Req | Requirement (short) | Implemented in | Verified by |
|-----|---------------------|----------------|-------------|
| FR-01 | User Registration | `controllers/auth_controller.py::register`, `controllers/routes/auth.py` | `tests/test_auth_security.py::test_register_creates_account_with_default_targets`, `test_invalid_registration_names_each_field` |
| FR-02 | Secure Login and Logout | `controllers/auth_controller.py::login` | `test_wrong_password_shows_generic_error`, `test_sql_injection_strings_fail_to_log_in` |
| FR-03 | Profile Management (age, gender, height, weight, activity) | `auth_controller.py::get_profile`, `update_profile`, `controllers/routes/auth.py` | `tests/test_auth_security.py::test_invalid_profile_values_are_rejected` |
| FR-04 | Daily Step Logging (replace / add) | `health_controller.py::save_steps`, `routes/health.py` | `tests/test_history.py::test_edit_steps_with_same_validation`, `tests/test_dashboard.py` |
| FR-05 | Exercise Session Logging | `health_controller.py::save_exercise`, `routes/health.py` | `tests/test_history.py::test_exercise_edit_recalculates_calories` |
| FR-06 | Calorie Expenditure Estimation (MET) | `services/analytics.py::estimate_calories`, `health_controller.py::save_exercise` | `tests/test_calculations.py::CalorieTests` |
| FR-07 | Water Intake Tracking | `health_controller.py::save_water` | `tests/test_database_reliability.py::test_hundred_saved_records_match_input` |
| FR-08 | Sleep Duration Logging (times or hours) | `health_controller.py::save_sleep`, `validation.parse_sleep` | `tests/test_validation.py::SleepParsingTests`, `tests/test_calculations.py::SleepRuleTests` |
| FR-09 | Weight Tracking and BMI Calculation | `health_controller.py::save_weight`, `services/analytics.py::calculate_bmi`, `bmi_category` | `tests/test_calculations.py::BmiTests` |
| FR-10 | Customizable Daily Targets (and day summary) | `insight_controller.py::save_targets`, `get_day_summary`, `routes/home.py` | `tests/test_dashboard.py` |
| FR-11 | Goals: CRUD, % complete, Completed/Expired | `goal_controller.py`, `services/goals.py` | `tests/test_goals.py` (12 tests) |
| FR-12 | Wellness Score 0-100 (30/25/20/25) | `services/wellness.py` | `tests/test_wellness.py` (11 tests) |
| FR-13 | Main dashboard | `routes/home.py`, `views/insight/dashboard.html` | `tests/test_dashboard.py` |
| FR-14 | Weekly / monthly reports + text download | `report_controller.py`, `services/reports.py` | `tests/test_reports_charts.py::ReportMathTests` + HTTP tests |
| FR-15 | Charts 7 / 30 / 90 days (server-side SVG) | `chart_controller.py`, `services/charts.py` | `tests/test_reports_charts.py::ChartRenderingTests` + HTTP tests |
| FR-16 | History list / filter / search / sort / edit / delete | `history_controller.py`, `routes/history.py` | `tests/test_history.py` (8 tests) |
| FR-17 | Reminders: 24 h clock, repeats, 30 s poll, Done/Snooze | `reminder_controller.py`, `routes/reminders.py`, `views/static/app.js` | `tests/test_reminders.py` (10 tests) |
| FR-18 | Streaks + milestones 3/7/14/30/60 | `services/streaks.py`, `progress_controller.py` | `tests/test_streaks_badges.py` (streak classes) |
| FR-19 | Badges (7 rules), awarded once | `services/badges.py`, `progress_controller.award_badges` | `tests/test_streaks_badges.py::BadgeRuleTests`, `BadgeHttpTests` |
| FR-20 | Daily challenge + up to 3 suggestions | `challenge_controller.py`, `services/challenge.py` | `tests/test_challenges.py` (18 tests) |

## Non-functional requirements

| Req | Requirement (short) | Implemented in | Verified by |
|-----|---------------------|----------------|-------------|
| NFR-01 | Performance: save <=1 s, dashboard <=2 s, report/chart <=3 s, start <=5 s | indexed queries, per-request controllers; budgets in `config.PERF_LIMITS` | `test_history::test_ten_saves_within_limits`, `test_dashboard::test_dashboard_ten_runs_within_limits`, `test_reports_charts::ReportChartPerformanceTests`, `test_auth_security::test_start_to_login_screen_within_limit` (10 timed runs each) |
| NFR-02 | Security: salted per-user hashes, parameterised SQL, 5-attempt / 5-min lockout | `auth_controller` (werkzeug hashes), all SQL through repositories with `%s` params, lockout fields on `users` | `tests/test_auth_security.py` (all checks) |
| NFR-03 | Usability: clear messages, confirmations, responsive layout | `controllers/result.py`, `views/macros.html`, `views/static/style.css`, `views/common.show_status` | `tests/test_validation.py::test_messages_name_the_field_and_range` + every HTTP test asserting messages |
| NFR-04 | Reliability: crash-safe saves, 3 kept backups, restore | `db_manager.py` (transactions, atomic backup files, keep-3) | `tests/test_database_reliability.py` (integrity, invalid input, backup/restore, SIGKILL) |
| NFR-05 | Maintainability: >=5 modules, 100% docstrings, functions <=50 lines, >=3 tests per calculation | all packages under `controllers/`, `services/`, `repositories/`, `views/` | `scripts/code_quality.py` (run in CI) + `tests/` (12 scripts, 161 test methods) |

## Phase 5 deliverables

| Deliverable | Location |
|-------------|----------|
| Source (main/master compatible) | this repository, branch `arena/6bf59aa1-csai-203-project` |
| Dockerfile | `Dockerfile` (+ `.dockerignore`, `docker-compose.yml` for the DB) |
| GitHub Actions CI | `.github/workflows/ci.yml` (MySQL 8.4 service, code quality, 12 test scripts, image build) |
| 12 unit test scripts + fixtures | `tests/test_*.py`, `tests/fixtures/` |
| DB / seed / config artifacts | `database/schema.sql`, `database/reference_data.sql`, `seed_data.py`, `.env.example`, `requirements.txt` |
| Final report (PDF) | `FinalReport.pdf` |
| README | `README.md` |
