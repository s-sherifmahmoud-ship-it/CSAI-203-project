"""Entry point: python main.py [--restore] [--no-browser]"""
import argparse
import logging
import threading
import webbrowser

import config


def main():
    """Parse the command line, prepare the database and start the server."""
    parser = argparse.ArgumentParser(description=f"Run the {config.APP_NAME}.")
    parser.add_argument("--restore", action="store_true",
                        help="restore the latest backup, then start")
    parser.add_argument("--no-browser", action="store_true",
                        help="do not open the web browser")
    args = parser.parse_args()

    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=config.LOG_PATH, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from app import create_app, prepare_database  # imported late: logging first

    prepare_database(restore=args.restore)
    app = create_app()
    url = f"http://{config.HOST}:{config.PORT}"
    print(f"{config.APP_NAME} is running at {url}  (press Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    app.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
