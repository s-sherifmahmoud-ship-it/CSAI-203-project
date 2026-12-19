"""BaseController: shared per-request context for the feature controllers.

Every controller receives the request's session, repository bundle,
calculation service and database, so route handlers stay thin and the
controllers only coordinate input, models and services (MVC).
"""
from datetime import date

from services.reports import days_between


class BaseController:
    """Common attributes and date-range helpers for feature controllers."""

    def __init__(self, session, repos, calc, db):
        """Store the request-scoped collaborators."""
        self.session = session
        self.repos = repos
        self.users = repos.users
        self.health = repos.health
        self.calc = calc
        self.db = db

    @property
    def uid(self):
        """Id of the logged-in user."""
        return self.session.user_id

    def targets_by_day(self, date_from, date_to):
        """{date: targets} for every day in a range (history-aware, FR-10)."""
        rows = self.users.target_history(self.uid, date_to)
        out, pointer = {}, 0
        for day in days_between(date_from, date_to):
            key = day.isoformat()
            while pointer + 1 < len(rows) and rows[pointer + 1]["effective_from"] <= key:
                pointer += 1
            row = rows[pointer] if rows else None  # dates before the first
            if row:                                # target row use the oldest

                out[key] = {"steps": row["steps_target"],
                            "active_minutes": row["active_minutes_target"],
                            "water_ml": row["water_target_ml"],
                            "sleep_hours": row["sleep_target_hours"]}
        return out

    @staticmethod
    def today():
        """Today's date object."""
        return date.today()
