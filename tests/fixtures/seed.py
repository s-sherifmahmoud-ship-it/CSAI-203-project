"""Deterministic record seeding for tests (reuses the demo seed logic)."""
from datetime import date

from services.analytics import CalculationService
from seed_data import seed_records


def seed_days(repos, uid, days, today=None, seed=7):
    """Write ``days`` days of steps, exercise, water, sleep and weight."""
    seed_records(repos, CalculationService(), uid, days, today or date.today())
