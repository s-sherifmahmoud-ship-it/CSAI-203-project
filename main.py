"""Entry point: python main.py"""
import logging

import config


def main():
    """Command-line / program entry point."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=config.LOG_PATH, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    from app import SHFTApp  # imported late so logging is configured first
    SHFTApp().run()


if __name__ == "__main__":
    main()
