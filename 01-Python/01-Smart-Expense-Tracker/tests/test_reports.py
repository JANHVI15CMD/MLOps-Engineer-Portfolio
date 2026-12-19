import csv

import pytest

from src.models import Transaction, TransactionType as T
from src.reports import (
    ReportError,
    category_report,
    export_category_report_csv,
    export_transactions_csv,
    format_category_report,
    format_monthly_summary,
    monthly_summary,
    monthly_trend,
)


def make(txn_id, kind, amount, category, day, description="test", mode="UPI"):
    return Transaction(txn_id, kind, amount, category, day, description, mode)


@pytest.fixture
def sample():
    return [
        make(1, T.INCOME, 5000, "salary", "2026-12-01", mode="Net Banking"),
        make(2, T.EXPENSE, 1000, "food", "2026-12-03"),
        make(3, T.EXPENSE, 500, "food", "2026-12-10"),
        make(4, T.EXPENSE, 500, "travel", "2026-12-12"),
        make(5, T.INCOME, 3000, "salary", "2026-11-01", mode="Net Banking"),
        make(6, T.EXPENSE, 200, "food", "2026-11-05"),
    ]


# ---------- monthly summary ----------

def test_monthly_summary_numbers(sample):
    s = monthly_summary(sample, "2026-12")
    assert s["income"] == 5000
    assert s["expense"] == 2000
    assert s["balance"] == 3000
    assert s["savings_rate"] == 60.0
    assert s["transaction_count"] == 4


def test_summary_without_income_has_no_savings_rate(sample):
    s = monthly_summary([make(1, T.EXPENSE, 100, "food", "2026-12-01")], "2026-12")
    assert s["savings_rate"] is None
    assert s["balance"] == -100


def test_summary_of_empty_month(sample):
    s = monthly_summary(sample, "2025-01")
    assert s["transaction_count"] == 0
    assert s["balance"] == 0


def test_summary_rejects_bad_month(sample):
    with pytest.raises(ValueError):
        monthly_summary(sample, "Dec 2026")


# ---------- category report ----------

def test_category_report_sorted_biggest_first(sample):
    rows = category_report(sample, "2026-12")
    assert [r["category"] for r in rows] == ["food", "travel"]
    assert rows[0]["total"] == 1500
    assert rows[0]["count"] == 2
    assert rows[0]["percent"] == 75.0


def test_category_report_all_time_ignores_income(sample):
    rows = category_report(sample)
    assert {r["category"] for r in rows} == {"food", "travel"}
    assert rows[0]["total"] == 1700
    assert sum(r["percent"] for r in rows) == pytest.approx(100, abs=0.2)


def test_category_report_empty():
    assert category_report([]) == []


# ---------- trend ----------

def test_monthly_trend_is_oldest_first(sample):
    trend = monthly_trend(sample)
    assert [r["month"] for r in trend] == ["2026-11", "2026-12"]
    assert trend[0]["balance"] == 2800


# ---------- text output ----------

def test_formatting_contains_key_numbers(sample):
    text = format_monthly_summary(monthly_summary(sample, "2026-12"))
    assert "5000.00" in text and "60.0%" in text
    assert "food" in format_category_report(category_report(sample, "2026-12"))
    assert "No expenses" in format_category_report([])


# ---------- CSV export ----------

def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as file:
        return list(csv.reader(file))


def test_export_transactions_csv(sample, tmp_path):
    path = export_transactions_csv(sample, tmp_path / "out" / "tx.csv")
    rows = read_csv(path)
    assert rows[0] == ["Transaction ID", "Type", "Amount", "Category", "Date", "Description", "Payment Mode"]
    assert len(rows) == 1 + len(sample)
    assert rows[1][:5] == ["1", "Income", "5000.00", "salary", "2026-12-01"]


def test_export_neutralises_formula_injection(tmp_path):
    evil = [make(1, T.EXPENSE, 10, "food", "2026-12-01", description="=HYPERLINK(\"http://x\")")]
    rows = read_csv(export_transactions_csv(evil, tmp_path / "evil.csv"))
    assert rows[1][5].startswith("'=")


def test_export_category_report_csv(sample, tmp_path):
    rows = read_csv(export_category_report_csv(category_report(sample, "2026-12"), tmp_path / "cat.csv"))
    assert rows[0] == ["Category", "Total Spent", "Percent", "Transactions"]
    assert rows[1][:2] == ["food", "1500.00"]


def test_export_to_unwritable_path_raises_report_error(sample, tmp_path):
    blocker = tmp_path / "file.txt"
    blocker.write_text("x")
    with pytest.raises(ReportError):
        export_transactions_csv(sample, blocker / "tx.csv")  # a file used as a folder