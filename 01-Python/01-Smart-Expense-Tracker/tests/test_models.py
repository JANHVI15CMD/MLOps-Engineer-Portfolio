from datetime import date, timedelta

import pytest

from src.models import Transaction, TransactionType as T


def make(**overrides):
    values = dict(
        transaction_id=1,
        transaction_type=T.EXPENSE,
        amount=100,
        category="Food",
        txn_date="2026-12-01",
        description="Lunch",
        payment_mode="upi",
    )
    values.update(overrides)
    return Transaction(**values)


# ---------- valid input and normalisation ----------

def test_valid_transaction_is_normalised():
    t = make(amount="250.456", category="  Food ", payment_mode="upi")
    assert t.amount == 250.46
    assert t.category == "food"
    assert t.payment_mode == "UPI"
    assert t.txn_date == date(2026, 12, 1)


def test_today_is_allowed():
    assert make(txn_date=date.today()).txn_date == date.today()


# ---------- validation rules ----------

@pytest.mark.parametrize("bad_amount", [0, -1, "abc", None, float("nan"), float("inf")])
def test_invalid_amount_rejected(bad_amount):
    with pytest.raises(ValueError):
        make(amount=bad_amount)


@pytest.mark.parametrize("field", ["category", "description", "payment_mode"])
@pytest.mark.parametrize("empty", ["", "   ", None])
def test_required_text_fields_cannot_be_empty(field, empty):
    with pytest.raises(ValueError):
        make(**{field: empty})


def test_future_date_rejected():
    with pytest.raises(ValueError):
        make(txn_date=date.today() + timedelta(days=1))


@pytest.mark.parametrize("bad_date", ["01-12-2026", "2026-13-45", "yesterday", 20261201, None])
def test_invalid_date_rejected(bad_date):
    with pytest.raises(ValueError):
        make(txn_date=bad_date)


@pytest.mark.parametrize("bad_type", ["Expense", "income", None, 1])
def test_type_must_be_enum(bad_type):
    with pytest.raises(ValueError):
        make(transaction_type=bad_type)


def test_unknown_payment_mode_rejected():
    with pytest.raises(ValueError):
        make(payment_mode="Bitcoin")


@pytest.mark.parametrize("bad_id", [0, -3, "1", 1.5, True, None])
def test_invalid_id_rejected(bad_id):
    with pytest.raises(ValueError):
        make(transaction_id=bad_id)


# ---------- dict conversion ----------

def test_to_dict_is_json_friendly():
    data = make().to_dict()
    assert data == {
        "transaction_id": 1,
        "transaction_type": "Expense",
        "amount": 100.0,
        "category": "food",
        "date": "2026-12-01",
        "description": "Lunch",
        "payment_mode": "UPI",
    }


def test_round_trip_through_dict():
    original = make(transaction_type=T.INCOME, amount=5000, category="salary")
    assert Transaction.from_dict(original.to_dict()).to_dict() == original.to_dict()


def test_from_dict_missing_field_raises_value_error():
    data = make().to_dict()
    del data["amount"]
    with pytest.raises(ValueError):
        Transaction.from_dict(data)


def test_from_dict_rejects_tampered_data():
    data = make().to_dict()
    data["amount"] = -50
    with pytest.raises(ValueError):
        Transaction.from_dict(data)


def test_str_shows_sign_and_details():
    assert "-100.00" in str(make())
    assert "+100.00" in str(make(transaction_type=T.INCOME))