"""Entry point: python main.py"""
import argparse
import getpass
import logging
import sys
import time

import config


def with_database(action):
    """Run a database action, asking for the MySQL password if it is needed."""
    from db_manager import AccessDeniedError, ServerUnavailableError

    def run_action():
        """Retry for SHFT_DB_WAIT_SECONDS while the server is still starting (Docker)."""
        deadline = time.time() + config.DB_WAIT_SECONDS
        while True:
            try:
                return action()
            except ServerUnavailableError:
                if time.time() >= deadline:
                    raise
                time.sleep(2)

    try:
        try:
            return run_action()
        except AccessDeniedError:
            if not sys.stdin.isatty():
                raise
            config.MYSQL["password"] = getpass.getpass(
                f"MySQL password for user '{config.MYSQL['user']}': ")
            return run_action()
    except AccessDeniedError:
        sys.exit("MySQL did not accept that user name and password. "
                 "Check SHFT_MYSQL_USER and SHFT_MYSQL_PASSWORD, or MYSQL in config.py.")
    except ServerUnavailableError:
        sys.exit(f"Could not reach MySQL at {config.MYSQL['host']}:{config.MYSQL['port']}. "
                 "Start the MySQL server, then run this again.")


def main():
    """Command-line / program entry point."""
    parser = argparse.ArgumentParser(description=f"Run the {config.APP_NAME}.")
    parser.add_argument("--restore", action="store_true",
                        help="restore the latest backup, then start")
    parser.add_argument("--no-browser", action="store_true", help="do not open the web browser")
    args = parser.parse_args()

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=config.LOG_PATH, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from app import SHFTApp  # imported late so logging is configured first
    app = SHFTApp()
    with_database(lambda: app.prepare_database(restore=args.restore))
    app.run(open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
