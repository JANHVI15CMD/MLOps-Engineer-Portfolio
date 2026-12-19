"""CLI tests: we feed a scripted list of answers instead of a real keyboard."""

import csv
from datetime import date

import pytest

from src.cli import ExpenseCLI
from src.models import TransactionType as T
from src.storage import JsonStorage
from src.tracker import ExpenseTracker

THIS_MONTH = date.today().strftime("%Y-%m")


@pytest.fixture
def tracker(tmp_path):
    return ExpenseTracker(JsonStorage(tmp_path))


def run_cli(tracker, inputs):
    """Run the CLI with scripted answers. Returns everything it printed."""
    answers = iter(inputs)
    printed = []

    def fake_input(prompt=""):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError  # ran out of answers -> CLI exits cleanly

    ExpenseCLI(
        tracker,
        input_fn=fake_input,
        output_fn=lambda text="": printed.append(str(text)),
    ).run()
    return "\n".join(printed)


def seed(tracker, amount=100, category="food"):
    return tracker.add_transaction(T.EXPENSE, amount, category, date.today(), "seed", "UPI")


# ---------- add ----------

def test_add_transaction_flow(tracker):
    # menu 1 | type 2=Expense | amount | category | date (Enter=today) | description | mode 2=UPI | exit
    output = run_cli(tracker, ["1", "2", "100", "Food", "", "Lunch", "2", "0"])
    assert "Saved" in output
    saved = tracker.get_all()
    assert len(saved) == 1
    assert saved[0].amount == 100 and saved[0].category == "food"


def test_invalid_inputs_are_asked_again(tracker):
    output = run_cli(
        tracker,
        ["1", "2", "abc", "-5", "100", "Food", "2099-01-01", "", "Lunch", "2", "0"],
    )
    assert "Amount must be a number" in output
    assert "greater than zero" in output
    assert "cannot be in the future" in output
    assert len(tracker.get_all()) == 1
    assert tracker.get_all()[0].amount == 100


def test_future_date_is_rejected_then_accepted(tracker):
    output = run_cli(tracker, ["1", "1", "500", "salary", "2099-01-01", "", "Stipend", "4", "0"])
    assert "cannot be in the future" in output
    assert len(tracker.get_all()) == 1


def test_required_field_cannot_be_empty(tracker):
    output = run_cli(tracker, ["1", "2", "", "100", "Food", "", "Lunch", "2", "0"])
    assert "required" in output
    assert len(tracker.get_all()) == 1


# ---------- delete ----------

def test_delete_needs_confirmation(tracker):
    t = seed(tracker)
    run_cli(tracker, ["4", str(t.transaction_id), "n", "0"])
    assert len(tracker.get_all()) == 1
    run_cli(tracker, ["4", str(t.transaction_id), "y", "0"])
    assert tracker.get_all() == []


def test_delete_unknown_id_shows_message_and_survives(tracker):
    output = run_cli(tracker, ["4", "99", "0"])
    assert "No transaction found with ID 99" in output
    assert "Goodbye" in output


# ---------- update ----------

def test_update_changes_only_filled_fields(tracker):
    t = seed(tracker, amount=100, category="food")
    # id | type, amount, category, date, description, mode  (Enter = keep)
    run_cli(tracker, ["3", str(t.transaction_id), "", "450", "", "", "", "", "0"])
    updated = tracker.get_transaction(t.transaction_id)
    assert updated.amount == 450
    assert updated.category == "food"


def test_update_with_no_changes(tracker):
    t = seed(tracker)
    output = run_cli(tracker, ["3", str(t.transaction_id), "", "", "", "", "", "", "0"])
    assert "Nothing changed" in output


# ---------- menu behaviour ----------

def test_invalid_menu_option(tracker):
    output = run_cli(tracker, ["abc", "99", "0"])
    assert output.count("Invalid option") == 2


def test_ctrl_d_exits_cleanly(tracker):
    assert "Goodbye" in run_cli(tracker, [])


def test_view_all_empty_and_filled(tracker):
    assert "No transactions found" in run_cli(tracker, ["2", "0"])
    seed(tracker)
    assert "seed" in run_cli(tracker, ["2", "0"])


# ---------- search, totals, reports ----------

def test_search_by_category_shows_totals(tracker):
    seed(tracker, amount=100, category="food")
    seed(tracker, amount=900, category="travel")
    # from, to, category, type(Enter=any)
    output = run_cli(tracker, ["5", "", "", "food", "", "0"])
    assert "food" in output and "travel" not in output
    assert "Expenses: 100.00" in output


def test_totals_screen(tracker):
    tracker.add_transaction(T.INCOME, 5000, "salary", date.today(), "pay", "Cash")
    seed(tracker, amount=1000)
    output = run_cli(tracker, ["6", "0"])
    assert "Balance : 4000.00" in output


def test_monthly_summary_and_category_report(tracker):
    seed(tracker, amount=250, category="food")
    assert "250.00" in run_cli(tracker, ["7", "", "0"])
    assert "food" in run_cli(tracker, ["8", "", "0"])


def test_bad_month_is_asked_again(tracker):
    output = run_cli(tracker, ["7", "December", THIS_MONTH, "0"])
    assert "Invalid month" in output
    assert f"Monthly summary: {THIS_MONTH}" in output


# ---------- budgets ----------

def test_set_budget_then_alert_on_overspend(tracker):
    run_cli(tracker, ["10", "", "food", "100", "0"])
    assert tracker.get_budgets(THIS_MONTH) == {"food": 100.0}
    output = run_cli(tracker, ["1", "2", "150", "food", "", "Dinner", "2", "0"])
    assert "exceeded" in output


def test_budget_status_screen(tracker):
    tracker.set_budget(THIS_MONTH, "food", 1000)
    seed(tracker, amount=850)
    output = run_cli(tracker, ["11", "", "0"])
    assert "Warning" in output
    assert "No budgets set" in run_cli(tracker, ["11", "2020-01", "0"])


# ---------- export ----------

def test_export_transactions_to_given_path(tracker, tmp_path):
    seed(tracker, amount=123)
    target = tmp_path / "exports" / "my.csv"
    output = run_cli(tracker, ["12", "1", str(target), "0"])
    assert "Exported to" in output
    with open(target, newline="", encoding="utf-8-sig") as file:
        rows = list(csv.reader(file))
    assert rows[1][2] == "123.00"