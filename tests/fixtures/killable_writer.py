"""Open a transaction, signal readiness, then wait to be SIGKILLed.

Used by test_database_reliability to simulate force-closing the application
in the middle of a save (NFR-04): after the kill, InnoDB must roll the
transaction back so no half-written record remains.

Usage: killable_writer.py <marker-file> <user-id> <weight>
Environment: SHFT_MYSQL_* pointing at the test database.
"""
import sys
import time
from pathlib import Path

# The script is executed by path, so the repository root is not on sys.path;
# add it (tests/fixtures -> tests -> repo root) before importing the app.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from db_manager import DatabaseManager  # noqa: E402


def main():
    """Run one interrupted multi-statement save and wait for the kill."""
    marker, user_id, weight = Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
    db = DatabaseManager()
    with db.transaction():
        db.execute(
            "INSERT INTO weights (user_id, date, weight_kg, bmi, bmi_category) "
            "VALUES (%s, %s, %s, %s, %s)",
            (user_id, "2000-01-01", weight, 22.0, "Normal"))
        db.execute("UPDATE users SET weight_kg = %s WHERE user_id = %s",
                   (weight, user_id))
        marker.write_text("inside-transaction", encoding="utf-8")
        time.sleep(60)  # the parent kills the process while we sit here
    db.close()


if __name__ == "__main__":
    main()
