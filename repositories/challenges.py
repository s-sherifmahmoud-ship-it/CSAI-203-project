"""ChallengeRepository: the personalized daily challenge (FR-20)."""
from repositories.base import Repository


class ChallengeRepository(Repository):
    """SQL access for the challenges table (one row per user per day)."""

    def get_challenge(self, user_id, date):
        """The challenge stored for a date, or None."""
        return self.fetch_one(
            "SELECT * FROM challenges WHERE user_id = %s AND date = %s",
            (user_id, date))

    def create_challenge(self, user_id, date, text, metric, target_value,
                         status="Pending"):
        """Insert the day's challenge and return its id."""
        return self.insert(
            "INSERT INTO challenges (user_id, date, text, metric, target_value, status) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (user_id, date, text, metric, target_value, status))

    def set_status(self, user_id, date, status):
        """Move a challenge to Pending, Accepted, Completed or Skipped."""
        self.execute(
            "UPDATE challenges SET status = %s WHERE user_id = %s AND date = %s",
            (status, user_id, date))
