"""GoalRepository: fitness goals with completion percentage (FR-11)."""
from repositories.base import Repository


class GoalRepository(Repository):
    """SQL access for the goals table (always scoped to one user)."""

    def list_goals(self, user_id, status=None):
        """All goals of a user (optionally one status), deadline first."""
        sql = ("SELECT * FROM goals WHERE user_id = %s")
        params = [user_id]
        if status:
            sql += " AND status = %s"
            params.append(status)
        return self.fetch_all(sql + " ORDER BY deadline, goal_id", params)

    def get_goal(self, user_id, goal_id):
        """One goal, or None when missing or owned by someone else."""
        return self.fetch_one("SELECT * FROM goals WHERE user_id = %s AND goal_id = %s",
                              (user_id, goal_id))

    def create_goal(self, user_id, goal_type, target_value, start_value, deadline):
        """Insert a new Active goal and return its id."""
        return self.insert(
            "INSERT INTO goals (user_id, goal_type, target_value, start_value, deadline, "
            "completion_percentage, status) VALUES (%s, %s, %s, %s, %s, 0, 'Active')",
            (user_id, goal_type, target_value, start_value, deadline))

    def update_goal(self, user_id, goal_id, goal_type, target_value, deadline):
        """Edit a goal's type, target and deadline. False when not owned."""
        cursor = self.execute(
            "UPDATE goals SET goal_type = %s, target_value = %s, deadline = %s "
            "WHERE user_id = %s AND goal_id = %s",
            (goal_type, target_value, deadline, user_id, goal_id))
        return cursor.rowcount == 1

    def update_progress(self, user_id, goal_id, percentage, status):
        """Store the recomputed percentage and status of one goal."""
        self.execute(
            "UPDATE goals SET completion_percentage = %s, status = %s "
            "WHERE user_id = %s AND goal_id = %s",
            (percentage, status, user_id, goal_id))

    def delete_goal(self, user_id, goal_id):
        """Delete one goal. False when it belongs to another user."""
        cursor = self.execute("DELETE FROM goals WHERE user_id = %s AND goal_id = %s",
                              (user_id, goal_id))
        return cursor.rowcount == 1
