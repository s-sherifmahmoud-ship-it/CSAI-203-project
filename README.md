# Smart Health and Fitness Tracker (SHFT)

A Flask + MySQL web application for logging daily health data, seeing a
0–100 Wellness Score, managing fitness goals, and staying motivated with
streaks, badges, reminders and a personalized daily challenge. Developed
for the CSAI-203 course project (Phase 5 deliverable).

---

## Features

**Tracking (FR-01 – FR-10)**
- Registration and login with salted password hashes, generic login
  errors and a 5-attempt / 5-minute lockout (FR-01, FR-02)
- Profile with age, gender, height, weight, activity level and BMI
  category (FR-03, FR-09)
- Daily logs: steps (replace/add), exercise with MET-based calories,
  water with quick-add, sleep (bed/wake times or hours), weight and BMI
  (FR-04 – FR-09; calorie estimation is FR-06)
- Daily summary with targets, progress bars and the Daily Wellness
  Score (fixed weights 30 / 25 / 20 / 25) (FR-10, FR-12)

**Motivation (FR-11, FR-17 – FR-20)**
- Fitness goals (weight, weekly exercise, total steps, nightly sleep)
  with completion %, Completed and Expired states (FR-11)
- Reminders on a 24-hour clock with daily/weekday repeats, a 30-second
  background poll, missed-while-closed list, Done and Snooze-10-minutes
  popups (FR-17)
- Consistency and logging streaks with milestones 3/7/14/30/60
  announced once per run (FR-18)
- Seven achievement badges, awarded once and never revoked (FR-19)
- Personalized daily challenge built from your 7-day averages (weakest
  metric first) plus up to three activity suggestions (FR-20)

**Insight (FR-13 – FR-16)**
- Main dashboard: metric cards, wellness breakdown, active goals,
  streaks, challenge, date navigation (FR-13)
- Weekly and monthly reports with totals, daily averages, days targets
  were met, best/worst day, previous-period comparison and a .txt
  download (FR-14)
- Pure-Python server-side SVG charts for 7 / 30 / 90 days, exportable
  as PNG from the browser (FR-15)
- History with type/date/search filters, sorting, edit and delete, all
  with validation (FR-16)

**Non-functional**
- NFR-01 performance budgets: save ≤ 1 s, dashboard ≤ 2 s,
  report/chart ≤ 3 s, start ≤ 5 s (asserted in tests)
- NFR-02 security: per-user salted hashes, parameterised SQL only,
  lockout after 5 failures in 5 minutes
- NFR-03 usability: every error names the field and the allowed range
- NFR-04 reliability: transactional saves, crash-safe JSON backups that
  keep the last 3, restore on start (`--restore`)
- NFR-05 maintainability: 50+ modules, 100 % docstrings, functions
  ≤ 50 lines, ≥ 3 tests per calculation function (checked by
  `scripts/code_quality.py`)

---

## Architecture

```
Flask MVC (Blueprints) - one request = one controller call
----------------------------------------------------------
views/            templates (Jinja2) + static CSS/JS - no SQL, no math
controllers/      routes/ (HTTP layer) + one controller per feature
services/         pure calculation modules (no Flask, no database)
repositories/     all SQL, parameterised, user-scoped
core.py           Core singleton: shared config + repositories + calc
db_manager.py     MySQL wrapper: transactions, backups, restore
config.py         settings from environment variables (never hard-coded)
app.py / main.py  application factory / command-line entry point
database/         schema.sql + reference_data.sql (MET values, badges)
seed_data.py      demo data generator (progress + challenge engine)
tests/            12 unittest scripts + fixtures (real MySQL)
```

---

## Requirements

- Python 3.11+
- MySQL 8.x (or MariaDB) - easiest via Docker:
  `docker compose up -d db`
- Or any MySQL server you already run (XAMPP works)

## Installation

```bash
git clone https://github.com/s-sherifmahmoud-ship-it/CSAI-203-project.git
cd CSAI-203-project

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip

cp .env.example .env                           # then edit the values
```

`.env` holds every secret (never commit it):

| Variable | Purpose |
|----------|---------|
| `SHFT_SECRET_KEY` | Flask session signing key |
| `SHFT_HOST` / `SHFT_PORT` | bind address (use `0.0.0.0` in Docker) |
| `SHFT_DATA_DIR` | backups + error log location |
| `SHFT_MYSQL_HOST/PORT/USER/PASSWORD/DATABASE` | database connection |
| `MYSQL_ROOT_PASSWORD` | root password for `docker compose up -d db` |

## Running

```bash
# 1. database (skip if you already run MySQL)
docker compose up -d db

# 2. the application
.venv/bin/python main.py            # opens http://127.0.0.1:5000
# Windows: .venv\Scripts\python main.py

# optional demo data (user demo_user / Demo1234)
.venv/bin/python seed_data.py --reset

# optional: restore the newest backup on start
.venv/bin/python main.py --restore --no-browser

# Docker alternative
docker build -t shft .
docker run -p 5000:5000 -e SHFT_MYSQL_HOST=host.docker.internal shft
```

The first start creates the schema and reference data automatically and
writes a startup backup (the last 3 are kept in `SHFT_data/backups/`).

## Tests

```bash
# full suite (needs MySQL; CI does this on every push)
SHFT_MYSQL_USER=root SHFT_MYSQL_PASSWORD=<root pw> \
SHFT_TEST_DATABASE=shft_test \
.venv/bin/python -m unittest discover -s tests -v

# NFR-05 code quality (no database needed)
.venv/bin/python scripts/code_quality.py
```

- 12 test scripts in `tests/` (see the table in each file's docstring)
- fixtures in `tests/fixtures/`: fresh schema per test method, CSRF
  helper, deterministic seed, SIGKILL subprocess for NFR-04
- `.github/workflows/ci.yml` runs code quality + the whole suite
  against a MySQL 8.4 service container and builds the Docker image

## Project structure

| Path | Contents |
|------|----------|
| `app.py`, `main.py` | Flask factory (CSRF, context, error pages) and CLI |
| `controllers/routes/` | Blueprints: auth, health, home, goals, reports, charts, history, reminders, achievements, challenges |
| `controllers/` | Feature controllers + `validation.py` |
| `services/` | wellness, goals, streaks, badges, challenge, reports, charts, analytics |
| `repositories/` | users, health, goals, reminders, badges, challenges + factory |
| `views/` | 22 templates, `macros.html`, `static/style.css`, `static/app.js` |
| `database/` | `schema.sql`, `reference_data.sql` |
| `tests/` | 12 unittest scripts + `fixtures/` |
| `scripts/code_quality.py` | NFR-05 checker used by CI |
| `REQUIREMENTS_TRACEABILITY.md` | FR/NFR → code → test checklist |
| `FinalReport.pdf` | Phase 5 report (testing, NFR verification, documentation) |

## Requirements traceability

See [`REQUIREMENTS_TRACEABILITY.md`](REQUIREMENTS_TRACEABILITY.md) for the
full FR-01 – FR-20 / NFR-01 – NFR-05 checklist mapping every requirement
to its implementation and test.

## Phase documents

- `Smart Health and Fitness Tracker - SRS (Phase 2) (_261104_092107.pdf`
- `phase 3 intro_261125_072921.pdf`
