"""Create sample data for demos and for the TA.

Usage:  python seed_data.py          (adds the demo user if missing)
        python seed_data.py --reset  (deletes the database first)

Demo login:  username  demo_user   password  Demo1234
"""
import argparse
import random
from datetime import date, timedelta

import config
from controllers.result import Session
from core import Core
from main import with_database

DEMO_USER, DEMO_PASSWORD = "demo_user", "Demo1234"


def seed(db, days=14):
    """Create the demo user with 15 days of records, two goals, two reminders and badges."""
    session = Session()
    parts = Core.instance().build(session, db)
    users, health, calc = parts.users, parts.health_model, Core.instance().calc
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
    add_engagement(parts, session, uid)
    return uid


def add_engagement(parts, session, uid):
    """Goals, reminders, streaks, badges and today's challenge for the demo user."""
    session.start(uid, DEMO_USER, "Demo User")
    deadline = (date.today() + timedelta(days=30)).isoformat()
    parts.insight.create_goal("total_steps", "50000", deadline)
    parts.insight.create_goal("weekly_exercise", "150", deadline)
    parts.engagement.save_reminder("Drink a glass of water", "10:00", "daily", [], "Water")
    parts.engagement.save_reminder("Evening stretch", "19:30", "days", ["Mon", "Wed", "Fri"], "Exercise")
    parts.engagement.after_record_change()
    parts.engagement.get_challenge()
    session.clear()


def main():
    """Command-line / program entry point."""
    parser = argparse.ArgumentParser(description="Seed the SHFT database with demo data.")
    parser.add_argument("--reset", action="store_true", help="delete the database first")
    args = parser.parse_args()

    def prepare():
        """Open the database (and empty it first with --reset)."""
        db = Core.instance().new_database()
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
