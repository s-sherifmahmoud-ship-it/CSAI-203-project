"""Create sample data for demos and for the TA (NFR-01 test data too).

Usage:  python seed_data.py            (adds the demo user if missing)
        python seed_data.py --reset    (drops the database first)
        python seed_data.py --days 90  (more history, e.g. for performance runs)

Demo login:  username  demo_user   password  Demo1234
"""
import argparse
import random
from datetime import date, datetime, timedelta

import config
from controllers.challenge_controller import ChallengeController
from controllers.progress_controller import ProgressController
from controllers.result import Session
from db_manager import DatabaseManager
from core import Core
from repositories.factory import RepositoryFactory
from services.analytics import CalculationService

DEMO_USER, DEMO_PASSWORD = "demo_user", "Demo1234"


def seed_records(repos, calc, uid, days, today):
    """Write ``days`` days of varied records for the demo user."""
    rng = random.Random(42)
    types = {t["name"]: t for t in repos.health.list_exercise_types()}
    weight = 70.0
    for offset in range(days, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        # Bounded decline: a multi-year seed must stay inside the schema's
        # weights CHECK constraint (weight_kg BETWEEN 20 AND 300).
        weight = round(max(45.0, weight - rng.uniform(0.0, 0.15)), 1)
        bmi = calc.calculate_bmi(weight, 172)
        repos.health.record_weight(uid, day, weight, bmi, calc.bmi_category(bmi))
        repos.health.save_steps(uid, day, rng.randint(3_000, 11_000))
        name = rng.choice(["Walking", "Running", "Cycling", "Yoga"])
        minutes, intensity = rng.choice([20, 30, 45, 60]), rng.choice(config.INTENSITIES)
        kcal = calc.estimate_calories(calc.get_met(types[name], intensity), weight, minutes)
        repos.health.add_exercise(uid, types[name]["type_id"], day, minutes, intensity,
                                  "Seed data", kcal)
        for ml in rng.sample([250, 250, 500, 500, 750], 4):
            repos.health.add_water_entry(uid, day, f"{day}T12:00:00", ml)
        hours = round(rng.uniform(5.5, 9.0), 1)
        repos.health.save_sleep(uid, day, None, None, hours,
                                calc.classify_sleep(hours, config.DEFAULT_TARGETS["sleep_hours"]))


def seed_features(repos, uid, today):
    """Add one goal and one reminder so every screen has demo content."""
    if not repos.goals.list_goals(uid):
        repos.goals.create_goal(uid, "weight", 68.0, 70.0,
                                (today + timedelta(days=45)).isoformat())
        repos.goals.create_goal(uid, "weekly_exercise", 150, 0,
                                (today + timedelta(days=30)).isoformat())
    if not repos.reminders.list_reminders(uid):
        repos.reminders.create_reminder(uid, "Drink a glass of water", "10:30",
                                        "Daily", "Water")
        repos.reminders.create_reminder(uid, "Evening walk", "18:00", "Mon,Wed,Fri",
                                        "Exercise")


def run_seed(db, days, today=None):
    """Seed the database (idempotent) and return the demo user id, or None."""
    today = today or date.today()
    repos = RepositoryFactory(db).create_all()
    if repos.users.username_exists(DEMO_USER):
        return None
    start = (today - timedelta(days=days)).isoformat()
    uid = repos.users.register_user(DEMO_USER, DEMO_PASSWORD, "Demo User",
                                    "demo@example.com", today=start)
    repos.users.update_profile(uid, age=24, gender="Other", height_cm=172,
                               activity_level="Moderate")
    calc = CalculationService()
    seed_records(repos, calc, uid, days, today)
    seed_features(repos, uid, today)
    # Run the recalculation engine once so streaks, badges and the challenge exist.
    session = Session()
    session.start(uid, DEMO_USER, "Demo User")
    ProgressController(session, repos, calc, db).after_record_change(today)
    ChallengeController(session, repos, calc, db).ensure_today(today)
    return uid


def main():
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description="Seed the SHFT database with demo data.")
    parser.add_argument("--reset", action="store_true", help="drop the database first")
    parser.add_argument("--days", type=int, default=14, help="days of history to create")
    args = parser.parse_args()

    db = DatabaseManager(backup_dir=Core.instance().backup_dir)
    try:
        if args.reset:
            db.drop_database()
        db.initialize_db()
        uid = run_seed(db, args.days)
    finally:
        db.close()
    print(f"Database: {config.MYSQL['database']} on {config.MYSQL['host']}")
    print("Demo user already exists." if uid is None else
          f"Created '{DEMO_USER}' (password {DEMO_PASSWORD}) with "
          f"{args.days + 1} days of records.")


if __name__ == "__main__":
    main()
