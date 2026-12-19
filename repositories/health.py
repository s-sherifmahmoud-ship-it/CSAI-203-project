"""HealthRepository: per-user CRUD and aggregation for health records.

Model layer: no Flask import, no HTML. Every query filters by ``user_id`` so
one account can never read or change another account's records (NFR-02).
Covers FR-04 to FR-09 (logging), FR-16 (history) and the range aggregates
used by FR-12 to FR-15, FR-18 and FR-20.
"""
from repositories.base import Repository


class HealthRepository(Repository):
    """SQL access for the health record tables."""

    # steps (FR-04, FR-16)
    def get_steps(self, user_id, date):
        """Steps stored for one date, or None."""
        row = self.fetch_one(
            "SELECT step_count FROM steps WHERE user_id = %s AND date = %s", (user_id, date))
        return row["step_count"] if row else None

    def save_steps(self, user_id, date, count):
        """Insert or replace the single steps row for this user and date."""
        self.execute(
            "INSERT INTO steps (user_id, date, step_count) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE step_count = %s",
            (user_id, date, count, count))

    def get_steps_row(self, user_id, step_id):
        """One steps row by id, or None."""
        return self.fetch_one(
            "SELECT step_id, date, step_count FROM steps WHERE user_id = %s AND step_id = %s",
            (user_id, step_id))

    def update_steps(self, user_id, step_id, date, count):
        """Edit one steps row. False when it belongs to another user or is missing."""
        cursor = self.execute(
            "UPDATE steps SET date = %s, step_count = %s WHERE user_id = %s AND step_id = %s",
            (date, count, user_id, step_id))
        return cursor.rowcount == 1

    def delete_steps(self, user_id, step_id):
        """Delete one steps row. False when it belongs to another user."""
        cursor = self.execute("DELETE FROM steps WHERE user_id = %s AND step_id = %s",
                              (user_id, step_id))
        return cursor.rowcount == 1

    # exercise (FR-05, FR-06, FR-16)
    def list_exercise_types(self):
        """The predefined exercise types with their MET values."""
        return self.fetch_all("SELECT * FROM exercise_types ORDER BY type_id")

    def get_exercise_type(self, name):
        """One exercise type by name, or None."""
        return self.fetch_one("SELECT * FROM exercise_types WHERE name = %s", (name,))

    def add_exercise(self, user_id, type_id, date, minutes, intensity, note, calories):
        """Insert one exercise session and return its id."""
        return self.insert(
            "INSERT INTO exercises (user_id, type_id, date, duration_minutes, intensity, "
            "note, calories_burned) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (user_id, type_id, date, minutes, intensity, note or None, calories))

    def get_exercise_session(self, user_id, session_id):
        """One exercise session with its type name, or None."""
        return self.fetch_one(
            "SELECT e.*, t.name AS type_name FROM exercises e "
            "JOIN exercise_types t ON t.type_id = e.type_id "
            "WHERE e.user_id = %s AND e.session_id = %s", (user_id, session_id))

    def update_exercise(self, user_id, session_id, type_id, date, minutes,
                        intensity, note, calories):
        """Edit one exercise session. False when owned by another user."""
        cursor = self.execute(
            "UPDATE exercises SET type_id = %s, date = %s, duration_minutes = %s, "
            "intensity = %s, note = %s, calories_burned = %s "
            "WHERE user_id = %s AND session_id = %s",
            (type_id, date, minutes, intensity, note or None, calories,
             user_id, session_id))
        return cursor.rowcount == 1

    def delete_exercise(self, user_id, session_id):
        """Delete one exercise session. False when owned by another user."""
        cursor = self.execute(
            "DELETE FROM exercises WHERE user_id = %s AND session_id = %s",
            (user_id, session_id))
        return cursor.rowcount == 1

    def get_daily_active_minutes(self, user_id, date):
        """Total exercise minutes for one date."""
        row = self.fetch_one(
            "SELECT COALESCE(SUM(duration_minutes), 0) AS total FROM exercises "
            "WHERE user_id = %s AND date = %s", (user_id, date))
        return row["total"]

    def get_daily_calories(self, user_id, date):
        """Total estimated calories for one date."""
        row = self.fetch_one(
            "SELECT COALESCE(SUM(calories_burned), 0) AS total FROM exercises "
            "WHERE user_id = %s AND date = %s", (user_id, date))
        return row["total"]

    # water (FR-07, FR-16)
    def add_water_entry(self, user_id, date, timestamp, amount_ml):
        """Insert one water entry and return its id."""
        return self.insert(
            "INSERT INTO water (user_id, date, timestamp, amount_ml) VALUES (%s, %s, %s, %s)",
            (user_id, date, timestamp, amount_ml))

    def get_water_entry(self, user_id, water_id):
        """One water entry, or None."""
        return self.fetch_one("SELECT * FROM water WHERE user_id = %s AND water_id = %s",
                              (user_id, water_id))

    def update_water_entry(self, user_id, water_id, date, amount_ml):
        """Edit one water entry. False when owned by another user."""
        cursor = self.execute(
            "UPDATE water SET date = %s, amount_ml = %s WHERE user_id = %s AND water_id = %s",
            (date, amount_ml, user_id, water_id))
        return cursor.rowcount == 1

    def delete_water_entry(self, user_id, water_id):
        """Delete one water entry. False when owned by another user."""
        cursor = self.execute("DELETE FROM water WHERE user_id = %s AND water_id = %s",
                              (user_id, water_id))
        return cursor.rowcount == 1

    def get_daily_water_total(self, user_id, date):
        """Total millilitres for one date."""
        row = self.fetch_one(
            "SELECT COALESCE(SUM(amount_ml), 0) AS total FROM water "
            "WHERE user_id = %s AND date = %s", (user_id, date))
        return row["total"]

    # sleep (FR-08, FR-16)
    def get_sleep(self, user_id, date):
        """The single sleep record for a date, or None."""
        return self.fetch_one(
            "SELECT sleep_id, bed_time, wake_time, total_hours, status FROM sleep "
            "WHERE user_id = %s AND date = %s", (user_id, date))

    def save_sleep(self, user_id, date, bed_time, wake_time, hours, status):
        """One sleep record per date: insert, or replace the existing one."""
        self.execute(
            "INSERT INTO sleep (user_id, date, bed_time, wake_time, total_hours, status) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
            "bed_time = %s, wake_time = %s, total_hours = %s, status = %s",
            (user_id, date, bed_time, wake_time, hours, status,
             bed_time, wake_time, hours, status))

    def get_sleep_by_id(self, user_id, sleep_id):
        """One sleep record by id, or None."""
        return self.fetch_one(
            "SELECT sleep_id, date, bed_time, wake_time, total_hours, status FROM sleep "
            "WHERE user_id = %s AND sleep_id = %s", (user_id, sleep_id))

    def update_sleep(self, user_id, sleep_id, date, bed_time, wake_time, hours, status):
        """Edit one sleep record. False when owned by another user."""
        cursor = self.execute(
            "UPDATE sleep SET date = %s, bed_time = %s, wake_time = %s, total_hours = %s, "
            "status = %s WHERE user_id = %s AND sleep_id = %s",
            (date, bed_time, wake_time, hours, status, user_id, sleep_id))
        return cursor.rowcount == 1

    def delete_sleep(self, user_id, sleep_id):
        """Delete one sleep record. False when owned by another user."""
        cursor = self.execute("DELETE FROM sleep WHERE user_id = %s AND sleep_id = %s",
                              (user_id, sleep_id))
        return cursor.rowcount == 1

    # weight (FR-09, FR-03, FR-16)
    def record_weight(self, user_id, date, weight_kg, bmi, category):
        """Store one weight per date and refresh the user's latest weight and BMI."""
        with self.db.transaction():
            self.execute(
                "INSERT INTO weights (user_id, date, weight_kg, bmi, bmi_category) "
                "VALUES (%s, %s, %s, %s, %s) ON DUPLICATE KEY UPDATE "
                "weight_kg = %s, bmi = %s, bmi_category = %s",
                (user_id, date, weight_kg, bmi, category, weight_kg, bmi, category))
            latest = self.get_latest_weight_record(user_id)
            self.execute("UPDATE users SET weight_kg = %s, bmi = %s WHERE user_id = %s",
                         (latest["weight_kg"], latest["bmi"], user_id))

    def get_latest_weight_record(self, user_id):
        """Most recent weight row, or None."""
        return self.fetch_one(
            "SELECT weight_id, date, weight_kg, bmi, bmi_category FROM weights "
            "WHERE user_id = %s ORDER BY date DESC, weight_id DESC LIMIT 1", (user_id,))

    def get_first_weight_record(self, user_id):
        """Earliest weight row, or None."""
        return self.fetch_one(
            "SELECT date, weight_kg FROM weights WHERE user_id = %s "
            "ORDER BY date ASC, weight_id ASC LIMIT 1", (user_id,))

    def get_weight_record(self, user_id, weight_id):
        """One weight row by id, or None."""
        return self.fetch_one(
            "SELECT * FROM weights WHERE user_id = %s AND weight_id = %s",
            (user_id, weight_id))

    def update_weight(self, user_id, weight_id, date, weight_kg, bmi, category):
        """Edit one weight row and refresh the account. False when not owned."""
        with self.db.transaction():
            cursor = self.execute(
                "UPDATE weights SET date = %s, weight_kg = %s, bmi = %s, bmi_category = %s "
                "WHERE user_id = %s AND weight_id = %s",
                (date, weight_kg, bmi, category, user_id, weight_id))
            if cursor.rowcount != 1:
                return False
            latest = self.get_latest_weight_record(user_id)
            self.execute("UPDATE users SET weight_kg = %s, bmi = %s WHERE user_id = %s",
                         (latest["weight_kg"], latest["bmi"], user_id))
        return True

    def delete_weight(self, user_id, weight_id):
        """Delete one weight row and refresh the account. False when not owned."""
        with self.db.transaction():
            cursor = self.execute(
                "DELETE FROM weights WHERE user_id = %s AND weight_id = %s",
                (user_id, weight_id))
            if cursor.rowcount != 1:
                return False
            latest = self.get_latest_weight_record(user_id)
            if latest:
                self.execute("UPDATE users SET weight_kg = %s, bmi = %s WHERE user_id = %s",
                             (latest["weight_kg"], latest["bmi"], user_id))
        return True

    def get_latest_weight(self, user_id):
        """Latest logged weight, falling back to the profile weight."""
        record = self.get_latest_weight_record(user_id)
        if record:
            return record["weight_kg"]
        row = self.fetch_one("SELECT weight_kg FROM users WHERE user_id = %s", (user_id,))
        return row["weight_kg"] if row else None

    # range aggregates (FR-12, FR-14, FR-15, FR-18, FR-20)
    def daily_aggregates(self, user_id, date_from, date_to):
        """Per-day steps, active minutes, calories, water and sleep in a range.

        Returns {date_str: {"steps", "active_minutes", "calories", "water_ml",
        "sleep_hours"}}; days with no records simply do not appear.
        """
        out = {}

        def bucket(day, **values):
            """Add ``values`` into the aggregate slot for ``day``."""
            slot = out.setdefault(str(day), {"steps": 0, "active_minutes": 0,
                                             "calories": 0, "water_ml": 0, "sleep_hours": 0.0})
            slot.update(values)

        for row in self.fetch_all(
                "SELECT date, step_count FROM steps WHERE user_id = %s "
                "AND date BETWEEN %s AND %s", (user_id, date_from, date_to)):
            bucket(row["date"], steps=row["step_count"])
        for row in self.fetch_all(
                "SELECT date, SUM(duration_minutes) AS m, SUM(calories_burned) AS c "
                "FROM exercises WHERE user_id = %s AND date BETWEEN %s AND %s GROUP BY date",
                (user_id, date_from, date_to)):
            bucket(row["date"], active_minutes=int(row["m"]), calories=int(row["c"]))
        for row in self.fetch_all(
                "SELECT date, SUM(amount_ml) AS w FROM water WHERE user_id = %s "
                "AND date BETWEEN %s AND %s GROUP BY date", (user_id, date_from, date_to)):
            bucket(row["date"], water_ml=int(row["w"]))
        for row in self.fetch_all(
                "SELECT date, total_hours FROM sleep WHERE user_id = %s "
                "AND date BETWEEN %s AND %s", (user_id, date_from, date_to)):
            bucket(row["date"], sleep_hours=float(row["total_hours"]))
        return out

    def record_dates(self, user_id, date_from, date_to):
        """Every date in a range that has at least one record of any kind."""
        rows = self.fetch_all(
            "(SELECT date FROM steps WHERE user_id = %s AND date BETWEEN %s AND %s) "
            "UNION (SELECT date FROM exercises WHERE user_id = %s AND date BETWEEN %s AND %s) "
            "UNION (SELECT date FROM water WHERE user_id = %s AND date BETWEEN %s AND %s) "
            "UNION (SELECT date FROM sleep WHERE user_id = %s AND date BETWEEN %s AND %s) "
            "UNION (SELECT date FROM weights WHERE user_id = %s AND date BETWEEN %s AND %s)",
            (user_id, date_from, date_to) * 5)
        return {str(r["date"]) for r in rows}

    def weight_series(self, user_id, date_from, date_to):
        """(date, weight) pairs in a range, oldest first."""
        return [(str(r["date"]), float(r["weight_kg"])) for r in self.fetch_all(
            "SELECT date, weight_kg FROM weights WHERE user_id = %s "
            "AND date BETWEEN %s AND %s ORDER BY date", (user_id, date_from, date_to))]

    def total_steps(self, user_id):
        """Lifetime step total (badge rule: 100,000 total steps)."""
        row = self.fetch_one(
            "SELECT COALESCE(SUM(step_count), 0) AS total FROM steps WHERE user_id = %s",
            (user_id,))
        return int(row["total"])

    def first_record_date(self, user_id):
        """Earliest date with any record of any kind, or None."""
        row = self.fetch_one(
            "SELECT MIN(d) AS d FROM ("
            "SELECT MIN(date) AS d FROM steps WHERE user_id = %s "
            "UNION ALL SELECT MIN(date) FROM exercises WHERE user_id = %s "
            "UNION ALL SELECT MIN(date) FROM water WHERE user_id = %s "
            "UNION ALL SELECT MIN(date) FROM sleep WHERE user_id = %s "
            "UNION ALL SELECT MIN(date) FROM weights WHERE user_id = %s) t",
            (user_id, user_id, user_id, user_id, user_id))
        return str(row["d"]) if row and row["d"] else None

    # history view (FR-16)
    def list_steps(self, user_id, date_from, date_to, order="desc"):
        """Steps rows in a range for the history table."""
        direction = "ASC" if order == "asc" else "DESC"
        return self.fetch_all(
            f"SELECT step_id AS id, date, step_count AS value FROM steps "
            f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {direction}",
            (user_id, date_from, date_to))

    def list_exercises(self, user_id, date_from, date_to, type_name=None, order="desc"):
        """Exercise sessions in a range, optionally filtered by type name."""
        direction = "ASC" if order == "asc" else "DESC"
        sql = ("SELECT e.session_id AS id, e.date, t.name AS type, e.duration_minutes AS value, "
               "e.intensity, e.note, e.calories_burned FROM exercises e "
               "JOIN exercise_types t ON t.type_id = e.type_id "
               "WHERE e.user_id = %s AND e.date BETWEEN %s AND %s")
        params = [user_id, date_from, date_to]
        if type_name:
            sql += " AND t.name = %s"
            params.append(type_name)
        return self.fetch_all(sql + f" ORDER BY e.date {direction}, e.session_id {direction}",
                              params)

    def list_water(self, user_id, date_from, date_to, order="desc"):
        """Water entries in a range for the history table."""
        direction = "ASC" if order == "asc" else "DESC"
        return self.fetch_all(
            f"SELECT water_id AS id, date, amount_ml AS value, timestamp FROM water "
            f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {direction}",
            (user_id, date_from, date_to))

    def list_sleep(self, user_id, date_from, date_to, order="desc"):
        """Sleep records in a range for the history table."""
        direction = "ASC" if order == "asc" else "DESC"
        return self.fetch_all(
            f"SELECT sleep_id AS id, date, total_hours AS value, bed_time, wake_time, status "
            f"FROM sleep WHERE user_id = %s AND date BETWEEN %s AND %s "
            f"ORDER BY date {direction}", (user_id, date_from, date_to))

    def list_weights(self, user_id, date_from, date_to, order="desc"):
        """Weight rows in a range for the history table."""
        direction = "ASC" if order == "asc" else "DESC"
        return self.fetch_all(
            f"SELECT weight_id AS id, date, weight_kg AS value, bmi, bmi_category FROM weights "
            f"WHERE user_id = %s AND date BETWEEN %s AND %s ORDER BY date {direction}",
            (user_id, date_from, date_to))
