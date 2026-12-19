"""Create sample data for demos and for the TA.

Usage:  python seed_data.py          (adds the demo user if missing)
        python seed_data.py --reset  (deletes the database first)

Demo login:  username  demo_user   password  Demo1234
"""
import argparse
import random
from datetime import date, timedelta

import config
from db_manager import DatabaseManager
from main import with_database
from models.health_records import HealthRecordModel
from models.user_profile import UserModel
from services.analytics import CalculationService

DEMO_USER, DEMO_PASSWORD = "demo_user", "Demo1234"


def seed(db, days=14):
    """Seed."""
    users, health, calc = UserModel(db), HealthRecordModel(db), CalculationService()
    if users.username_exists(DEMO_USER):
        return None
    today = date.today()
    start = (today - timedelta(days=days)).isoformat()
    uid = users.register_user(DEMO_USER, DEMO_PASSWORD, "Demo User", "demo@example.com", today=start)
    users.update_profile(uid, age=24, gender="Other", height_cm=172, activity_level="Moderate")
    rng = random.Random(42)
    types = {t["name"]: t for t in health.list_exercise_types()}
    weight = 70.0
    for offset in range(days, -1, -1):
        d = (today - timedelta(days=offset)).isoformat()
        weight = round(weight - rng.uniform(0.0, 0.2), 1)
        bmi = calc.calculate_bmi(weight, 172)
        health.record_weight(uid, d, weight, bmi, calc.bmi_category(bmi))
        health.save_steps(uid, d, rng.randint(3000, 11000))
        name = rng.choice(["Walking", "Running", "Cycling", "Yoga"])
        minutes, intensity = rng.choice([20, 30, 45, 60]), rng.choice(config.INTENSITIES)
        kcal = calc.estimate_calories(calc.get_met(types[name], intensity), weight, minutes)
        health.add_exercise(uid, types[name]["type_id"], d, minutes, intensity, "Seed data", kcal)
        for ml in rng.sample([250, 250, 500, 500, 750], 4):
            health.add_water_entry(uid, d, f"{d}T12:00:00", ml)
        hours = round(rng.uniform(5.5, 9.0), 1)
        health.save_sleep(uid, d, None, None, hours, calc.classify_sleep(hours, 8.0))
    return uid


def main():
    """Command-line / program entry point."""
    parser = argparse.ArgumentParser(description="Seed the SHFT database with demo data.")
    parser.add_argument("--reset", action="store_true", help="delete the database first")
    args = parser.parse_args()

    def prepare():
        db = DatabaseManager()
        if args.reset:
            db.drop_database()
        db.initialize_db()
        return db

    db = with_database(prepare)
    uid = seed(db)
    db.close()
    print(f"Database: {config.MYSQL['database']} on {config.MYSQL['host']}")
    print("Demo user already exists." if uid is None else
          f"Created '{DEMO_USER}' (password {DEMO_PASSWORD}) with 15 days of records.")


if __name__ == "__main__":
    main()
