"""Central configuration for the Smart Health and Fitness Tracker (SHFT).

All limits, defaults, tuning constants and file locations live here so that a
team member can change a default target, a validation range or a scoring
weight by editing this one file (supports NFR-05 Maintainability).
Sensitive values (passwords, secret key) come from environment variables and
never from the source code (NFR-02).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # reads a local .env file if present (see .env.example)

APP_NAME = "Smart Health and Fitness Tracker"

# File locations ------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
REFERENCE_DATA_PATH = BASE_DIR / "database" / "reference_data.sql"

# Backups, the error log and (optionally) a local database live in a data
# folder. Override with the SHFT_DATA_DIR environment variable.
DATA_DIR = Path(os.environ.get("SHFT_DATA_DIR", Path.home() / "SHFT_data"))
BACKUP_DIR = DATA_DIR / "backups"
LOG_PATH = DATA_DIR / "error.log"
BACKUPS_TO_KEEP = 3  # NFR-04: keep the last 3 startup backups

# Web server ---------------------------------------------------------------
HOST = os.environ.get("SHFT_HOST", "127.0.0.1")
PORT = int(os.environ.get("SHFT_PORT", "5000"))
SECRET_KEY = os.environ.get("SHFT_SECRET_KEY", "")  # empty -> generated at start

# MySQL connection (NFR-02: credentials only from the environment) ----------
MYSQL = {
    "host": os.environ.get("SHFT_MYSQL_HOST", "127.0.0.1"),
    "port": int(os.environ.get("SHFT_MYSQL_PORT", "3306")),
    "user": os.environ.get("SHFT_MYSQL_USER", "root"),
    "password": os.environ.get("SHFT_MYSQL_PASSWORD", ""),
    "database": os.environ.get("SHFT_MYSQL_DATABASE", "shft"),
}

# Security (FR-01, FR-02) --------------------------------------------------
PBKDF2_ITERATIONS = 100_000
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 5

# Registration rules (FR-01) ----------------------------------------------
USERNAME_MIN, USERNAME_MAX = 4, 20
PASSWORD_MIN = 8
FULL_NAME_MAX = 60
EMAIL_MAX = 254

# Profile limits (FR-03) ---------------------------------------------------
AGE_RANGE = (13, 100)
HEIGHT_CM_RANGE = (50, 250)
WEIGHT_KG_RANGE = (20, 300)  # also used by FR-09
GENDER_OPTIONS = ["Male", "Female", "Other", "Prefer not to say"]
ACTIVITY_LEVELS = ["Low", "Moderate", "High"]

# Logging limits (FR-04 to FR-09) ------------------------------------------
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

# BMI categories (FR-09), WHO adult thresholds -----------------------------
BMI_UNDERWEIGHT_BELOW = 18.5
BMI_NORMAL_BELOW = 25.0
BMI_OVERWEIGHT_BELOW = 30.0

# Daily targets (FR-10) ----------------------------------------------------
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

# Fitness goals (FR-11) ----------------------------------------------------
GOAL_TYPES = ["weight", "weekly_exercise", "total_steps", "nightly_sleep"]
GOAL_TYPE_LABELS = {
    "weight": "Reach a target weight",
    "weekly_exercise": "Exercise N minutes per week",
    "total_steps": "Walk N total steps",
    "nightly_sleep": "Sleep N hours per night",
}
GOAL_TARGET_LIMITS = {
    "weight": WEIGHT_KG_RANGE,
    "weekly_exercise": (60, 10_000),      # minutes per week
    "total_steps": (1_000, 10_000_000),   # lifetime steps
    "nightly_sleep": SLEEP_HOURS_RANGE,
}
GOAL_TARGET_UNITS = {
    "weight": "kg",
    "weekly_exercise": "min/week",
    "total_steps": "steps",
    "nightly_sleep": "h/night",
}

# Daily wellness score (FR-12) ---------------------------------------------
WELLNESS_COMPONENTS = {"steps": 30, "active_minutes": 25, "water_ml": 20,
                       "sleep_hours": 25}
WELLNESS_BANDS = ((85, "Excellent"), (60, "Good"), (30, "Fair"),
                  (0, "Needs Attention"))
WELLNESS_DISCLAIMER = ("The Wellness Score is a general wellness indicator, "
                       "not a medical assessment or diagnosis.")

# Streaks and milestones (FR-18) -------------------------------------------
STREAK_CRITERIA = ["default", "steps", "active"]
STREAK_CRITERION_LABELS = {
    "default": "70% of the step target OR 20+ active minutes",
    "steps": "70% of the step target",
    "active": "20+ active minutes",
}
STREAK_STEPS_RATIO = 0.7      # default criterion: >= 70% of the step target
STREAK_ACTIVE_MINUTES = 20    # default criterion: >= 20 active minutes
STREAK_MILESTONES = (3, 7, 14, 30, 60)

# Reminders (FR-17) --------------------------------------------------------
REMINDER_CATEGORIES = ["Water", "Exercise", "Sleep", "Medication", "Other"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
REMINDER_POLL_SECONDS = 30          # background check interval
REMINDER_SNOOZE_MINUTES = 10

# Progress reports and charts (FR-14, FR-15) -------------------------------
REPORT_PERIODS = ["week", "month"]
CHART_METRICS = ["weight", "steps", "water", "sleep", "wellness"]
CHART_RANGES = [7, 30, 90]

# NFR-01 performance limits (seconds); used by the automated tests ---------
PERF_LIMITS = {
    "save_record": 1.0,     # FR-04..FR-09 average
    "dashboard": 2.0,       # FR-13 average
    "report": 3.0,          # FR-14 monthly average
    "chart": 3.0,           # FR-15 90-day average
    "start": 5.0,           # application start to login screen
}
