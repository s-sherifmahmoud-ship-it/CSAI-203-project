"""BadgeRepository: achievement definitions and awards (FR-19)."""
from db_manager import DuplicateKeyError
from repositories.base import Repository


class BadgeRepository(Repository):
    """SQL access for the badges and user_badges tables."""

    def list_definitions(self):
        """Every badge definition (earned ones are joined by the caller)."""
        return self.fetch_all("SELECT * FROM badges ORDER BY badge_id")

    def get_definition(self, condition_key):
        """One badge definition by its condition key, or None."""
        return self.fetch_one("SELECT * FROM badges WHERE condition_key = %s",
                              (condition_key,))

    def earned_badges(self, user_id):
        """{badge_id: date_earned} for the badges this user holds."""
        rows = self.fetch_all(
            "SELECT badge_id, date_earned FROM user_badges WHERE user_id = %s",
            (user_id,))
        return {row["badge_id"]: row["date_earned"] for row in rows}

    def award(self, user_id, badge_id, date_earned):
        """Award a badge once. False when it was already earned (never revoked)."""
        try:
            self.insert(
                "INSERT INTO user_badges (user_id, badge_id, date_earned) "
                "VALUES (%s, %s, %s)", (user_id, badge_id, date_earned))
        except DuplicateKeyError:
            return False
        return True
