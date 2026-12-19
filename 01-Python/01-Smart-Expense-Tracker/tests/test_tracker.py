import pytest

from src.models import TransactionType as T
from src.storage import JsonStorage
from src.tracker import ExpenseTracker, TransactionNotFoundError


@pytest.fixture
def tracker(tmp_path):
    """A fresh tracker that saves into a temporary folder (never touches real data)."""
    return ExpenseTracker(JsonStorage(tmp_path))


def add_expense(tracker, amount=100, category="food", day="2026-12-01", mode="UPI"):
    return tracker.add_transaction(T.EXPENSE, amount, category, day, "test", mode)


def add_income(tracker, amount=5000, category="salary", day="2026-12-02"):
    return tracker.add_transaction(T.INCOME, amount, category, day, "test", "Net Banking")


# ---------- add / get ----------

def test_add_assigns_incrementing_ids(tracker):
    assert add_expense(tracker).transaction_id == 1
    assert add_expense(tracker).transaction_id == 2


def test_add_persists_to_disk(tracker, tmp_path):
    add_expense(tracker, amount=250)
    reloaded = ExpenseTracker(JsonStorage(tmp_path))
    assert len(reloaded.get_all()) == 1
    assert reloaded.get_all()[0].amount == 250


def test_invalid_add_changes_nothing(tracker):
    with pytest.raises(ValueError):
        add_expense(tracker, amount=-5)
    assert tracker.get_all() == []


def test_get_missing_transaction_raises(tracker):
    with pytest.raises(TransactionNotFoundError):
        tracker.get_transaction(99)


def test_get_all_is_sorted_by_date(tracker):
    add_expense(tracker, day="2026-12-05")
    add_expense(tracker, day="2026-12-01")
    dates = [t.txn_date.isoformat() for t in tracker.get_all()]
    assert dates == ["2026-12-01", "2026-12-05"]


# ---------- update / delete ----------

def test_update_changes_only_given_fields(tracker):
    t = add_expense(tracker, amount=100, category="food")
    updated = tracker.update_transaction(t.transaction_id, amount=450)
    assert updated.amount == 450
    assert updated.category == "food"


def test_invalid_update_keeps_original(tracker):
    t = add_expense(tracker, amount=100)
    with pytest.raises(ValueError):
        tracker.update_transaction(t.transaction_id, amount=0)
    assert tracker.get_transaction(t.transaction_id).amount == 100


def test_update_unknown_field_rejected(tracker):
    t = add_expense(tracker)
    with pytest.raises(ValueError):
        tracker.update_transaction(t.transaction_id, colour="red")


def test_update_missing_id_raises(tracker):
    with pytest.raises(TransactionNotFoundError):
        tracker.update_transaction(42, amount=10)


def test_delete_removes_transaction(tracker):
    t = add_expense(tracker)
    tracker.delete_transaction(t.transaction_id)
    assert tracker.get_all() == []


def test_delete_missing_id_raises(tracker):
    with pytest.raises(TransactionNotFoundError):
        tracker.delete_transaction(7)


# ---------- search ----------

def test_search_by_category_is_case_insensitive(tracker):
    add_expense(tracker, category="Food")
    add_expense(tracker, category="travel")
    assert len(tracker.search(category="FOOD")) == 1


def test_search_by_type(tracker):
    add_expense(tracker)
    add_income(tracker)
    assert len(tracker.search(transaction_type="income")) == 1
    assert len(tracker.search(transaction_type=T.EXPENSE)) == 1


def test_search_by_date_range(tracker):
    add_expense(tracker, day="2026-11-10")
    add_expense(tracker, day="2026-12-01")
    add_expense(tracker, day="2026-12-10")
    found = tracker.search(start_date="2026-12-01", end_date="2026-12-31")
    assert len(found) == 2


def test_search_rejects_reversed_dates(tracker):
    with pytest.raises(ValueError):
        tracker.search(start_date="2026-12-10", end_date="2026-12-01")


# ---------- totals ----------

def test_totals_and_balance(tracker):
    add_income(tracker, amount=5000)
    add_expense(tracker, amount=1200.50)
    add_expense(tracker, amount=300)
    assert tracker.total_income() == 5000
    assert tracker.total_expense() == 1500.50
    assert tracker.balance() == 3499.50


def test_totals_on_filtered_list(tracker):
    add_expense(tracker, amount=100, category="food")
    add_expense(tracker, amount=900, category="travel")
    food = tracker.search(category="food")
    assert tracker.total_expense(food) == 100


# ---------- budgets ----------

def test_set_budget_validation(tracker):
    with pytest.raises(ValueError):
        tracker.set_budget("December", "food", 1000)
    with pytest.raises(ValueError):
        tracker.set_budget("2026-12", "food", 0)
    with pytest.raises(ValueError):
        tracker.set_budget("2026-12", "", 1000)


def test_budget_persists(tracker, tmp_path):
    tracker.set_budget("2026-12", "Food", 3000)
    reloaded = ExpenseTracker(JsonStorage(tmp_path))
    assert reloaded.get_budgets("2026-12") == {"food": 3000.0}


def test_budget_status_levels(tracker):
    tracker.set_budget("2026-12", "food", 1000)
    assert tracker.budget_status("2026-12")[0]["status"] == "OK"

    add_expense(tracker, amount=850, category="food")
    assert tracker.budget_status("2026-12")[0]["status"] == "Warning"

    add_expense(tracker, amount=200, category="food")
    row = tracker.budget_status("2026-12")[0]
    assert row["status"] == "Exceeded"
    assert row["remaining"] == -50


def test_budget_ignores_other_months_and_income(tracker):
    tracker.set_budget("2026-12", "food", 1000)
    add_expense(tracker, amount=900, category="food", day="2026-11-20")
    add_income(tracker, amount=900, category="food")
    assert tracker.budget_status("2026-12")[0]["spent"] == 0


def test_alert_after_overspending(tracker):
    tracker.set_budget("2026-12", "food", 1000)
    ok = add_expense(tracker, amount=100, category="food")
    assert tracker.check_budget_alert(ok) is None

    big = add_expense(tracker, amount=950, category="food")
    assert "exceeded" in tracker.check_budget_alert(big)


def test_no_alert_without_budget(tracker):
    t = add_expense(tracker, amount=99999, category="misc")
    assert tracker.check_budget_alert(t) is None