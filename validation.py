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
