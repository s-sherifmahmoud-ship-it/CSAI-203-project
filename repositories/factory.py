"""RepositoryFactory: builds the whole repository bundle in one place.

Controllers receive the bundle created for their request, so data access is
assembled exactly once per request and never constructed ad hoc in routes
(MVC boundary: only the Model layer contains SQL).
"""
from dataclasses import dataclass

from repositories.badges import BadgeRepository
from repositories.challenges import ChallengeRepository
from repositories.goals import GoalRepository
from repositories.health import HealthRepository
from repositories.reminders import ReminderRepository
from repositories.users import UserRepository


@dataclass
class Repositories:
    """The repositories shared by one request."""
    users: UserRepository
    health: HealthRepository
    goals: GoalRepository
    reminders: ReminderRepository
    badges: BadgeRepository
    challenges: ChallengeRepository


class RepositoryFactory:
    """Creates repository bundles bound to a DatabaseManager."""

    def __init__(self, db):
        """Remember the database connection manager to build repositories from."""
        self.db = db

    def create_all(self):
        """Return a bundle with one instance of every repository."""
        return Repositories(
            users=UserRepository(self.db),
            health=HealthRepository(self.db),
            goals=GoalRepository(self.db),
            reminders=ReminderRepository(self.db),
            badges=BadgeRepository(self.db),
            challenges=ChallengeRepository(self.db),
        )
