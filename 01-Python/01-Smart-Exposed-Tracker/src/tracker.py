"""Core business logic of the Smart Expense Tracker.

The tracker knows nothing about the CLI or about JSON. It only talks to
Transaction objects and to a storage object (JsonStorage by default).
"""

import logging
import math
from datetime import date, datetime

from .models import Transaction, TransactionType
from .storage import JsonStorage

logger = logging.getLogger(__name__)

# Alert when spending reaches 80% of a category budget.
BUDGET_WARNING_RATIO = 0.8

UPDATABLE_FIELDS = (
    "transaction_type",
    "amount",
    "category",
    "txn_date",
    "description",
    "payment_mode",
)


class TransactionNotFoundError(Exception):
    """Raised when a transaction ID does not exist."""


class ExpenseTracker:
    def __init__(self, storage=None):
        self.storage = storage or JsonStorage()
        self._transactions = self.storage.load_transactions()
        self._budgets = self.storage.load_budgets()

    # ================= transactions =================

    def add_transaction(
        self, transaction_type, amount, category, txn_date, description, payment_mode
    ):
        """Create, validate and save a new transaction. Returns it."""
        new_id = max((t.transaction_id for t in self._transactions), default=0) + 1
        transaction = Transaction(
            new_id, transaction_type, amount, category, txn_date, description, payment_mode
        )
        self._save_transactions(self._transactions + [transaction])
        logger.info("Added transaction %d.", new_id)
        return transaction

    def get_transaction(self, transaction_id):
        for transaction in self._transactions:
            if transaction.transaction_id == transaction_id:
                return transaction
        raise TransactionNotFoundError(f"No transaction found with ID {transaction_id}.")

    def get_all(self):
        """All transactions, oldest first."""
        return sorted(self._transactions, key=lambda t: (t.txn_date, t.transaction_id))

    def update_transaction(self, transaction_id, **changes):
        """Change one or more fields, e.g. update_transaction(3, amount=500).

        A brand-new Transaction is built from the merged values, so every
        validation rule runs again. If anything is invalid, nothing changes.
        """
        unknown = set(changes) - set(UPDATABLE_FIELDS)
        if unknown:
            raise ValueError(f"Cannot update field(s): {', '.join(sorted(unknown))}")

        old = self.get_transaction(transaction_id)
        fields = {
            "transaction_type": old.transaction_type,
            "amount": old.amount,
            "category": old.category,
            "txn_date": old.txn_date,
            "description": old.description,
            "payment_mode": old.payment_mode,
        }
        fields.update(changes)
        new = Transaction(transaction_id, **fields)

        updated = [new if t.transaction_id == transaction_id else t for t in self._transactions]
        self._save_transactions(updated)
        logger.info("Updated transaction %d: %s", transaction_id, ", ".join(changes))
        return new

    def delete_transaction(self, transaction_id):
        """Delete a transaction. (Asking 'are you sure?' is the CLI's job.)"""
        removed = self.get_transaction(transaction_id)
        updated = [t for t in self._transactions if t.transaction_id != transaction_id]
        self._save_transactions(updated)
        logger.info("Deleted transaction %d.", transaction_id)
        return removed

    def search(self, start_date=None, end_date=None, category=None, transaction_type=None):
        """Filter by date range, category and/or type. Unused filters are ignored."""
        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        if start and end and start > end:
            raise ValueError("Start date cannot be after end date.")
        wanted_type = self._parse_type(transaction_type)
        wanted_category = str(category).strip().lower() if category else None

        results = []
        for t in self.get_all():
            if start and t.txn_date < start:
                continue
            if end and t.txn_date > end:
                continue
            if wanted_category and t.category != wanted_category:
                continue
            if wanted_type and t.transaction_type is not wanted_type:
                continue
            results.append(t)
        return results

    # ================= totals =================

    def total_income(self, transactions=None):
        return self._total(transactions, TransactionType.INCOME)

    def total_expense(self, transactions=None):
        return self._total(transactions, TransactionType.EXPENSE)

    def balance(self, transactions=None):
        return round(self.total_income(transactions) - self.total_expense(transactions), 2)

    def _total(self, transactions, transaction_type):
        source = self._transactions if transactions is None else transactions
        return round(sum(t.amount for t in source if t.transaction_type is transaction_type), 2)

    # ================= budgets =================

    def set_budget(self, month, category, limit):
        """Set the spending limit for one category in one month ('YYYY-MM')."""
        month = self._validate_month(month)
        category = str(category).strip().lower()
        if not category:
            raise ValueError("Category cannot be empty.")
        try:
            limit = float(limit)
        except (TypeError, ValueError):
            raise ValueError("Budget limit must be a number.")
        if not math.isfinite(limit) or limit <= 0:
            raise ValueError("Budget limit must be greater than zero.")

        updated = {m: dict(limits) for m, limits in self._budgets.items()}
        updated.setdefault(month, {})[category] = round(limit, 2)
        self.storage.save_budgets(updated)
        self._budgets = updated
        logger.info("Budget set: %s / %s = %.2f", month, category, limit)

    def get_budgets(self, month):
        month = self._validate_month(month)
        return dict(self._budgets.get(month, {}))

    def spent_by_category(self, month):
        """{category: total expense} for the given month."""
        month = self._validate_month(month)
        spent = {}
        for t in self._transactions:
            if t.transaction_type is TransactionType.EXPENSE and t.txn_date.strftime("%Y-%m") == month:
                spent[t.category] = round(spent.get(t.category, 0.0) + t.amount, 2)
        return spent

    def budget_status(self, month):
        """One row per budgeted category: limit, spent, remaining, percent, status."""
        month = self._validate_month(month)
        spent_map = self.spent_by_category(month)
        rows = []
        for category, limit in sorted(self._budgets.get(month, {}).items()):
            if limit <= 0:
                continue
            spent = spent_map.get(category, 0.0)
            if spent > limit:
                status = "Exceeded"
            elif spent >= limit * BUDGET_WARNING_RATIO:
                status = "Warning"
            else:
                status = "OK"
            rows.append(
                {
                    "category": category,
                    "limit": limit,
                    "spent": spent,
                    "remaining": round(limit - spent, 2),
                    "percent": round(spent / limit * 100, 1),
                    "status": status,
                }
            )
        return rows

    def check_budget_alert(self, transaction):
        """Alert text if this expense pushed its category near/over budget, else None."""
        if transaction.transaction_type is not TransactionType.EXPENSE:
            return None
        month = transaction.txn_date.strftime("%Y-%m")
        for row in self.budget_status(month):
            if row["category"] != transaction.category or row["status"] == "OK":
                continue
            if row["status"] == "Exceeded":
                return (
                    f"ALERT: '{row['category']}' budget exceeded for {month}: "
                    f"spent {row['spent']:.2f} of {row['limit']:.2f}."
                )
            return (
                f"Warning: '{row['category']}' has used {row['percent']:.0f}% of its "
                f"{month} budget ({row['spent']:.2f} of {row['limit']:.2f})."
            )
        return None

    # ================= internal helpers =================

    def _save_transactions(self, updated):
        """Save first, then update memory, so a failed save changes nothing."""
        self.storage.save_transactions(updated)
        self._transactions = updated

    @staticmethod
    def _validate_month(month):
        try:
            return datetime.strptime(str(month).strip(), "%Y-%m").strftime("%Y-%m")
        except ValueError:
            raise ValueError("Invalid month. Use the format YYYY-MM.")

    @staticmethod
    def _parse_date(value):
        if value is None or isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value).strip())
        except ValueError:
            raise ValueError("Invalid date. Use the format YYYY-MM-DD.")

    @staticmethod
    def _parse_type(value):
        if value is None or isinstance(value, TransactionType):
            return value
        for kind in TransactionType:
            if str(value).strip().lower() == kind.value.lower():
                return kind
        raise ValueError("Transaction type must be Income or Expense.")