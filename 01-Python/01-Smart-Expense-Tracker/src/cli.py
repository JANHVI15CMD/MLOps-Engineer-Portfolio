"""Command-line interface for the Smart Expense Tracker.

The CLI only talks to the user. All rules live in models.py / tracker.py, so
whatever the CLI misses, the model still rejects with a ValueError.

input_fn and output_fn are parameters so tests can feed fake input.
"""

import logging
import math
from datetime import date, datetime

from .models import ALLOWED_PAYMENT_MODES, TransactionType
from .reports import (
    ReportError,
    category_report,
    export_category_report_csv,
    export_transactions_csv,
    format_category_report,
    format_monthly_summary,
    format_trend,
    monthly_summary,
    monthly_trend,
)
from .storage import StorageError
from .tracker import TransactionNotFoundError

logger = logging.getLogger(__name__)


# ================= input parsers (text -> value, or ValueError) =================

def _parse_text(text):
    return text.strip()


def _positive_number(name):
    def parse(text):
        try:
            value = float(text.replace(",", ""))
        except ValueError:
            raise ValueError(f"{name} must be a number.")
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be greater than zero.")
        return value

    return parse


def _parse_date(text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError("Invalid date. Use the format YYYY-MM-DD.")


def _parse_past_date(text):
    parsed = _parse_date(text)
    if parsed > date.today():
        raise ValueError("Date cannot be in the future.")
    return parsed


def _parse_month(text):
    try:
        return datetime.strptime(text, "%Y-%m").strftime("%Y-%m")
    except ValueError:
        raise ValueError("Invalid month. Use the format YYYY-MM.")


def _parse_id(text):
    if not text.isdigit() or int(text) <= 0:
        raise ValueError("Transaction ID must be a positive whole number.")
    return int(text)


def _current_month():
    return date.today().strftime("%Y-%m")


class ExpenseCLI:
    def __init__(self, tracker, input_fn=input, output_fn=print):
        self.tracker = tracker
        self._input = input_fn
        self._output = output_fn
        self._menu = [
            ("1", "Add transaction", self.add_transaction),
            ("2", "View all transactions", self.view_all),
            ("3", "Update transaction", self.update_transaction),
            ("4", "Delete transaction", self.delete_transaction),
            ("5", "Search / filter transactions", self.search),
            ("6", "Totals and balance", self.show_totals),
            ("7", "Monthly summary", self.monthly_summary),
            ("8", "Category-wise expense report", self.category_report),
            ("9", "Monthly trend", self.monthly_trend),
            ("10", "Set monthly budget", self.set_budget),
            ("11", "Budget status", self.budget_status),
            ("12", "Export to CSV", self.export_csv),
        ]

    # ================= main loop =================

    def run(self):
        self._out("\n=== Smart Expense & Budget Tracker ===")
        try:
            while True:
                self._print_menu()
                choice = self._read("Choose an option: ").strip()
                if choice == "0":
                    break
                action = next((fn for key, _, fn in self._menu if key == choice), None)
                if action is None:
                    self._out("  ! Invalid option. Please pick a number from the menu.")
                    continue
                self._run_action(action)
        except (EOFError, KeyboardInterrupt):
            self._out()
        self._out("Goodbye!")

    def _run_action(self, action):
        """Run one menu action. Known errors become friendly messages; the app never crashes."""
        try:
            action()
        except (ValueError, TransactionNotFoundError, StorageError, ReportError) as error:
            self._out(f"  ! {error}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception:
            logger.exception("Unexpected error in the CLI")
            self._out("  ! Something went wrong. Details were written to logs/app.log.")

    def _print_menu(self):
        self._out("\n--- Menu ---")
        for key, label, _ in self._menu:
            self._out(f"{key:>3}. {label}")
        self._out("  0. Exit")

    # ================= actions =================

    def add_transaction(self):
        kind = self._ask_choice("Type:", list(TransactionType), [k.value for k in TransactionType])
        amount = self._ask_valid("Amount: ", _positive_number("Amount"))
        category = self._ask_valid("Category (e.g. food, travel, salary): ", _parse_text)
        txn_date = self._ask_valid(
            "Date (YYYY-MM-DD, Enter = today): ", _parse_past_date, optional=True, default=date.today()
        )
        description = self._ask_valid("Description: ", _parse_text)
        mode = self._ask_choice("Payment mode:", list(ALLOWED_PAYMENT_MODES), list(ALLOWED_PAYMENT_MODES))

        transaction = self.tracker.add_transaction(kind, amount, category, txn_date, description, mode)
        self._out(f"  Saved: {transaction}")
        alert = self.tracker.check_budget_alert(transaction)
        if alert:
            self._out(f"  {alert}")

    def view_all(self):
        self._show_transactions(self.tracker.get_all())

    def update_transaction(self):
        transaction = self.tracker.get_transaction(self._ask_valid("Transaction ID to update: ", _parse_id))
        self._out(f"  Current: {transaction}")
        self._out("  Press Enter to keep the current value.")

        changes = {}
        kind = self._ask_choice(
            "New type:", list(TransactionType), [k.value for k in TransactionType],
            optional=True, prompt="Choice (Enter = keep): ",
        )
        if kind:
            changes["transaction_type"] = kind
        amount = self._ask_valid("New amount: ", _positive_number("Amount"), optional=True)
        if amount is not None:
            changes["amount"] = amount
        category = self._ask_valid("New category: ", _parse_text, optional=True)
        if category:
            changes["category"] = category
        txn_date = self._ask_valid("New date (YYYY-MM-DD): ", _parse_past_date, optional=True)
        if txn_date:
            changes["txn_date"] = txn_date
        description = self._ask_valid("New description: ", _parse_text, optional=True)
        if description:
            changes["description"] = description
        mode = self._ask_choice(
            "New payment mode:", list(ALLOWED_PAYMENT_MODES), list(ALLOWED_PAYMENT_MODES),
            optional=True, prompt="Choice (Enter = keep): ",
        )
        if mode:
            changes["payment_mode"] = mode

        if not changes:
            self._out("  Nothing changed.")
            return
        updated = self.tracker.update_transaction(transaction.transaction_id, **changes)
        self._out(f"  Updated: {updated}")

    def delete_transaction(self):
        transaction = self.tracker.get_transaction(self._ask_valid("Transaction ID to delete: ", _parse_id))
        self._out(f"  {transaction}")
        if not self._confirm("Delete this transaction permanently? (y/n): "):
            self._out("  Cancelled. Nothing was deleted.")
            return
        self.tracker.delete_transaction(transaction.transaction_id)
        self._out("  Deleted.")

    def search(self):
        self._out("Leave a filter empty to skip it.")
        start = self._ask_valid("From date (YYYY-MM-DD): ", _parse_date, optional=True)
        end = self._ask_valid("To date (YYYY-MM-DD): ", _parse_date, optional=True)
        category = self._ask_valid("Category: ", _parse_text, optional=True)
        kind = self._ask_choice(
            "Type:", list(TransactionType), [k.value for k in TransactionType],
            optional=True, prompt="Choice (Enter = any): ",
        )
        results = self.tracker.search(start, end, category, kind)
        self._show_transactions(results)
        if results:
            self._show_totals_for(results)

    def show_totals(self):
        self._show_totals_for(None)

    def monthly_summary(self):
        month = self._ask_month("Month (YYYY-MM, Enter = this month): ", default=_current_month())
        self._out(format_monthly_summary(monthly_summary(self.tracker.get_all(), month)))

    def category_report(self):
        month = self._ask_month("Month (YYYY-MM, Enter = all time): ", default=None)
        title = f"Expenses by category ({month or 'all time'})"
        self._out(format_category_report(category_report(self.tracker.get_all(), month), title))

    def monthly_trend(self):
        self._out(format_trend(monthly_trend(self.tracker.get_all())))

    def set_budget(self):
        month = self._ask_month("Month (YYYY-MM, Enter = this month): ", default=_current_month())
        category = self._ask_valid("Category: ", _parse_text)
        limit = self._ask_valid("Budget limit: ", _positive_number("Budget limit"))
        self.tracker.set_budget(month, category, limit)
        self._out(f"  Budget saved: {category.lower()} = {limit:.2f} for {month}.")

    def budget_status(self):
        month = self._ask_month("Month (YYYY-MM, Enter = this month): ", default=_current_month())
        rows = self.tracker.budget_status(month)
        if not rows:
            self._out(f"  No budgets set for {month}.")
            return
        self._out(f"Budget status: {month}")
        self._out(f"  {'Category':<15}{'Limit':>10}{'Spent':>10}{'Left':>10}{'Used':>8}  Status")
        for row in rows:
            self._out(
                f"  {row['category']:<15}{row['limit']:>10.2f}{row['spent']:>10.2f}"
                f"{row['remaining']:>10.2f}{row['percent']:>7.1f}%  {row['status']}"
            )

    def export_csv(self):
        what = self._ask_choice(
            "Export:", ["transactions", "category"], ["All transactions", "Category-wise expense report"]
        )
        path_text = self._ask_valid("File path (Enter = exports folder): ", _parse_text, optional=True)
        if what == "transactions":
            saved = export_transactions_csv(self.tracker.get_all(), path_text)
        else:
            month = self._ask_month("Month (YYYY-MM, Enter = all time): ", default=None)
            saved = export_category_report_csv(category_report(self.tracker.get_all(), month), path_text)
        self._out(f"  Exported to: {saved}")

    # ================= display helpers =================

    def _show_transactions(self, transactions):
        if not transactions:
            self._out("  No transactions found.")
            return
        for transaction in transactions:
            self._out(f"  {transaction}")
        self._out(f"  ({len(transactions)} transaction(s))")

    def _show_totals_for(self, transactions):
        label = "Totals" if transactions is None else "Totals for these results"
        self._out(label)
        self._out(f"  Income  : {self.tracker.total_income(transactions):.2f}")
        self._out(f"  Expenses: {self.tracker.total_expense(transactions):.2f}")
        self._out(f"  Balance : {self.tracker.balance(transactions):.2f}")

    # ================= input helpers =================

    def _out(self, text=""):
        self._output(text)

    def _read(self, prompt):
        return self._input(prompt)

    def _ask_valid(self, prompt, parse, optional=False, default=None):
        """Ask until parse(text) works. Enter on an optional question returns `default`."""
        while True:
            text = self._read(prompt).strip()
            if not text:
                if optional:
                    return default
                self._out("  ! This field is required.")
                continue
            try:
                return parse(text)
            except ValueError as error:
                self._out(f"  ! {error}")

    def _ask_choice(self, title, options, labels, optional=False, prompt="Choice: "):
        self._out(title)
        for number, label in enumerate(labels, start=1):
            self._out(f"  {number}. {label}")

        def parse(text):
            if text.isdigit() and 1 <= int(text) <= len(options):
                return options[int(text) - 1]
            raise ValueError(f"Enter a number from 1 to {len(options)}.")

        return self._ask_valid(prompt, parse, optional=optional)

    def _ask_month(self, prompt, default):
        return self._ask_valid(prompt, _parse_month, optional=True, default=default)

    def _confirm(self, prompt):
        return self._read(prompt).strip().lower() in ("y", "yes")