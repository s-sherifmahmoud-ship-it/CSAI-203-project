"""HealthRecordModel: per-user CRUD for steps, exercise, water, sleep, weight.

Model layer: no Flask import. Every query filters by user_id so one account
can never read or change another account's records (NFR-02).
Phase 4 implements create/read for FR-04 to FR-09; history edit/delete
(FR-16) is scheduled for the final phase.
"""


class HealthRecordModel:
    """SQL access for the health record tables."""

    def __init__(self, db):
        self.db = db

    # steps (FR-04)
    def get_steps(self, user_id, date):
        """Get steps."""
        row = self.db.fetch_one(
            "SELECT step_count FROM steps WHERE user_id = %s AND date = %s", (user_id, date))
        return row["step_count"] if row else None

    def save_steps(self, user_id, date, count):
        """Insert or replace the single steps row for this user and date."""
        self.db.execute(
            "INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE step_count = %s",
            (user_id, date, count, count))

    # exercise (FR-05, FR-06)
    def list_exercise_types(self):
        """List exercise types."""
        return self.db.fetch_all("SELECT * FROM exercise_types ORDER BY type_id")

    def get_exercise_type(self, name):
        """Get exercise type."""
        return self.db.fetch_one("SELECT * FROM exercise_types WHERE name = %s", (name,))

    def add_exercise(self, user_id, type_id, date, minutes, intensity, note, calories):
        """Add exercise."""
        return self.db.insert(
            "INSERT INTO exercises (user_id, type_id, date, duration_minutes, intensity, "
            "note, calories_burned) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (user_id, type_id, date, minutes, intensity, note or None, calories))

    def get_daily_active_minutes(self, user_id, date):
        """Get daily active minutes."""
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(duration_minutes), 0) AS total FROM exercises "
            "WHERE user_id = %s AND date = %s", (user_id, date))
        return row["total"]

    def get_daily_calories(self, user_id, date):
        """Get daily calories."""
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(calories_burned), 0) AS total FROM exercises "
            "WHERE user_id = %s AND date = %s", (user_id, date))
        return row["total"]

    # water (FR-07)
    def add_water_entry(self, user_id, date, timestamp, amount_ml):
        """Add water entry."""
        return self.db.insert(
            "INSERT INTO water (user_id, date, timestamp, amount_ml) VALUES (%s, %s, %s, %s)",
            (user_id, date, timestamp, amount_ml))

    def get_daily_water_total(self, user_id, date):
        """Get daily water total."""
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(amount_ml), 0) AS total FROM water "
            "WHERE user_id = %s AND date = %s", (user_id, date))
        return row["total"]

    # sleep (FR-08)
    def get_sleep(self, user_id, date):
        """Get sleep."""
        return self.db.fetch_one(
            "SELECT bed_time, wake_time, total_hours, status FROM sleep "
            "WHERE user_id = %s AND date = %s", (user_id, date))

    def save_sleep(self, user_id, date, bed_time, wake_time, hours, status):
        """One sleep record per date: insert, or replace the existing one."""
        self.db.execute(
            "INSERT INTO sleep (user_id, date, bed_time, wake_time, total_hours, status) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
            "bed_time = %s, wake_time = %s, total_hours = %s, status = %s",
            (user_id, date, bed_time, wake_time, hours, status,
             bed_time, wake_time, hours, status))

    # weight (FR-09, FR-03)
    def record_weight(self, user_id, date, weight_kg, bmi, category):
        """Store one weight per date and refresh the user's latest weight and BMI."""
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO weights (user_id, date, weight_kg, bmi, bmi_category) "
                "VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
                "weight_kg = %s, bmi = %s, bmi_category = %s",
                (user_id, date, weight_kg, bmi, category, weight_kg, bmi, category))
            latest = self.get_latest_weight_record(user_id)
            self.db.execute("UPDATE users SET weight_kg = %s, bmi = %s WHERE user_id = %s",
                            (latest["weight_kg"], latest["bmi"], user_id))

    def get_latest_weight_record(self, user_id):
        """Get latest weight record."""
        return self.db.fetch_one(
            "SELECT date, weight_kg, bmi, bmi_category FROM weights WHERE user_id = %s "
            "ORDER BY date DESC, weight_id DESC LIMIT 1", (user_id,))

    def get_first_weight_record(self, user_id):
        """Get first weight record."""
        return self.db.fetch_one(
            "SELECT date, weight_kg FROM weights WHERE user_id = %s "
            "ORDER BY date ASC, weight_id ASC LIMIT 1", (user_id,))

    def get_latest_weight(self, user_id):
        """Latest logged weight, falling back to the profile weight."""
        record = self.get_latest_weight_record(user_id)
        if record:
            return record["weight_kg"]
        row = self.db.fetch_one("SELECT weight_kg FROM users WHERE user_id = %s", (user_id,))
        return row["weight_kg"] if row else None
