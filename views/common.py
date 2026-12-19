"""Small Flask helpers shared by the views (View layer: no SQL, no models)."""
from functools import wraps

from flask import flash, g, redirect, request, url_for


def login_required(view):
    """Send visitors who are not logged in to the login page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        """Redirect to login when the visitor has no session, else run the view."""
        if not g.session.is_logged_in:
            if request.path != "/":
                flash("Please log in first.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def show_status(result):
    """Show a controller Result message on the next page (green = ok, red = error)."""
    flash(result.message, "ok" if result.ok else "error")


def number(value):
    """Format a stored number for a form field: 72.0 -> '72', None -> ''."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
