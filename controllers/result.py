"""Plain data objects shared by controllers and views (no Flask, no SQL)."""
from dataclasses import dataclass, field


@dataclass
class Result:
    """What a controller hands back to a view after a request."""
    ok: bool
    message: str = ""
    data: dict = field(default_factory=dict)
    field_errors: dict = field(default_factory=dict)
    needs_confirmation: bool = False


class Session:
    """Holds the logged-in user of one request (cleared on logout).

    app.py rebuilds it from the browser's signed cookie on every request.
    """

    def __init__(self):
        """Create an empty session (no user logged in yet)."""
        self.user_id = None
        self.username = None
        self.full_name = None

    @property
    def is_logged_in(self):
        """True while a user session is active."""
        return self.user_id is not None

    def start(self, user_id, username, full_name):
        """Start."""
        self.user_id, self.username, self.full_name = user_id, username, full_name

    def clear(self):
        """Clear."""
        self.user_id = self.username = self.full_name = None
