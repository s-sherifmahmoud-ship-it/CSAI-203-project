"""Central configuration for the Smart Health and Fitness Tracker (SHFT).

All limits, defaults and file locations live here so that a team member can
change a default target or a validation range by editing this one file
(supports NFR-05 Maintainability).
"""
import os
from pathlib import Path


def _load_env_file(path):
    """Copy KEY=value lines of a .env file into the environment (real variables win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(Path(__file__).resolve().parent / ".env")

APP_NAME = "Smart Health and Fitness Tracker"
APP_VERSION = "1.0.0"

# File locations
BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
REFERENCE_DATA_PATH = BASE_DIR / "database" / "reference_data.sql"

# Backups and the error log live in a local data folder on the user's computer.
# Override with the SHFT_DATA_DIR environment variable.
DATA_DIR = Path(os.environ.get("SHFT_DATA_DIR", Path.home() / "SHFT_data"))
BACKUP_DIR = DATA_DIR / "backups"
LOG_PATH = DATA_DIR / "error.log"
BACKUPS_TO_KEEP = 3

# MySQL connection. If your MySQL user has a password, either set the
# SHFT_MYSQL_PASSWORD environment variable or type it when the app asks.
MYSQL = {
    "host": os.environ.get("SHFT_MYSQL_HOST", "127.0.0.1"),
    "port": int(os.environ.get("SHFT_MYSQL_PORT", "3306")),
    "user": os.environ.get("SHFT_MYSQL_USER", "root"),
    "password": os.environ.get("SHFT_MYSQL_PASSWORD", ""),
    "database": os.environ.get("SHFT_MYSQL_DATABASE", "shft"),
}

# Web server. 127.0.0.1 means only this computer can open the pages; the Docker
# image sets SHFT_HOST=0.0.0.0 so the container can be reached from outside.
HOST = os.environ.get("SHFT_HOST", "127.0.0.1")
PORT = int(os.environ.get("SHFT_PORT", "5000"))
# How long to keep trying when the database server is still starting (Docker).
DB_WAIT_SECONDS = int(os.environ.get("SHFT_DB_WAIT_SECONDS", "0"))

# Security (FR-01, FR-02)
PBKDF2_ITERATIONS = int(os.environ.get("SHFT_PBKDF2_ITERATIONS", "100000"))
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 5

# Registration rules (FR-01)
USERNAME_MIN, USERNAME_MAX = 4, 20
PASSWORD_MIN = 8
FULL_NAME_MAX = 60
EMAIL_MAX = 254

# Profile limits (FR-03)
AGE_RANGE = (13, 100)
HEIGHT_CM_RANGE = (50, 250)
WEIGHT_KG_RANGE = (20, 300)  # also used by FR-09
GENDER_OPTIONS = ["Male", "Female", "Other", "Prefer not to say"]
ACTIVITY_LEVELS = ["Low", "Moderate", "High"]

# Logging limits (FR-04 to FR-09)
STEPS_RANGE = (0, 100_000)
EXERCISE_MINUTES_RANGE = (1, 600)
INTENSITIES = ["Light", "Moderate", "Vigorous"]
NOTE_MAX = 200
WATER_ML_RANGE = (1, 5_000)
WATER_QUICK_ADD_ML = (250, 500)
WATER_DAILY_NOTICE_ML = 5_000
SLEEP_HOURS_RANGE = (0.5, 24.0)
SLEEP_TOLERANCE_HOURS = 0.5  # "On target" = within +/- this many hours
EARLIEST_DATE = "2000-01-01"

# BMI categories (FR-09), WHO adult thresholds
BMI_UNDERWEIGHT_BELOW = 18.5
BMI_NORMAL_BELOW = 25.0
BMI_OVERWEIGHT_BELOW = 30.0

# Daily targets (FR-10)
DEFAULT_TARGETS = {
    "steps": 8_000,
    "active_minutes": 30,
    "water_ml": 2_000,
    "sleep_hours": 8.0,
}
TARGET_LIMITS = {
    "steps": (1_000, 100_000),
    "active_minutes": (5, 600),
    "water_ml": (500, 10_000),
    "sleep_hours": (3.0, 14.0),
}


# Phase 5 (FR-11 to FR-20)

# FR-11 goals: key -> (label, unit, (lowest, highest) target)
GOAL_TYPES = {
    "weight": ("Reach a target weight", "kg", (20, 300)),
    "weekly_exercise": ("Exercise N minutes per week", "minutes", (10, 5_000)),
    "total_steps": ("Walk N total steps", "steps", (1_000, 10_000_000)),
    "nightly_sleep": ("Sleep N hours per night", "hours", (3, 14)),
}
GOAL_DEADLINE_MAX_DAYS = 3_650

# FR-12 wellness score: points for each component (they add up to 100)
WELLNESS_POINTS = {"steps": 30, "active_minutes": 25, "water": 20, "sleep": 25}
WELLNESS_LABELS = ((85, "Excellent"), (60, "Good"), (30, "Fair"), (0, "Needs Attention"))
WELLNESS_DISCLAIMER = ("The Wellness Score is a general wellness indicator, "
                       "not a medical assessment.")

# FR-14 reports and FR-15 charts
REPORT_PERIODS = ("weekly", "monthly")
CHART_RANGES = (7, 30, 90)
CHART_METRICS = {"weight": "Weight", "steps": "Steps", "water": "Water",
                 "sleep": "Sleep", "wellness": "Wellness score"}
CHART_MIN_POINTS = 2

# FR-16 history
HISTORY_KINDS = {"steps": "Steps", "exercise": "Exercise", "water": "Water",
                 "sleep": "Sleep", "weight": "Weight"}
HISTORY_ROW_LIMIT = 200

# FR-17 reminders
REMINDER_CATEGORIES = ["Water", "Exercise", "Sleep", "Medication", "Other"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
REMINDER_TITLE_MAX = 100
REMINDER_POLL_SECONDS = 30
SNOOZE_MINUTES = 10

# FR-18 streaks. 'default' = 70% of the step target OR 20 active minutes.
STREAK_CRITERIA = {
    "default": "70% of the step target or 20 active minutes",
    "steps_70": "At least 70% of the step target",
    "active_20": "At least 20 active minutes",
    "water_100": "The water target met",
}
STREAK_STEPS_PERCENT = 70
STREAK_ACTIVE_MINUTES = 20
STREAK_MILESTONES = (3, 7, 14, 30, 60)

# FR-19 badges
BADGE_STREAK_DAYS = 5
BADGE_TOTAL_STEPS = 100_000
BADGE_WEEK_STREAK = 7

# FR-20 daily challenge
CHALLENGE_STATUSES = ("Pending", "Accepted", "Completed", "Skipped")
CHALLENGE_HISTORY_DAYS = 7
CHALLENGE_BUMPS = {"steps": 1_000, "active_minutes": 5, "water_ml": 500, "sleep_hours": 0.5}
GLASS_ML = 250
WELLNESS_GUIDANCE = ("This is general wellness guidance, not medical advice. "
                     "Talk to a health professional before big changes to your routine.")
