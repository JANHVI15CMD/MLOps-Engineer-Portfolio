"""Entry point. Run from the project folder:  python main.py"""

import sys

from src.cli import ExpenseCLI
from src.logger import setup_logging
from src.storage import StorageError
from src.tracker import ExpenseTracker


def main():
    setup_logging()
    try:
        tracker = ExpenseTracker()
    except StorageError as error:
        print(f"Could not start: {error}")
        sys.exit(1)
    ExpenseCLI(tracker).run()


if __name__ == "__main__":
    main()