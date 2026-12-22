"""The test phase: run every unit test script and print one summary table.

    python run_tests.py                 run everything (database tests skip if MySQL is unreachable)
    python run_tests.py --require-db    fail instead of skipping when MySQL is unreachable (CI, Docker)
    python run_tests.py --no-db         run only the tests that need no database
    python run_tests.py -v              list every test
    python run_tests.py --report FILE   also save the summary to a text file

The exit code is 0 only when every test passed.
"""
import argparse
import io
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def script_names():
    """Names of the test scripts in tests/, in alphabetical order."""
    return sorted(p.stem for p in (ROOT / "tests").glob("test_*.py"))


def run_script(name, verbose):
    """Run one script. Returns (result, seconds, text output)."""
    suite = unittest.defaultTestLoader.loadTestsFromName(f"tests.{name}")
    stream = io.StringIO()
    runner = unittest.TextTestRunner(stream=stream, verbosity=2 if verbose else 1)
    started = time.perf_counter()
    result = runner.run(suite)
    return result, time.perf_counter() - started, stream.getvalue()


def database_skips(result):
    """How many tests were skipped because MySQL could not be reached."""
    return sum(1 for _, reason in result.skipped if "MySQL is not available" in reason)


def summary_table(rows):
    """A text table with one line per test script and a total line."""
    lines = [f"{'Test script':<30}{'Tests':>7}{'Passed':>8}{'Failed':>8}{'Errors':>8}{'Skipped':>9}{'Seconds':>9}"]
    lines.append("-" * len(lines[0]))
    totals = [0, 0, 0, 0, 0, 0.0]
    for name, result, seconds in rows:
        failed, errors, skipped = len(result.failures), len(result.errors), len(result.skipped)
        passed = result.testsRun - failed - errors - skipped
        lines.append(f"{name:<30}{result.testsRun:>7}{passed:>8}{failed:>8}{errors:>8}{skipped:>9}{seconds:>9.1f}")
        for i, value in enumerate((result.testsRun, passed, failed, errors, skipped, seconds)):
            totals[i] += value
    lines.append("-" * len(lines[0]))
    lines.append(f"{'TOTAL':<30}{totals[0]:>7}{totals[1]:>8}{totals[2]:>8}{totals[3]:>8}{totals[4]:>9}{totals[5]:>9.1f}")
    return "\n".join(lines)


def main():
    """Run all test scripts and return the exit code."""
    parser = argparse.ArgumentParser(description="Run the SHFT unit tests.")
    parser.add_argument("--require-db", action="store_true", help="treat 'MySQL not reachable' as a failure")
    parser.add_argument("--no-db", action="store_true", help="skip the tests that need MySQL")
    parser.add_argument("-v", "--verbose", action="store_true", help="list every test")
    parser.add_argument("--report", help="save the summary to this file")
    args = parser.parse_args()
    if args.no_db:
        os.environ["SHFT_SKIP_DB_TESTS"] = "1"

    names = script_names()
    print(f"Test phase: {len(names)} test scripts\n")
    rows, details, db_skipped = [], [], 0
    for name in names:
        result, seconds, output = run_script(name, args.verbose)
        rows.append((name, result, seconds))
        db_skipped += database_skips(result)
        status = "ok" if result.wasSuccessful() else "FAILED"
        print(f"  {name:<30}{result.testsRun:>4} tests  {status}")
        if not result.wasSuccessful() or args.verbose:
            details.append(output)
    table = summary_table(rows)
    print("\n" + table)
    for text in details:
        print("\n" + text)

    failed = any(not result.wasSuccessful() for _, result, _ in rows)
    if db_skipped and not args.no_db:
        print(f"\n{db_skipped} tests were skipped because MySQL could not be reached "
              "(see README: start the MySQL server, or use docker compose).")
        failed = failed or args.require_db
    if args.report:
        Path(args.report).write_text(table + "\n", encoding="utf-8")
    print("\nRESULT:", "FAILED" if failed else "PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
