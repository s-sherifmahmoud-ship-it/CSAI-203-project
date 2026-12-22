"""Field rules for the five record types, shared by logging (FR-04 to FR-09)
and history editing (FR-16), so an edit is checked exactly like a new record.

Each function returns (values, errors). 'errors' maps a field name to a
message that names the field and the allowed range (NFR-03).
"""
import config
from controllers import validation as v


def first_message(errors):
    """The first error message of an errors dict ('' when there is none)."""
    return next(iter(errors.values())) if errors else ""


def check_steps(date_text, steps_text):
    """Date (not in the future) and steps from 0 to 100,000."""
    errors = {}
    date, err = v.parse_date(date_text)
    if err:
        errors["date"] = err
    steps, err = v.parse_int(steps_text, "Steps", *config.STEPS_RANGE)
    if err:
        errors["steps"] = err
    return {"date": date, "steps": steps}, errors


def check_exercise(date_text, type_name, minutes_text, intensity, note, type_names):
    """Date, exercise type from the list, 1 to 600 minutes, intensity and an optional note."""
    errors = {}
    date, err = v.parse_date(date_text)
    if err:
        errors["date"] = err
    if type_name not in type_names:
        errors["type"] = "Please choose an exercise type from the list."
    minutes, err = v.parse_int(minutes_text, "Duration (minutes)", *config.EXERCISE_MINUTES_RANGE)
    if err:
        errors["minutes"] = err
    if intensity not in config.INTENSITIES:
        errors["intensity"] = "Intensity must be Light, Moderate or Vigorous."
    note = (note or "").strip()
    if len(note) > config.NOTE_MAX:
        errors["note"] = f"Note must be at most {config.NOTE_MAX} characters."
    return {"date": date, "type": type_name, "minutes": minutes,
            "intensity": intensity, "note": note}, errors


def check_calculator(type_name, minutes_text, intensity, type_names):
    """The calorie calculator has no date and no note."""
    values, errors = check_exercise("", type_name, minutes_text, intensity, "", type_names)
    errors.pop("date", None)
    return values, errors


def check_water(date_text, amount_text):
    """Date and 1 to 5,000 ml."""
    errors = {}
    date, err = v.parse_date(date_text)
    if err:
        errors["date"] = err
    amount, err = v.parse_int(amount_text, "Water amount (ml)", *config.WATER_ML_RANGE)
    if err:
        errors["amount"] = err
    return {"date": date, "amount": amount}, errors


def check_sleep(date_text, mode, bed_time, wake_time, hours_text, calc):
    """Sleep from bed/wake times (across midnight) or total hours, 0.5 to 24."""
    errors = {}
    date, err = v.parse_date(date_text)
    if err:
        errors["date"] = err
    low, high = config.SLEEP_HOURS_RANGE
    hours = None
    if mode == "times":
        try:
            hours = calc.sleep_hours(bed_time, wake_time)
        except ValueError:
            errors["times"] = "Bed time and wake time must be in HH:MM format (for example 23:00)."
        if hours is not None and not low <= hours <= high:
            errors["times"] = f"Total sleep must be between {low:g} and {high:g} hours."
    else:
        hours, err = v.parse_float(hours_text, "Sleep hours", low, high)
        if err:
            errors["hours"] = err
        bed_time = wake_time = None
    return {"date": date, "hours": hours, "bed_time": bed_time, "wake_time": wake_time}, errors


def check_weight(date_text, weight_text):
    """Date and 20 to 300 kg."""
    errors = {}
    date, err = v.parse_date(date_text)
    if err:
        errors["date"] = err
    weight, err = v.parse_float(weight_text, "Weight (kg)", *config.WEIGHT_KG_RANGE)
    if err:
        errors["weight"] = err
    return {"date": date, "weight": weight}, errors
