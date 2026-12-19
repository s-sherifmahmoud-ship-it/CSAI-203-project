"""Central configuration for the Smart Health and Fitness Tracker (SHFT).

All limits, defaults and file locations live here so that a team member can
change a default target or a validation range by editing this one file
(supports NFR-05 Maintainability).
"""
import os
from pathlib import Path

APP_NAME = "Smart Health and Fitness Tracker"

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

# Web server. 127.0.0.1 means only this computer can open the pages.
HOST = "127.0.0.1"
PORT = int(os.environ.get("SHFT_PORT", "5000"))

# Security (FR-01, FR-02)
PBKDF2_ITERATIONS = 100_000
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
