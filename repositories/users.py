"""UserRepository: accounts, password hashing, login lockout, profile, targets.

Model layer: no Flask import, no HTML (MVC boundary rules). Every statement
is parameterized and scoped to one user (NFR-02).
Covers FR-01, FR-02, FR-03, FR-10 and the account settings of FR-18.
"""
import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import datetime, timedelta

import config
from db_manager import DuplicateKeyError
from repositories.base import Repository

_SAFE_COLUMNS = ("user_id, username, full_name, email, age, gender, height_cm, "
                 "weight_kg, activity_level, bmi, streak_criterion, streak_milestone")


class DuplicateUsernameError(Exception):
    """Raised when a username is already taken."""


@dataclass
class AuthResult:
    """Outcome of a login attempt."""
    status: str            # 'ok', 'invalid' or 'locked'
    user_id: int = None
    remaining_seconds: int = 0


class UserRepository(Repository):
    """Reads and writes the users and targets tables."""

    # password hashing
    @staticmethod
    def new_salt():
        """Return a fresh random 16-byte salt as hex."""
        return os.urandom(16).hex()

    @staticmethod
    def hash_password(password, salt_hex):
        """PBKDF2-HMAC-SHA256 with a per-user random salt (NFR-02)."""
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex),
                                     config.PBKDF2_ITERATIONS)
        return digest.hex()

    @classmethod
    def _matches(cls, password, salt_hex, stored_hash):
        """Constant-time comparison of a password with the stored hash."""
        return hmac.compare_digest(cls.hash_password(password, salt_hex), stored_hash)

    # FR-01 registration
    def username_exists(self, username):
        """True when the username is already taken (case-insensitive)."""
        row = self.fetch_one("SELECT 1 AS x FROM users WHERE LOWER(username) = LOWER(%s)",
                             (username,))
        return row is not None

    def register_user(self, username, password, full_name, email=None, today=None):
        """Insert the user and default targets atomically. Returns user_id."""
        today = today or datetime.now().strftime("%Y-%m-%d")
        if self.username_exists(username):  # case-insensitive, whatever the DB collation
            raise DuplicateUsernameError(username)
        salt = self.new_salt()
        pw_hash = self.hash_password(password, salt)
        try:
            with self.db.transaction():
                user_id = self.insert(
                    "INSERT INTO users (username, password_hash, salt, full_name, email) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (username, pw_hash, salt, full_name, email or None))
                d = config.DEFAULT_TARGETS
                self.insert(
                    "INSERT INTO targets (user_id, steps_target, active_minutes_target, "
                    "water_target_ml, sleep_target_hours, effective_from) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (user_id, d["steps"], d["active_minutes"], d["water_ml"],
                     d["sleep_hours"], today))
        except DuplicateKeyError as exc:
            # The only unique value a brand new account can clash on.
            raise DuplicateUsernameError(username) from exc
        return user_id

    # FR-02 login / lockout
    def authenticate(self, username, password, now=None):
        """Verify credentials with lockout (5 failures -> 5 minutes)."""
        now = now or datetime.now()
        # One transaction with the row locked, so parallel requests are counted one by one.
        with self.db.transaction():
            row = self.fetch_one(
                "SELECT user_id, password_hash, salt, failed_attempts, lock_until "
                "FROM users WHERE username = %s FOR UPDATE", (username,))
            if row is None:
                return AuthResult("invalid")

            uid = row["user_id"]
            if row["lock_until"]:
                lock_until = datetime.fromisoformat(row["lock_until"])
                if now < lock_until:
                    remaining = int((lock_until - now).total_seconds()) + 1
                    return AuthResult("locked", uid, remaining)
                # Lock expired: start counting again.
                self.execute("UPDATE users SET failed_attempts = 0, lock_until = NULL "
                             "WHERE user_id = %s", (uid,))
                row["failed_attempts"], row["lock_until"] = 0, None

            if self._matches(password, row["salt"], row["password_hash"]):
                self.execute("UPDATE users SET failed_attempts = 0, lock_until = NULL "
                             "WHERE user_id = %s", (uid,))
                return AuthResult("ok", uid)

            failed = row["failed_attempts"] + 1
            if failed >= config.MAX_FAILED_ATTEMPTS:
                until = now + timedelta(minutes=config.LOCKOUT_MINUTES)
                self.execute("UPDATE users SET failed_attempts = %s, lock_until = %s "
                             "WHERE user_id = %s", (failed, until, uid))
                return AuthResult("locked", uid, config.LOCKOUT_MINUTES * 60)
            self.execute("UPDATE users SET failed_attempts = %s WHERE user_id = %s",
                         (failed, uid))
            return AuthResult("invalid", uid)

    # FR-03 profile
    def get_profile(self, user_id):
        """Profile columns only (never the hash or salt)."""
        return self.fetch_one(f"SELECT {_SAFE_COLUMNS} FROM users WHERE user_id = %s",
                              (user_id,))

    def update_profile(self, user_id, age=None, gender=None, height_cm=None,
                       activity_level=None):
        """Update the profile fields that were given; None keeps the old value."""
        self.execute(
            "UPDATE users SET age = COALESCE(%s, age), gender = COALESCE(%s, gender), "
            "height_cm = COALESCE(%s, height_cm), "
            "activity_level = COALESCE(%s, activity_level) WHERE user_id = %s",
            (age, gender, height_cm, activity_level, user_id))

    def set_bmi(self, user_id, bmi):
        """Store the latest BMI on the account row."""
        self.execute("UPDATE users SET bmi = %s WHERE user_id = %s", (bmi, user_id))

    def change_password(self, user_id, old_password, new_password):
        """Replace the password if the old one is correct. Returns True/False."""
        row = self.fetch_one("SELECT password_hash, salt FROM users WHERE user_id = %s",
                             (user_id,))
        if row is None or not self._matches(old_password, row["salt"], row["password_hash"]):
            return False
        salt = self.new_salt()
        self.execute("UPDATE users SET password_hash = %s, salt = %s WHERE user_id = %s",
                     (self.hash_password(new_password, salt), salt, user_id))
        return True

    # FR-10 targets
    def get_targets(self, user_id, on_date=None):
        """Targets in force on a date (latest row with effective_from <= date)."""
        on_date = on_date or datetime.now().strftime("%Y-%m-%d")
        sql = ("SELECT steps_target, active_minutes_target, water_target_ml, "
               "sleep_target_hours, effective_from FROM targets WHERE user_id = %s ")
        row = self.fetch_one(
            sql + "AND effective_from <= %s ORDER BY effective_from DESC, target_id DESC LIMIT 1",
            (user_id, on_date))
        if row is None:  # date earlier than the first row: use the oldest targets
            row = self.fetch_one(
                sql + "ORDER BY effective_from ASC, target_id ASC LIMIT 1", (user_id,))
        if row is None:
            return None
        return {"steps": row["steps_target"], "active_minutes": row["active_minutes_target"],
                "water_ml": row["water_target_ml"], "sleep_hours": row["sleep_target_hours"],
                "effective_from": row["effective_from"]}

    def save_targets(self, user_id, steps, active_minutes, water_ml, sleep_hours,
                     effective_from=None):
        """Store targets from a date on; earlier dates keep their old targets."""
        effective_from = effective_from or datetime.now().strftime("%Y-%m-%d")
        with self.db.transaction():
            existing = self.fetch_one(
                "SELECT target_id FROM targets WHERE user_id = %s AND effective_from = %s",
                (user_id, effective_from))
            if existing:
                self.execute(
                    "UPDATE targets SET steps_target = %s, active_minutes_target = %s, "
                    "water_target_ml = %s, sleep_target_hours = %s "
                    "WHERE target_id = %s AND user_id = %s",
                    (steps, active_minutes, water_ml, sleep_hours,
                     existing["target_id"], user_id))
            else:
                self.insert(
                    "INSERT INTO targets (user_id, steps_target, active_minutes_target, "
                    "water_target_ml, sleep_target_hours, effective_from) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (user_id, steps, active_minutes, water_ml, sleep_hours, effective_from))

    def target_history(self, user_id, on_or_before):
        """All target rows up to a date, oldest first (for per-day lookups)."""
        return self.fetch_all(
            "SELECT steps_target, active_minutes_target, water_target_ml, "
            "sleep_target_hours, effective_from FROM targets WHERE user_id = %s "
            "AND effective_from <= %s ORDER BY effective_from, target_id",
            (user_id, on_or_before))

    def reset_targets(self, user_id, effective_from=None):
        """Restore the four default targets from a date on."""
        d = config.DEFAULT_TARGETS
        self.save_targets(user_id, d["steps"], d["active_minutes"], d["water_ml"],
                          d["sleep_hours"], effective_from)

    # FR-18 account settings
    def set_streak_criterion(self, user_id, criterion):
        """Choose which streak criterion counts for this user."""
        self.execute("UPDATE users SET streak_criterion = %s WHERE user_id = %s",
                     (criterion, user_id))

    def get_streak_milestone(self, user_id):
        """Highest milestone already announced for the current streak run."""
        row = self.fetch_one("SELECT streak_milestone FROM users WHERE user_id = %s",
                             (user_id,))
        return row["streak_milestone"] if row else 0

    def set_streak_milestone(self, user_id, milestone):
        """Remember the highest announced milestone (reset to 0 when streak breaks)."""
        self.execute("UPDATE users SET streak_milestone = %s WHERE user_id = %s",
                     (milestone, user_id))
