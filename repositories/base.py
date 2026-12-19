"""Base class shared by every repository."""


class Repository:
    """Gives a repository access to the DatabaseManager of its request."""

    def __init__(self, db):
        """Store the database connection manager this repository reads and writes."""
        self.db = db

    # convenience delegates so repositories stay focused on their SQL
    def execute(self, sql, params=()):
        """Run one parameterized statement."""
        return self.db.execute(sql, params)

    def insert(self, sql, params=()):
        """Run an INSERT and return the new row id."""
        return self.db.insert(sql, params)

    def fetch_one(self, sql, params=()):
        """Fetch one row as a dict (or None)."""
        return self.db.fetch_one(sql, params)

    def fetch_all(self, sql, params=()):
        """Fetch all rows as dicts."""
        return self.db.fetch_all(sql, params)
