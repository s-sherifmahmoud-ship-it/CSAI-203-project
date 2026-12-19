"""Repository package: the Model layer realized as repositories (repo + factory).

Every table is accessed through a repository class that receives a
``DatabaseManager`` and only ever runs parameterized SQL filtered by
``user_id`` (NFR-02). :class:`repositories.factory.RepositoryFactory`
assembles the whole bundle in one place so controllers never construct data
access themselves.
"""
from repositories.base import Repository
from repositories.badges import BadgeRepository
from repositories.challenges import ChallengeRepository
from repositories.factory import RepositoryFactory
from repositories.goals import GoalRepository
from repositories.health import HealthRepository
from repositories.reminders import ReminderRepository
from repositories.users import UserRepository

__all__ = ["Repository", "UserRepository", "HealthRepository", "GoalRepository",
           "ReminderRepository", "BadgeRepository", "ChallengeRepository",
           "RepositoryFactory"]
