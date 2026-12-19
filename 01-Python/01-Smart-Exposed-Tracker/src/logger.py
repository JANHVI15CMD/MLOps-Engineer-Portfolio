"""Logging setup. Call setup_logging() once, at app start."""

import logging
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"


def setup_logging(level=logging.INFO):
    """Send logs to logs/app.log (not to the console, so the CLI stays clean)."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=[logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8")],
    )