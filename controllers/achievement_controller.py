"""AchievementController: streak overview and badge gallery (FR-18, FR-19).

Displays the numbers computed by the ProgressController and lets the user
choose the consistency criterion; awarding itself happens after each save.
"""
import config
from controllers import validation as v
from controllers.base import BaseController
from controllers.result import Result
from controllers.progress_controller import ProgressController


class AchievementController(BaseController):
    """Streaks, milestones and the badge gallery (FR-18, FR-19)."""

    def __init__(self, session, repos, calc, db):
        """Build the shared collaborators plus the progress engine."""
        super().__init__(session, repos, calc, db)
        self.progress = ProgressController(session, repos, calc, db)

    def streaks(self):
        """Current and longest streaks for both criteria, plus the milestone."""
        profile = self.users.get_profile(self.uid)
        criterion = profile["streak_criterion"] or "default"
        report = self.progress.streak_report()
        return {
            **report,
            "criterion": criterion,
            "criterion_label": config.STREAK_CRITERION_LABELS.get(criterion, criterion),
            "milestones": config.STREAK_MILESTONES,
            "announced": profile["streak_milestone"],
        }

    def set_criterion(self, criterion):
        """Let the user choose which streak criterion counts (FR-18)."""
        if criterion not in config.STREAK_CRITERIA:
            return Result(False, "Please choose a criterion from the list.",
                          field_errors={"criterion": "Unknown streak criterion."})
        self.users.set_streak_criterion(self.uid, criterion)
        return Result(True, "Streak criterion saved: "
                      + config.STREAK_CRITERION_LABELS[criterion] + ".")

    def badges(self):
        """The gallery: earned badges with dates, locked ones with conditions."""
        earned = self.repos.badges.earned_badges(self.uid)
        gallery = []
        for definition in self.repos.badges.list_definitions():
            date_earned = earned.get(definition["badge_id"])
            gallery.append({
                "name": definition["name"],
                "description": definition["description"],
                "earned": date_earned is not None,
                "date_earned": str(date_earned) if date_earned else None,
                "condition": definition["description"] if date_earned is None else None,
            })
        return gallery
