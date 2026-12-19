"""Input validation helpers. Each returns (value, error_message).

Error messages always name the field and the allowed range (NFR-03).
"""
import re
from datetime import date, datetime

import config

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]+$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def today_str():
    """Today's date as YYYY-MM-DD."""
    return date.today().strftime("%Y-%m-%d")


def parse_int(text, label, low, high):
    """Whole number in [low, high]."""
    try:
        value = int(str(text).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None, f"{label} must be a whole number between {low:,} and {high:,}."
    if not low <= value <= high:
        return None, f"{label} must be between {low:,} and {high:,}."
    return value, None


def parse_float(text, label, low, high):
    """Decimal number in [low, high]."""
    try:
        value = float(str(text).strip().replace(",", ""))
    except (TypeError, ValueError):
        return None, f"{label} must be a number between {low:g} and {high:g}."
    if value != value or not low <= value <= high:  # NaN or out of range
        return None, f"{label} must be between {low:g} and {high:g}."
    return value, None


def parse_date(text, allow_future=False):
    """ISO date (YYYY-MM-DD); blank means today. Future dates are rejected."""
    text = (text or "").strip()
    if not text:
        return today_str(), None
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None, "Date must be in the format YYYY-MM-DD (for example 2026-11-20)."
    if parsed.isoformat() < config.EARLIEST_DATE:
        return None, f"Date must be on or after {config.EARLIEST_DATE}."
    if not allow_future and parsed > date.today():
        return None, "Date cannot be in the future."
    return parsed.isoformat(), None


def parse_sleep(mode, bed_time, wake_time, hours_text, calc, low, high):
    """Parse one sleep entry: mode 'times' (bed + wake) or 'hours'.

    Returns (hours, bed_time, wake_time, error_message); the times are None
    in 'hours' mode. Shared by FR-08 creation and FR-16 editing.
    """
    if mode == "times":
        try:
            hours = calc.sleep_hours(bed_time, wake_time)
        except ValueError:
            return None, None, None, ("Bed time and wake time must be in HH:MM "
                                      "format (for example 23:00).")
        if not low <= hours <= high:
            return None, None, None, f"Total sleep must be between {low:g} and {high:g} hours."
        return hours, (bed_time or "").strip() or None, (wake_time or "").strip() or None, None
    hours, err = parse_float(hours_text, "Sleep hours", low, high)
    if err:
        return None, None, None, err
    return hours, None, None, None


def parse_time(text):
    """Time as HH:MM on a 24-hour clock (00:00-23:59), or None.

    Accepts a single-digit hour ("8:30") and returns the zero-padded
    form, so stored values always work with <input type="time"> and
    strptime("%H:%M").
    """
    match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", (text or "").strip())
    if not match:
        return None
    return f"{int(match.group(1)):02d}:{match.group(2)}"


def check_username(username):
    """Check username."""
    if not (config.USERNAME_MIN <= len(username) <= config.USERNAME_MAX) \
            or not _USERNAME_RE.match(username):
        return (f"Username must be {config.USERNAME_MIN} to {config.USERNAME_MAX} "
                "characters: letters, digits and underscores only.")
    return None


def check_password(password):
    """Check password."""
    if (len(password) < config.PASSWORD_MIN
            or not any(c.isalpha() for c in password)
            or not any(c.isdigit() for c in password)):
        return (f"Password must be at least {config.PASSWORD_MIN} characters "
                "with at least one letter and one digit.")
    return None


def check_email(email):
    """Check email."""
    if email and (len(email) > config.EMAIL_MAX or not _EMAIL_RE.match(email)):
        return "Email must look like name@example.com (or leave it empty)."
    return None
