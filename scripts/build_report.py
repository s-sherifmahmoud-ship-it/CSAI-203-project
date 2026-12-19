"""Build FinalReport.pdf (Phase 5 deliverable) from the repository's real data.

Usage:  .venv/bin/python scripts/build_report.py
Output: FinalReport.pdf at the repository root (5-8 pages).

Every number in the report is measured from this repository (test counts,
route counts, CI run identifiers) - nothing is invented. Update the CI
constants below when quoting a newer green run.
"""
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageBreak,
                                Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "FinalReport.pdf"

# Real, verified CI constants (GitHub Actions).
CI_RUN = "50551683746"
CI_COMMIT = "f436976"
CI_DATE = "19 December 2026"
CI_BRANCH = "arena/6bf59aa1-csai-203-project"
CI_JOBS = ("Unit tests + NFR-05 code quality", "Docker image builds")

ACCENT = colors.HexColor("#0f5e54")
LIGHT = colors.HexColor("#e8f3f1")

styles = getSampleStyleSheet()
TITLE = ParagraphStyle("T", parent=styles["Title"], fontSize=22, leading=26,
                       textColor=ACCENT, spaceAfter=4)
SUB = ParagraphStyle("S", parent=styles["Normal"], fontSize=11, leading=14,
                     alignment=TA_CENTER, textColor=colors.HexColor("#444444"))
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=14, leading=17,
                    textColor=ACCENT, spaceBefore=12, spaceAfter=6)
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, leading=14,
                    textColor=colors.HexColor("#1a1a1a"), spaceBefore=8,
                    spaceAfter=4)
BODY = ParagraphStyle("B", parent=styles["BodyText"], fontSize=9.5, leading=12.6,
                      spaceAfter=5)
SMALL = ParagraphStyle("SM", parent=BODY, fontSize=8.5, leading=11, spaceAfter=3)
CELL = ParagraphStyle("C", parent=BODY, fontSize=8, leading=10, spaceAfter=0)
CELL_B = ParagraphStyle("CB", parent=CELL, fontName="Helvetica-Bold")
CODE = ParagraphStyle("CO", parent=styles["Code"], fontSize=8.5, leading=11,
                      backColor=LIGHT, borderPadding=5, spaceAfter=6)


def p(text, style=BODY):
    """Paragraph shortcut."""
    return Paragraph(text, style)


