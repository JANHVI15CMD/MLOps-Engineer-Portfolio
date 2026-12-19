"""Data models for the Smart Expense Tracker."""

import math
from datetime import date
from enum import Enum

ALLOWED_PAYMENT_MODES = ("Cash", "UPI", "Card", "Net Banking", "Other")


class TransactionType(Enum):
    """Kind of transaction: money coming in or going out."""

    INCOME = "Income"
    EXPENSE = "Expense"


class Transaction:
    """A single income or expense record.

    All validation happens in __init__, so an invalid Transaction
    can never exist anywhere else in the app.
    """

    def __init__(
        self,
        transaction_id,
        transaction_type,
        amount,
        category,
        txn_date,
        description,
        payment_mode,
    ):
        self.transaction_id = self._validate_id(transaction_id)
        self.transaction_type = self._validate_type(transaction_type)
        self.amount = self._validate_amount(amount)
        self.category = self._validate_text(category, "Category").lower()
        self.txn_date = self._validate_date(txn_date)
        self.description = self._validate_text(description, "Description")
        self.payment_mode = self._validate_payment_mode(payment_mode)

    # ---------- validation helpers ----------

    @staticmethod
    def _validate_id(transaction_id):
        if (
            isinstance(transaction_id, bool)
            or not isinstance(transaction_id, int)
            or transaction_id <= 0
        ):
            raise ValueError("Transaction ID must be a positive whole number.")
        return transaction_id

    @staticmethod
    def _validate_type(transaction_type):
        if not isinstance(transaction_type, TransactionType):
            raise ValueError("Transaction type must be Income or Expense.")
        return transaction_type

    @staticmethod
    def _validate_amount(amount):
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            raise ValueError("Amount must be a number.")
        if not math.isfinite(amount):
            raise ValueError("Amount must be a valid number.")
        if amount <= 0:
            raise ValueError("Amount must be greater than zero.")
        return round(amount, 2)

    @staticmethod
    def _validate_text(value, field_name):
        if value is None or not str(value).strip():
            raise ValueError(f"{field_name} cannot be empty.")
        return str(value).strip()

    @staticmethod
    def _validate_date(txn_date):
        if isinstance(txn_date, str):
            try:
                txn_date = date.fromisoformat(txn_date.strip())
            except ValueError:
                raise ValueError("Invalid date. Use the format YYYY-MM-DD.")
        if not isinstance(txn_date, date):
            raise ValueError("Date must be a valid date.")
        if txn_date > date.today():
            raise ValueError("Date cannot be in the future.")
        return txn_date

    @staticmethod
    def _validate_payment_mode(payment_mode):
        mode = Transaction._validate_text(payment_mode, "Payment mode")
        for allowed in ALLOWED_PAYMENT_MODES:
            if mode.lower() == allowed.lower():
                return allowed
        raise ValueError(
            "Payment mode must be one of: " + ", ".join(ALLOWED_PAYMENT_MODES)
        )

    # ---------- conversion ----------

    def to_dict(self):
        """Return a JSON-friendly dictionary."""
        return {
            "transaction_id": self.transaction_id,
            "transaction_type": self.transaction_type.value,
            "amount": self.amount,
            "category": self.category,
            "date": self.txn_date.isoformat(),
            "description": self.description,
            "payment_mode": self.payment_mode,
        }

    @classmethod
    def from_dict(cls, data):
        """Build a Transaction from a dictionary (e.g. loaded from JSON)."""
        try:
            return cls(
                transaction_id=data["transaction_id"],
                transaction_type=TransactionType(data["transaction_type"]),
                amount=data["amount"],
                category=data["category"],
                txn_date=data["date"],
                description=data["description"],
                payment_mode=data["payment_mode"],
            )
        except KeyError as missing:
            raise ValueError(f"Missing field in saved data: {missing}")

    def __str__(self):
        sign = "+" if self.transaction_type is TransactionType.INCOME else "-"
        return (
            f"[{self.transaction_id}] {self.txn_date.isoformat()} | "
            f"{self.transaction_type.value:<7} | {sign}{self.amount:.2f} | "
            f"{self.category} | {self.payment_mode} | {self.description}"
        )

    def __repr__(self):
        return f"Transaction({self.to_dict()!r})"