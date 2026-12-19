"""Flask Blueprints: the HTTP layer of the Controller component.

Each module registers one blueprint; :func:`register_blueprints` attaches
them all to the application. Route handlers parse the request, call a
controller and render a template - SQL lives only in repositories, HTML only
in views/.
"""
from controllers.routes import (achievements, auth, charts, challenges, goals,
                                health, history, home, reminders, reports)

BLUEPRINTS = (auth.bp, health.bp, home.bp, goals.bp, reports.bp, charts.bp,
              history.bp, reminders.bp, achievements.bp, challenges.bp)


def register_blueprints(app):
    """Register every feature blueprint on the Flask app."""
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
