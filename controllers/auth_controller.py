"""AuthController: registration, login/lockout, session, profile, password.

Controller layer: validates input, calls models/services, tells the view what
to show. No SQL and no Flask here (MVC boundary rules). Covers FR-01 to FR-03.
"""
import config
from controllers import validation as v
from controllers.result import Result
from repositories.users import DuplicateUsernameError

GENERIC_LOGIN_ERROR = "Invalid username or password."


def _format_remaining(seconds):
    """Format seconds as 'Xm Ys' for the lockout countdown."""
    return f"{seconds // 60}m {seconds % 60:02d}s"


class AuthController:
    """Coordinates registration, login, session and profile screens (FR-01 to FR-03)."""
    def __init__(self, session, repos, calc, db):
        """Wire the shared collaborators for the auth screens."""
        self.session = session
        self.users = repos.users
        self.health = repos.health
        self.calc = calc
        self.db = db

    # FR-01
    # FR-01: User Registration
    def register(self, username, password, confirm, full_name, email=""):
        """Register."""
        username, full_name, email = username.strip(), full_name.strip(), email.strip()
        errors = {}
        for key, err in (("username", v.check_username(username)),
                         ("password", v.check_password(password)),
                         ("email", v.check_email(email))):
            if err:
                errors[key] = err
        if "password" not in errors and password != confirm:
            errors["confirm"] = "Passwords do not match."
        if not full_name or len(full_name) > config.FULL_NAME_MAX:
            errors["full_name"] = f"Full name is required (up to {config.FULL_NAME_MAX} characters)."
        if errors:
            return Result(False, "Please correct the highlighted fields.", field_errors=errors)

        try:
            self.users.register_user(username, password, full_name, email or None)
        except DuplicateUsernameError:
            return Result(False, "Username already exists.",
                          field_errors={"username": "Username already exists."})
        return Result(True, "Account created. Please log in.", data={"username": username})

    # FR-02
    # FR-02: Secure Login and Logout
    def login(self, username, password):
        """Login."""
        username = username.strip()
        if not username or not password:
            return Result(False, GENERIC_LOGIN_ERROR)
        outcome = self.users.authenticate(username, password)
        if outcome.status == "locked":
            return Result(False, "Too many failed attempts. Login is locked for "
                          f"{_format_remaining(outcome.remaining_seconds)}.",
                          data={"remaining_seconds": outcome.remaining_seconds})
        if outcome.status != "ok":
            return Result(False, GENERIC_LOGIN_ERROR)
        profile = self.users.get_profile(outcome.user_id)
        self.session.start(profile["user_id"], profile["username"], profile["full_name"])
        return Result(True, "Login successful.", data={"full_name": profile["full_name"]})

    def logout(self):
        """Logout."""
        self.session.clear()
        return Result(True, "You have been logged out.")

    # FR-03
    # FR-03: Profile Management
    def get_profile(self):
        """Get profile."""
        return self.users.get_profile(self.session.user_id)

    # FR-03: Profile Management
    def update_profile(self, age, gender, height, weight, activity_level):
        """Check the profile form, save it and recalculate BMI."""
        uid = self.session.user_id
        errors = {}
        age_value = height_value = weight_value = None
        if age.strip():
            age_value, err = v.parse_int(age, "Age", *config.AGE_RANGE)
            if err:
                errors["age"] = err
        if height.strip():
            height_value, err = v.parse_float(height, "Height (cm)", *config.HEIGHT_CM_RANGE)
            if err:
                errors["height"] = err
        if weight.strip():
            weight_value, err = v.parse_float(weight, "Weight (kg)", *config.WEIGHT_KG_RANGE)
            if err:
                errors["weight"] = err
        if gender and gender not in config.GENDER_OPTIONS:
            errors["gender"] = "Please choose a gender from the list."
        if activity_level and activity_level not in config.ACTIVITY_LEVELS:
            errors["activity"] = "Activity level must be Low, Moderate or High."
        if errors:
            return Result(False, "Please correct the highlighted fields.", field_errors=errors)

        with self.db.transaction():
            self.users.update_profile(uid, age_value, gender or None, height_value,
                                      activity_level or None)
            profile = self.users.get_profile(uid)
            weight_for_bmi = weight_value if weight_value is not None else profile["weight_kg"]
            bmi = category = None
            if weight_for_bmi and profile["height_cm"]:
                bmi = self.calc.calculate_bmi(weight_for_bmi, profile["height_cm"])
                category = self.calc.bmi_category(bmi)
            if weight_value is not None and weight_value != self.health.get_latest_weight(uid):
                # A changed weight also becomes today's weight record (FR-09).
                self.health.record_weight(uid, v.today_str(), weight_value, bmi, category)
            elif bmi is not None:
                # A new height changes the BMI of the latest weight record too.
                latest = self.health.get_latest_weight_record(uid)
                if latest:
                    self.health.record_weight(uid, latest["date"], latest["weight_kg"],
                                              bmi, category)
                else:
                    self.users.set_bmi(uid, bmi)
        message = "Profile saved."
        if bmi is not None:
            message += f" BMI: {bmi} ({category}). General indicator only."
        return Result(True, message, data=self.get_profile())

    def change_password(self, old_password, new_password, confirm):
        """Change password."""
        err = v.check_password(new_password)
        if err:
            return Result(False, err, field_errors={"new": err})
        if new_password != confirm:
            return Result(False, "Passwords do not match.",
                          field_errors={"confirm": "Passwords do not match."})
        if not self.users.change_password(self.session.user_id, old_password, new_password):
            return Result(False, "The old password is incorrect.",
                          field_errors={"old": "The old password is incorrect."})
        return Result(True, "Password changed.")
