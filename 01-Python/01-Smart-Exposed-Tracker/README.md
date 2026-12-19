# Smart Expense & Budget Tracker

A command-line personal finance manager written in Python. Record income and expenses, search and filter them, set monthly category budgets with spending alerts, view reports, and export everything to CSV.

Built as part of my [MLOps Engineer Portfolio](../README.md), as a hands-on project for core Python: OOP, modular design, file handling, validation, logging and automated testing.

## Features

- **Transactions:** add, view, update and delete (with confirmation) income and expense records
- **Search and filter:** by date range, category and type, with totals for the results
- **Totals:** total income, total expenses and available balance
- **Reports:** monthly summary (with savings rate), category-wise expense report, month-by-month trend
- **Budgets:** set a monthly limit per category; get a warning at 80% and an alert when exceeded
- **CSV export:** export all transactions or the category report
- **Validation:** positive amounts, real and non-future dates, required fields, fixed transaction types and payment modes
- **Persistence:** data is saved in JSON and survives restarts
- **Logging:** important events and errors are written to `logs/app.log`

## Tech stack

Python (standard library only) · JSON · CSV · `logging` · `pathlib` · `pytest`

## Project structure

```
01-Smart-Expense-Tracker/
├── main.py                 # entry point
├── src/
│   ├── models.py           # Transaction class + validation
│   ├── storage.py          # JSON load/save (transactions, budgets)
│   ├── tracker.py          # business logic: CRUD, search, totals, budgets
│   ├── reports.py          # summaries, category report, CSV export
│   ├── cli.py              # menu and user input
│   └── logger.py           # logging setup
├── tests/                  # pytest suite
├── data/                   # transactions.json, budgets.json (git-ignored)
├── logs/                   # app.log (git-ignored)
├── requirements.txt
└── README.md
```

## Getting started

Requires Python 3.10 or newer (developed and tested on 3.12).

```bash
git clone https://github.com/JANHVI15CMD/MLOps-Engineer-Portfolio.git
cd MLOps-Engineer-Portfolio/01-Python/01-Smart-Expense-Tracker

python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

pip install -r requirements.txt
python main.py
```

## Example session

```
  Saved: [1] 2026-12-19 | Income  | +25000.00 | salary | Net Banking | Monthly stipend
  Budget saved: food = 3000.00 for 2026-12.
  Saved: [2] 2026-12-19 | Expense | -2400.00 | food | UPI | Groceries
  Warning: 'food' has used 80% of its 2026-12 budget (2400.00 of 3000.00).
  Saved: [3] 2026-12-19 | Expense | -800.00 | food | UPI | Dinner with friends
  ALERT: 'food' budget exceeded for 2026-12: spent 3200.00 of 3000.00.

Expenses by category (all time)
  Category              Total    Share  Count
  food                3200.00    72.7%      2
  travel              1200.00    27.3%      1

Monthly summary: 2026-12
  Transactions : 4
  Income       : 25000.00
  Expenses     : 4400.00
  Balance      : 20600.00
  Savings rate : 82.4%
```

<!-- Add 2-3 terminal screenshots here:
![Main menu](docs/menu.png)
![Budget alert](docs/budget-alert.png)
-->

## Running the tests

```bash
pytest -v
```

The suite has 93 tests covering model validation, storage (missing and corrupt files), the tracker's business logic, reports and CSV export, and the CLI itself, which is tested with scripted input instead of a real keyboard. Tests use temporary folders, so they never touch real data.

## Design decisions

- **Layered design.** `models` (what a transaction is) → `storage` (how it is saved) → `tracker` (what the app does) → `reports` and `cli` (what the user sees). Each layer can be tested and changed without touching the others. For example, JSON storage could be swapped for SQLite by replacing one class.
- **Validation lives in the model.** A `Transaction` with invalid data cannot be created anywhere in the app. The CLI also checks input to give friendly re-prompts, but the model is the final authority.
- **Safe saving.** Data is written to a temporary file first and then swapped in, so a crash cannot leave a half-written file. The tracker saves first and updates memory after, so a failed save never leaves the app out of sync with the disk.
- **Corrupt data is never deleted.** If `transactions.json` is unreadable, it is renamed to `transactions.json.corrupt` and the app starts fresh. One invalid record is skipped and logged without losing the rest.
- **CSV injection protection.** Text cells starting with `=`, `+`, `-` or `@` are prefixed with a quote so spreadsheet software does not run them as formulas.
- **Reports are pure functions.** They take a list of transactions and return results, so they work on all data or on any filtered subset.

## Privacy

`data/`, `logs/` and `exports/` contain personal financial information and are excluded from Git through `.gitignore`.

## Possible improvements

- Store money as `Decimal` instead of `float`
- SQLite backend instead of JSON
- Recurring transactions
- Charts for spending trends
- A Streamlit web interface on top of the same `tracker.py`