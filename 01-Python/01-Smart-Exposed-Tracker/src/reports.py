"""Reports and CSV export.

Everything here is a plain function: transactions go in, results come out.
Nothing is saved to the data files and the tracker is not needed, so you can
pass tracker.get_all() or a filtered list from tracker.search(...).
"""

import csv
import logging
from datetime import datetime
from pathlib import Path

from .models import TransactionType

logger = logging.getLogger(__name__)

# <project root>/exports
DEFAULT_EXPORT_DIR = Path(__file__).resolve().parent.parent / "exports"


class ReportError(Exception):
    """Raised when a report file cannot be written."""


# ================= calculations =================

def monthly_summary(transactions, month):
    """Income, expense, balance and savings rate for one month ('YYYY-MM')."""
    month = _check_month(month)
    in_month = [t for t in transactions if _month_key(t) == month]
    income = _sum(in_month, TransactionType.INCOME)
    expense = _sum(in_month, TransactionType.EXPENSE)
    balance = round(income - expense, 2)
    return {
        "month": month,
        "income": income,
        "expense": expense,
        "balance": balance,
        "savings_rate": round(balance / income * 100, 1) if income > 0 else None,
        "transaction_count": len(in_month),
    }


def category_report(transactions, month=None):
    """Expense per category, biggest first. month=None means all time."""
    if month is not None:
        month = _check_month(month)

    totals, counts = {}, {}
    for t in transactions:
        if t.transaction_type is not TransactionType.EXPENSE:
            continue
        if month is not None and _month_key(t) != month:
            continue
        totals[t.category] = totals.get(t.category, 0.0) + t.amount
        counts[t.category] = counts.get(t.category, 0) + 1

    grand_total = sum(totals.values())
    rows = [
        {
            "category": category,
            "total": round(total, 2),
            "percent": round(total / grand_total * 100, 1) if grand_total else 0.0,
            "count": counts[category],
        }
        for category, total in totals.items()
    ]
    rows.sort(key=lambda row: (-row["total"], row["category"]))
    return rows


def monthly_trend(transactions):
    """One row per month (oldest first): income, expense, balance."""
    months = sorted({_month_key(t) for t in transactions})
    trend = []
    for month in months:
        summary = monthly_summary(transactions, month)
        trend.append({key: summary[key] for key in ("month", "income", "expense", "balance")})
    return trend


# ================= text for the CLI =================

def format_monthly_summary(summary):
    rate = "N/A" if summary["savings_rate"] is None else f"{summary['savings_rate']}%"
    return "\n".join(
        [
            f"Monthly summary: {summary['month']}",
            f"  Transactions : {summary['transaction_count']}",
            f"  Income       : {summary['income']:.2f}",
            f"  Expenses     : {summary['expense']:.2f}",
            f"  Balance      : {summary['balance']:.2f}",
            f"  Savings rate : {rate}",
        ]
    )


def format_category_report(rows, title="Expenses by category"):
    if not rows:
        return f"{title}\n  No expenses found."
    lines = [title, f"  {'Category':<15}{'Total':>12}{'Share':>9}{'Count':>7}"]
    for row in rows:
        lines.append(
            f"  {row['category']:<15}{row['total']:>12.2f}{row['percent']:>8.1f}%{row['count']:>7}"
        )
    return "\n".join(lines)


def format_trend(rows):
    if not rows:
        return "Monthly trend\n  No transactions found."
    lines = ["Monthly trend", f"  {'Month':<9}{'Income':>12}{'Expenses':>12}{'Balance':>12}"]
    for row in rows:
        lines.append(
            f"  {row['month']:<9}{row['income']:>12.2f}{row['expense']:>12.2f}{row['balance']:>12.2f}"
        )
    return "\n".join(lines)


# ================= CSV export =================

def export_transactions_csv(transactions, filepath=None):
    """Write transactions to a CSV file and return its Path."""
    path = _resolve_path(filepath, "transactions")
    header = ["Transaction ID", "Type", "Amount", "Category", "Date", "Description", "Payment Mode"]
    rows = [
        [
            t.transaction_id,
            t.transaction_type.value,
            f"{t.amount:.2f}",
            _safe_cell(t.category),
            t.txn_date.isoformat(),
            _safe_cell(t.description),
            t.payment_mode,
        ]
        for t in transactions
    ]
    _write_csv(path, header, rows)
    logger.info("Exported %d transactions to %s", len(rows), path)
    return path


def export_category_report_csv(rows, filepath=None):
    """Write a category_report(...) result to a CSV file and return its Path."""
    path = _resolve_path(filepath, "category_report")
    header = ["Category", "Total Spent", "Percent", "Transactions"]
    data = [[_safe_cell(r["category"]), f"{r['total']:.2f}", r["percent"], r["count"]] for r in rows]
    _write_csv(path, header, data)
    logger.info("Exported category report to %s", path)
    return path


# ================= internal helpers =================

def _month_key(transaction):
    return transaction.txn_date.strftime("%Y-%m")


def _check_month(month):
    try:
        return datetime.strptime(str(month).strip(), "%Y-%m").strftime("%Y-%m")
    except ValueError:
        raise ValueError("Invalid month. Use the format YYYY-MM.")


def _sum(transactions, transaction_type):
    return round(sum(t.amount for t in transactions if t.transaction_type is transaction_type), 2)


def _resolve_path(filepath, prefix):
    if filepath:
        return Path(filepath)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return DEFAULT_EXPORT_DIR / f"{prefix}_{stamp}.csv"


def _safe_cell(value):
    """Stop spreadsheet formula injection.

    Excel treats a cell starting with = + - @ as a formula. A description like
    '=HYPERLINK(...)' would then run when the CSV is opened, so we prefix a quote.
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _write_csv(path, header, rows):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # utf-8-sig so Excel opens non-English text correctly
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(header)
            writer.writerows(rows)
    except OSError as error:
        logger.error("Could not write %s: %s", path, error)
        raise ReportError(f"Could not write {path.name}. Is it open in another program? ({error})")