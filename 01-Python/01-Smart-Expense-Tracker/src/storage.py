"""JSON persistence for transactions and budgets."""

import json
import logging
import os
import tempfile
from pathlib import Path

from .models import Transaction

logger = logging.getLogger(__name__)

# <project root>/data
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class StorageError(Exception):
    """Raised when data cannot be saved."""


class JsonStorage:
    """Reads and writes transactions and budgets as JSON files.

    transactions.json -> list of transaction dictionaries
    budgets.json      -> {"2026-12": {"food": 5000.0, "travel": 2000.0}}
    """

    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
        self.transactions_file = self.data_dir / "transactions.json"
        self.budgets_file = self.data_dir / "budgets.json"

    # ---------- transactions ----------

    def load_transactions(self):
        """Return a list of Transaction objects. Bad records are skipped."""
        raw = self._read_json(self.transactions_file, default=[])
        if not isinstance(raw, list):
            logger.error("%s must contain a list; ignoring it.", self.transactions_file.name)
            return []

        transactions = []
        for index, record in enumerate(raw, start=1):
            try:
                transactions.append(Transaction.from_dict(record))
            except (ValueError, TypeError) as error:
                logger.warning("Skipping invalid record #%d: %s", index, error)
        logger.info("Loaded %d transactions.", len(transactions))
        return transactions

    def save_transactions(self, transactions):
        """Save a list of Transaction objects."""
        self._write_json(self.transactions_file, [t.to_dict() for t in transactions])
        logger.info("Saved %d transactions.", len(transactions))

    # ---------- budgets ----------

    def load_budgets(self):
        """Return {"YYYY-MM": {category: limit}}."""
        raw = self._read_json(self.budgets_file, default={})
        if not isinstance(raw, dict):
            logger.error("%s must contain an object; ignoring it.", self.budgets_file.name)
            return {}
        return raw

    def save_budgets(self, budgets):
        self._write_json(self.budgets_file, budgets)
        logger.info("Saved budgets.")

    # ---------- low-level helpers ----------

    def _read_json(self, path, default):
        """Read a JSON file. Missing file -> default. Corrupt file -> backup + default."""
        if not path.exists():
            return default
        try:
            with open(path, "r", encoding="utf-8") as file:
                return json.load(file)
        except json.JSONDecodeError:
            backup = path.with_suffix(path.suffix + ".corrupt")
            os.replace(path, backup)
            logger.error("%s is corrupt. Moved to %s and starting fresh.", path.name, backup.name)
            return default
        except OSError as error:
            logger.error("Could not read %s: %s", path.name, error)
            raise StorageError(f"Could not read {path.name}: {error}")

    def _write_json(self, path, data):
        """Write safely: temp file first, then replace, so a crash never half-writes."""
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(dir=self.data_dir, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    json.dump(data, file, indent=2)
                os.replace(temp_name, path)
            except BaseException:
                if os.path.exists(temp_name):
                    os.remove(temp_name)
                raise
        except OSError as error:
            logger.error("Could not write %s: %s", path.name, error)
            raise StorageError(f"Could not save {path.name}: {error}")