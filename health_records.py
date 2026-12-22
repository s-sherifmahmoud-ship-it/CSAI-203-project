"""HealthRecordModel: per-user CRUD for steps, exercise, water, sleep, weight.

Model layer: no Flask import. Every query filters by user_id so one account
can never read or change another account's records (NFR-02).
Create/read for FR-04 to FR-09, daily series for FR-12 to FR-15 and FR-18,
and list/edit/delete for the history page (FR-16).
"""
import config

# record kind -> (table, id column)
TABLES = {"steps": ("steps", "step_id"), "exercise": ("exercises", "session_id"),
          "water": ("water", "water_id"), "sleep": ("sleep", "sleep_id"),
          "weight": ("weights", "weight_id")}


def _like(text):
    """Escape LIKE wildcards in what the user typed."""
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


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

    # daily series for dashboards, reports, charts, streaks and badges
    def get_daily_series(self, user_id, start, end):
        """{date: metrics} for every day between start and end that has a record (SQL GROUP BY)."""
        series = {}

        def _day(date):
            return series.setdefault(date, {"steps": 0, "active_minutes": 0, "calories": 0,
                                            "water": 0, "sleep": None, "sleep_status": None,
                                            "weight": None})
        window = (user_id, start, end)
        for row in self.db.fetch_all(
                "SELECT date, step_count FROM steps WHERE user_id = %s AND date BETWEEN %s AND %s",
                window):
            _day(row["date"])["steps"] = row["step_count"]
        for row in self.db.fetch_all(
                "SELECT date, SUM(duration_minutes) AS minutes, SUM(calories_burned) AS kcal "
                "FROM exercises WHERE user_id = %s AND date BETWEEN %s AND %s GROUP BY date", window):
            _day(row["date"]).update(active_minutes=int(row["minutes"]), calories=int(row["kcal"]))
        for row in self.db.fetch_all(
                "SELECT date, SUM(amount_ml) AS ml FROM water "
                "WHERE user_id = %s AND date BETWEEN %s AND %s GROUP BY date", window):
            _day(row["date"])["water"] = int(row["ml"])
        for row in self.db.fetch_all(
                "SELECT date, total_hours, status FROM sleep "
                "WHERE user_id = %s AND date BETWEEN %s AND %s", window):
            _day(row["date"]).update(sleep=row["total_hours"], sleep_status=row["status"])
        for row in self.db.fetch_all(
                "SELECT date, weight_kg FROM weights WHERE user_id = %s AND date BETWEEN %s AND %s",
                window):
            _day(row["date"])["weight"] = row["weight_kg"]
        return series

    def get_first_record_date(self, user_id):
        """Date of the oldest record of any kind, or None when nothing is logged."""
        row = self.db.fetch_one(
            "SELECT MIN(first_day) AS first_day FROM ("
            "SELECT MIN(date) AS first_day FROM steps WHERE user_id = %s UNION ALL "
            "SELECT MIN(date) FROM exercises WHERE user_id = %s UNION ALL "
            "SELECT MIN(date) FROM water WHERE user_id = %s UNION ALL "
            "SELECT MIN(date) FROM sleep WHERE user_id = %s UNION ALL "
            "SELECT MIN(date) FROM weights WHERE user_id = %s) AS firsts", (user_id,) * 5)
        return row["first_day"] if row else None

    def get_total_steps(self, user_id):
        """All steps ever logged by this user."""
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(step_count), 0) AS total FROM steps WHERE user_id = %s", (user_id,))
        return int(row["total"])

    # history (FR-16)
    def list_history(self, kind, user_id, start, end, search="", newest_first=True, limit=200):
        """Rows of one record kind between two dates; 'search' filters exercise by type name."""
        order = "DESC" if newest_first else "ASC"
        window = (user_id, start, end)
        if kind == "steps":
            sql = ("SELECT step_id AS id, date, step_count FROM steps "
                   f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {order} LIMIT %s")
        elif kind == "exercise":
            sql = ("SELECT e.session_id AS id, e.date, t.name AS type_name, e.duration_minutes, "
                   "e.intensity, e.note, e.calories_burned FROM exercises e "
                   "JOIN exercise_types t ON t.type_id = e.type_id "
                   "WHERE e.user_id = %s AND e.date BETWEEN %s AND %s AND t.name LIKE %s "
                   f"ORDER BY e.date {order}, e.session_id {order} LIMIT %s")
            window += (_like(search),)
        elif kind == "water":
            sql = ("SELECT water_id AS id, date, timestamp, amount_ml FROM water "
                   f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {order}, water_id {order} LIMIT %s")
        elif kind == "sleep":
            sql = ("SELECT sleep_id AS id, date, bed_time, wake_time, total_hours, status FROM sleep "
                   f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {order} LIMIT %s")
        elif kind == "weight":
            sql = ("SELECT weight_id AS id, date, weight_kg, bmi, bmi_category FROM weights "
                   f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {order} LIMIT %s")
        else:
            raise ValueError(f"Unknown record kind: {kind!r}")
        return self.db.fetch_all(sql, window + (limit,))

    def get_record(self, kind, user_id, record_id):
        """One record of this user, or None (other users' records are never returned)."""
        table, id_column = TABLES[kind]
        row = self.db.fetch_one(f"SELECT date FROM {table} WHERE {id_column} = %s AND user_id = %s",
                                (record_id, user_id))
        if row is None:
            return None
        for record in self.list_history(kind, user_id, row["date"], row["date"], "", True, 1_000):
            if record["id"] == record_id:
                return record
        return None

    def update_steps(self, user_id, record_id, date, count):
        """Change a steps record."""
        self.db.execute("UPDATE steps SET date = %s, step_count = %s WHERE step_id = %s AND user_id = %s",
                        (date, count, record_id, user_id))

    def update_exercise(self, user_id, record_id, type_id, date, minutes, intensity, note, calories):
        """Change an exercise session."""
        self.db.execute(
            "UPDATE exercises SET type_id = %s, date = %s, duration_minutes = %s, intensity = %s, "
            "note = %s, calories_burned = %s WHERE session_id = %s AND user_id = %s",
            (type_id, date, minutes, intensity, note or None, calories, record_id, user_id))

    def update_water(self, user_id, record_id, date, amount_ml):
        """Change a water entry."""
        self.db.execute("UPDATE water SET date = %s, amount_ml = %s WHERE water_id = %s AND user_id = %s",
                        (date, amount_ml, record_id, user_id))

    def update_sleep(self, user_id, record_id, date, bed_time, wake_time, hours, status):
        """Change a sleep record."""
        self.db.execute(
            "UPDATE sleep SET date = %s, bed_time = %s, wake_time = %s, total_hours = %s, status = %s "
            "WHERE sleep_id = %s AND user_id = %s",
            (date, bed_time, wake_time, hours, status, record_id, user_id))

    def update_weight(self, user_id, record_id, date, weight_kg, bmi, category):
        """Change a weight record and refresh the user's latest weight."""
        with self.db.transaction():
            self.db.execute(
                "UPDATE weights SET date = %s, weight_kg = %s, bmi = %s, bmi_category = %s "
                "WHERE weight_id = %s AND user_id = %s",
                (date, weight_kg, bmi, category, record_id, user_id))
            self.refresh_user_weight(user_id)

    def delete_record(self, kind, user_id, record_id):
        """Delete one record of this user only."""
        table, id_column = TABLES[kind]
        with self.db.transaction():
            self.db.execute(f"DELETE FROM {table} WHERE {id_column} = %s AND user_id = %s",
                            (record_id, user_id))
            if kind == "weight":
                self.refresh_user_weight(user_id)

    def refresh_user_weight(self, user_id):
        """Copy the latest weight record into the user's profile (kept when none are left)."""
        latest = self.get_latest_weight_record(user_id)
        if latest:
            self.db.execute("UPDATE users SET weight_kg = %s, bmi = %s WHERE user_id = %s",
                            (latest["weight_kg"], latest["bmi"], user_id))