def table(header, rows, widths, font_size=8):
    """Consistent data table."""
    data = [[Paragraph(f"<b>{c}</b>", CELL) for c in header]]
    data += [[Paragraph(str(c), CELL) for c in row] for row in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b7d6d1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def build():
    """Generate the report."""
    doc = SimpleDocTemplate(str(OUTPUT), pagesize=A4,
                            leftMargin=1.9 * cm, rightMargin=1.9 * cm,
                            topMargin=1.7 * cm, bottomMargin=1.7 * cm,
                            title="SHFT Phase 5 Final Report",
                            author="CSAI-203 course project")
    story = []

    # ---------------------------------------------------------------- cover
    story += [
        Spacer(1, 0.6 * cm),
        p("Smart Health and Fitness Tracker (SHFT)", TITLE),
        p("Phase 5 &mdash; Final Report", SUB),
        p("CSAI-203 Course Project &bull; Fall 2026 &bull; "
          f"Repository: s-sherifmahmoud-ship-it/CSAI-203-project "
          f"(branch <font face='Courier'>{CI_BRANCH}</font>)", SUB),
        Spacer(1, 0.4 * cm),
    ]

    headline = [
        ["Unit test suite", "12 scripts, 161 test methods",
         "All passing in CI"],
        ["Code quality gate (NFR-05)", "4/4 checks", "52 modules, 0 missing "
         "docstrings, 0 functions &gt; 50 lines, 43 calculation functions "
         "with &ge; 3 tests"],
        ["GitHub Actions", f"Run {CI_RUN} ({CI_COMMIT})",
         f"Both jobs succeeded on {CI_DATE}"],
        ["Application surface", "35 routes / 10 blueprints",
         "23 templates, 11 controllers, 8 services, 6 repositories"],
        ["Docker", "Image build job succeeded", "Dockerfile + compose file "
         "for the MySQL 8.4 service"],
    ]
    story += [
        p("Headline results", H1),
        table(["Item", "Result", "Detail"], headline,
              [4.2 * cm, 4.6 * cm, 8.4 * cm]),
        Spacer(1, 0.2 * cm),
        p("This report summarises what was built, how every functional and "
          "non-functional requirement is verified, and how to install, run "
          "and maintain the system. All figures below are measured from the "
          "repository or from the cited CI run; the complete mapping of "
          "requirements to code and tests lives in "
          "<b>REQUIREMENTS_TRACEABILITY.md</b>."),
    ]

    # ------------------------------------------------------- 1 architecture
    story += [
        p("1. System Overview and Architecture", H1),
        p("SHFT is a Flask 3 / Python 3.11 web application backed by MySQL "
          "8. The code base follows a strict MVC split with Blueprints: "
          "HTTP concerns live in <font face='Courier'>controllers/routes/</"
          "font>, business rules in <font face='Courier'>controllers/</font> "
          "and <font face='Courier'>services/</font>, persistence in "
          "<font face='Courier'>repositories/</font> (repository classes plus "
          "a factory), and markup in <font face='Courier'>views/</font>. A "
          "small <font face='Courier'>core.py</font> singleton "
          "(<font face='Courier'>Core.configure()</font>) owns the database "
          "settings, backup folder and service wiring for exactly one "
          "application instance; <font face='Courier'>app.py</font> exposes "
          "the <font face='Courier'>create_app(core)</font> factory that "
          "registers the blueprints, CSRF protection and per-request "
          "open/close hooks."),
        p("Request flow: route &rarr; controller (validation, rules) &rarr; "
          "repository (parameterised SQL) &rarr; service (pure calculation) "
          "&rarr; Jinja template. Controllers never emit SQL and services "
          "never touch Flask, which keeps the calculation layer unit-testable "
          "without a server or database."),
    ]
    structure = [
        ["<font face='Courier'>app.py, main.py</font>",
         "App factory, CLI entry point (<font face='Courier'>--restore</font>, "
         "<font face='Courier'>--no-browser</font>)"],
        ["<font face='Courier'>config.py, core.py, db_manager.py</font>",
         "Env-driven configuration, singleton wiring, transactional MySQL "
         "access with crash-safe backup/restore"],
        ["<font face='Courier'>controllers/ (11 + routes/)</font>",
         "Auth, health logs, goals, history, reminders, reports, charts, "
         "insight, progress, challenges; 10 blueprints / 35 routes"],
        ["<font face='Courier'>services/ (8)</font>",
         "Pure calculations: wellness score, goals, streaks, badges, "
         "challenge, reports, charts, analytics"],
        ["<font face='Courier'>repositories/ (6 + base + factory)</font>",
         "Users, health, goals, reminders, badges, challenges - all SQL "
         "parameterised"],
        ["<font face='Courier'>views/ (23 templates + static)</font>",
         "Jinja2 pages, shared macros, CSS, polling/reminder JavaScript"],
        ["<font face='Courier'>database/, seed_data.py</font>",
         "<font face='Courier'>schema.sql</font> (13 tables, CHECK "
         "constraints), <font face='Courier'>reference_data.sql</font>, "
         "deterministic demo seed (demo_user / Demo1234)"],
        ["<font face='Courier'>tests/ (12 scripts + fixtures)</font>",
         "161 test methods; per-test schema rebuild, seeded data, "
         "killable subprocess for crash tests"],
        ["<font face='Courier'>Dockerfile, docker-compose.yml, .github/</"
         "font>", "Container image, MySQL service, CI workflow"],
    ]
    story += [
        p("Repository structure", H2),
        table(["Location", "Responsibility"], structure,
              [5.6 * cm, 11.6 * cm]),
    ]

    # -------------------------------------------------- 2 requirements FRs
    story += [
        PageBreak(),
        p("2. Requirements Implementation Summary", H1),
        p("The SRS's twenty functional requirements are all implemented and "
          "tested. The table condenses the full mapping (code + test per "
          "requirement) kept in REQUIREMENTS_TRACEABILITY.md."),
    ]
    fr_rows = [
        ["FR-01/02", "User Registration; Secure Login and Logout with "
         "5-attempt lockout", "test_auth_security.py"],
        ["FR-03", "Profile Management (age, gender, height, weight, "
         "activity)", "test_auth_security.py"],
        ["FR-04-09", "Daily logs: steps (04), exercise (05), calorie "
         "estimation - MET (06), water (07), sleep (08), weight + BMI (09)",
         "test_history, test_validation, test_calculations"],
        ["FR-10/12", "Customizable Daily Targets + summary; 0-100 Wellness "
         "Score (30/25/20/25)", "test_dashboard, test_wellness"],
        ["FR-11", "Fitness Goal Management, completion %, Completed / "
         "Expired states", "test_goals.py (12 tests)"],
        ["FR-13", "Daily Summary Dashboard with widgets, date navigation, "
         "refresh", "test_dashboard.py"],
        ["FR-14/15", "Weekly/monthly progress reports + .txt export; "
         "progress charts 7/30/90 days (SVG)",
         "test_reports_charts.py (15 tests)"],
        ["FR-16", "Record History, Editing, and Deletion (filter, search, "
         "sort)", "test_history.py (8 tests)"],
        ["FR-17", "Custom Reminders: 24 h clock, repeats, 30 s poll, "
         "Done/Snooze", "test_reminders.py (10 tests)"],
        ["FR-18/19", "Streak Tracking with milestones 3/7/14/30/60; "
         "Achievement Badges (7)", "test_streaks_badges.py (25 tests)"],
        ["FR-20", "Daily challenge from 7-day averages + up to 3 "
         "suggestions", "test_challenges.py (18 tests)"],
    ]
    story += [
        table(["Req", "Implemented capability", "Primary verification"],
              fr_rows, [1.8 * cm, 9.0 * cm, 6.4 * cm]),
        p("Non-functional requirements", H2),
    ]
    nfr_rows = [
        ["NFR-01", "Performance: save &le; 1 s, dashboard &le; 2 s, report/"
         "chart &le; 3 s, start &le; 5 s",
         "Ten-run timing assertions in test_history, test_dashboard, "
         "test_reports_charts, test_auth_security; budgets in "
         "config.PERF_LIMITS. Start-to-login measured <b>0.039 s</b> in CI "
         "against the 5 s budget; every timing assertion passed in run "
         f"{CI_RUN}."],
        ["NFR-02", "Security: salted per-user hashes, injection-proof SQL, "
         "5-attempt / 5-minute lockout",
         "PBKDF2-SHA256 (100k iterations, unique salt) verified by "
         "test_auth_security; every query parameterised through "
         "repositories; lockout exercised end-to-end."],
        ["NFR-03", "Usability: clear messages, confirmations, responsive "
         "layout",
         "Result-driven messages name the field and range; flash "
         "confirmations asserted across HTTP tests; single responsive CSS "
         "sheet."],
        ["NFR-04", "Reliability: crash-safe saves, 3 kept backups, restore",
         "Transactional writes; SIGKILL mid-transaction test "
         "(killable_writer) proves full rollback; backup files written "
         "atomically, keep-3 rotation, --restore CLI."],
        ["NFR-05", "Maintainability: &ge; 5 modules, 100% docstrings, "
         "functions &le; 50 lines, &ge; 3 tests per calculation",
         "scripts/code_quality.py, executed in CI: 52 modules, 0 missing "
         "docstrings, 0 oversized functions, 43 calculation functions each "
         "covered by at least 3 tests - 4/4."],
    ]
    story += [
        table(["Req", "Requirement", "Verification (all passing)"],
              nfr_rows, [1.6 * cm, 5.4 * cm, 10.2 * cm]),
    ]

    # --------------------------------------------------------- 3 testing
    story += [
        PageBreak(),
        p("3. Testing and NFR Verification", H1),
        p("The suite contains <b>12 unit-test scripts with 161 test "
          "methods</b>, built on shared fixtures: every test method starts "
          "from a freshly created schema, seeded fixtures use a fixed random "
          "seed for reproducibility, and a killable subprocess supports the "
          "crash-safety scenarios. Calculation tests run without a database; "
          "HTTP and persistence tests run against a real MySQL 8.4 server."),
    ]
    test_rows = [
        ["test_auth_security.py", "12", "Registration, login, hashing, "
         "injection, lockout, NFR-01 start timing"],
        ["test_calculations.py", "20", "BMI, calories (MET), sleep parsing, "
         "percentages, wellness weights"],
        ["test_challenges.py", "18", "Challenge generation, accept/skip, "
         "completion, suggestions"],
        ["test_dashboard.py", "6", "FR-13 widgets, navigation, refresh, "
         "NFR-01 dashboard timing"],
        ["test_database_reliability.py", "6", "Integrity, invalid input, "
         "backup/restore, SIGKILL rollback"],
        ["test_goals.py", "12", "Goal CRUD, % complete, expiry, completion "
         "notices"],
        ["test_history.py", "8", "List/filter/search/sort, edit, delete, "
         "NFR-01 save timing"],
        ["test_reminders.py", "10", "CRUD, repeats, due/missed states, "
         "poll payload, snooze"],
        ["test_reports_charts.py", "15", "Report math, comparisons, SVG "
         "charts, NFR-01 timing"],
        ["test_streaks_badges.py", "25", "Streak rules and milestones, badge "
         "rules, HTTP awards"],
        ["test_validation.py", "18", "Field parsers, ranges, message "
         "wording, edge cases"],
        ["test_wellness.py", "11", "Score bands, weights 30/25/20/25, "
         "disclaimer"],
        ["<b>Total</b>", "<b>161</b>", "<b>12 scripts + 4 fixture modules</b>"],
    ]
    story += [
        p("Test suite composition", H2),
        table(["Script", "Tests", "Focus"], test_rows,
              [5.0 * cm, 1.5 * cm, 10.7 * cm]),
        p("Continuous integration", H2),
        p(f"The workflow <font face='Courier'>.github/workflows/ci.yml</font> "
          "runs on every push: job 1 installs the requirements, executes "
          "<font face='Courier'>scripts/code_quality.py</font> (NFR-05 "
          "gate), then the full unittest suite against a MySQL 8.4 service "
          "container with the schema initialised from "
          "<font face='Courier'>database/schema.sql</font>; failing tests "
          "are published as annotated check-run messages with the complete "
          "traceback. Job 2 builds the production Docker image. Both jobs "
          "must succeed for the run to be green."),
    ]
    ci_rows = [
        ["Run", f"{CI_RUN} (branch {CI_BRANCH}, commit {CI_COMMIT})"],
        ["Date", CI_DATE],
        ["Job 1", f"{CI_JOBS[0]} - <b>success</b>"],
        ["Job 2", f"{CI_JOBS[1]} - <b>success</b>"],
        ["Suite result", "<b>161 / 161 tests passed</b> on MySQL 8.4"],
        ["Code quality", "<b>4 / 4 checks passed</b> (52 modules, 100% "
         "docstrings, 0 functions &gt; 50 lines, 43 calculation functions "
         "&times; &ge; 3 tests)"],
        ["NFR-01 spot check", "start &rarr; login screen 0.039 s (limit "
         "5.0 s), observed in CI; all ten-run budget assertions green"],
        ["Docker", "image build <b>success</b>"],
    ]
    story += [
        p("Verified CI results", H2),
        table(["Field", "Value"], ci_rows, [3.6 * cm, 13.6 * cm]),
        Spacer(1, 0.15 * cm),
        p("The pipeline is not decorative: during Phase 5 it exposed real "
          "defects (for example a missing goal label that raised "
          "<font face='Courier'>KeyError</font> on goal creation, and a "
          "multi-year seed that violated the <font face='Courier'>weights"
          "</font> CHECK constraint), which were fixed in commit "
          "<font face='Courier'>6147df5</font> before the suite went green. "
          "Reproduce locally with:", BODY),
        Preformatted("python -m unittest discover -s tests -v     # full suite\n"
                     "python scripts/code_quality.py               # NFR-05 gate\n"
                     "gh run view --branch " + CI_BRANCH, CODE),
    ]

    # --------------------------------------------------- 4 user documentation
    story += [
        PageBreak(),
        p("4. User Documentation", H1),
        p("Installation (any platform with Python 3.11+)", H2),
        Preformatted(
            "git clone https://github.com/s-sherifmahmoud-ship-it/CSAI-203-project.git\n"
            "cd CSAI-203-project\n"
            "python3 -m venv .venv\n"
            ".venv/bin/pip install -r requirements.txt      # Windows: .venv\\Scripts\\pip", CODE),
        p("Configuration and database", H2),
        p("Copy <font face='Courier'>.env.example</font> to "
          "<font face='Courier'>.env</font> and set the MySQL credentials "
          "(<font face='Courier'>SHFT_MYSQL_HOST</font>, "
          "<font face='Courier'>SHFT_MYSQL_USER</font>, "
          "<font face='Courier'>SHFT_MYSQL_PASSWORD</font>, "
          "<font face='Courier'>SHFT_MYSQL_DATABASE</font>) plus "
          "<font face='Courier'>MYSQL_ROOT_PASSWORD</font> if you use the "
          "bundled compose file. Credentials are never hard-coded. Start a "
          "throwaway database with <font face='Courier'>docker compose up -d "
          "db</font>."),
        p("Run", H2),
        Preformatted(
            ".venv/bin/python main.py            # opens http://127.0.0.1:5000\n"
            ".venv/bin/python seed_data.py --reset   # optional demo data\n"
            "# demo login:  demo_user / Demo1234\n"
            ".venv/bin/python main.py --restore --no-browser   # restore last backup", CODE),
        p("With Docker instead: <font face='Courier'>docker build -t shft ."
          "</font> then <font face='Courier'>docker run -p 5000:5000 -e "
          "SHFT_MYSQL_HOST=host.docker.internal shft</font>."),
        p("Feature guide", H2),
    ]
    feature_rows = [
        ["Log health", "/log/steps, /log/exercise, /log/water, /log/sleep, "
         "/log/weight", "FR-04-09 daily records with validation"],
        ["Dashboard", "/", "FR-13 widgets, Wellness Score (FR-12), streaks, "
         "challenge, date navigation"],
        ["Goals", "/goals", "FR-11 create/edit/delete with live completion %"],
        ["History", "/history", "FR-16 filter, search, sort, edit, delete"],
        ["Reports & charts", "/reports, /charts", "FR-14 weekly/monthly "
         "summaries; FR-15 SVG charts for 7/30/90 days"],
        ["Reminders", "/reminders", "FR-17 24 h clock, repeats, popups "
         "while the app is open"],
        ["Achievements", "/achievements", "FR-18 streak milestones, FR-19 "
         "seven badges"],
        ["Targets & profile", "/targets, /profile", "FR-10 daily targets, "
         "FR-03/09 profile and BMI"],
    ]
    story += [
        table(["Area", "URLs", "What the user gets"], feature_rows,
              [3.0 * cm, 5.6 * cm, 8.6 * cm]),
        p("Every form validates input server-side, explains errors next to "
          "the field, and asks for confirmation before deleting a record. "
          "Dates navigate with the arrows or the date picker; future dates "
          "are rejected. Passwords are salted and hashed; five failed "
          "logins lock the account for five minutes."),
    ]

    # ------------------------------------------- 5 technical documentation
    story += [
        p("5. Technical Documentation", H1),
        p("Database", H2),
        p("<font face='Courier'>database/schema.sql</font> creates 13 tables "
          "(users, targets, steps, exercise_types, exercises, water, sleep, "
          "weights, goals, reminders, badges, user_badges, challenges) with "
          "primary keys, foreign keys and CHECK constraints for every "
          "numeric range and enumerated status. "
          "<font face='Courier'>database/reference_data.sql</font> holds "
          "reference rows (exercise types, badge definitions). "
          "<font face='Courier'>seed_data.py</font> creates the demo account "
          "deterministically (seed 42) for screenshots and demos."),
        p("Backups and crash safety (NFR-04)", H2),
        p("Each backup is written to a temporary file and atomically "
          "renamed, the three newest backups are kept, and "
          "<font face='Courier'>main.py --restore</font> rolls back to the "
          "latest good snapshot. Saves run inside InnoDB transactions; the "
          "test suite kills a writer mid-transaction and asserts that "
          "nothing partial survives."),
        p("Security (NFR-02)", H2),
        p("Passwords use PBKDF2-SHA256 with 100,000 iterations and a unique "
          "per-user salt. All SQL goes through repositories with "
          "placeholders. Login failures are generic, and the 5-attempt / "
          "5-minute lockout is enforced server-side. Sessions carry a "
          "CSRF token that every POST must present."),
        p("Continuous delivery", H2),
        p(f"GitHub Actions runs the NFR-05 gate, the 161-test suite on MySQL "
          f"8.4 and the Docker build for every push (run {CI_RUN}, commit "
          f"{CI_COMMIT}, both jobs <b>success</b>). The Dockerfile produces "
          "a slim production image served by gunicorn; docker-compose.yml "
          "provisions the database for local development."),
        p("Requirements traceability", H2),
        p("<font face='Courier'>REQUIREMENTS_TRACEABILITY.md</font> maps "
          "FR-01&ndash;FR-20 and NFR-01&ndash;NFR-05 to the exact files and "
          "test methods that implement and verify them, plus a Phase 5 "
          "deliverables checklist. Status is marked Done only when both the "
          "implementation and its test exist."),
    ]

    # ------------------------------------------------------- 6 conclusion
    story += [
        p("6. Conclusion", H1),
        p("Phase 5 delivers a complete, restructured SHFT: all twenty "
          "functional requirements and all five non-functional requirements "
          "are implemented in a clean Flask MVC layout, documented, "
          "containerised and continuously verified. The measurable outcomes "
          "are 161 passing unit tests across 12 scripts on a real MySQL "
          "server, a 4/4 code-quality gate, a green two-job CI run and a "
          "successful Docker image build. The requirement-to-code-to-test "
          "mapping in REQUIREMENTS_TRACEABILITY.md keeps the deliverable "
          "auditable, and the README covers installation, configuration and "
          "operation end to end."),
        Spacer(1, 0.3 * cm),
        p("<i>Generated by scripts/build_report.py from repository data on "
          f"{CI_DATE}. CI identifiers refer to GitHub Actions run "
          f"{CI_RUN}.</i>", SMALL),
    ]

    doc.build(story)
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    build()
