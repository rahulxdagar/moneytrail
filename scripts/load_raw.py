"""Copy the downloaded files into the `raw` schema of a DuckDB database, unchanged.

Usage: uv run python scripts/load_raw.py

Every column is loaded as text. All cleaning happens later in dbt, where it can be read and tested.
"""

from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DATABASE = ROOT / "data" / "moneytrail.duckdb"

# The transactions file has two columns called "Account", so we name the columns ourselves.
TRANSACTION_COLUMNS = [
    "transacted_at",
    "from_bank",
    "from_account",
    "to_bank",
    "to_account",
    "amount_received",
    "received_currency",
    "amount_paid",
    "paid_currency",
    "payment_format",
    "is_laundering",
]
ACCOUNT_COLUMNS = ["bank_name", "bank_id", "account_number", "entity_id", "entity_name"]


def parse_patterns(text: str) -> pd.DataFrame:
    """Turn the patterns file into one row per transaction, with the scheme it belongs to.

    The file is a list of blocks:
        BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 16-degree Fan-Out
        2022/09/01 00:06,021174,800737690,...
        END LAUNDERING ATTEMPT - FAN-OUT
    """
    rows = []
    scheme_number = 0
    scheme_type = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("BEGIN LAUNDERING ATTEMPT"):
            scheme_number += 1
            scheme_type = line.split(" - ", 1)[1].split(":")[0].strip()
        elif line.startswith("END LAUNDERING ATTEMPT"):
            scheme_type = None
        elif line:
            values = line.split(",")
            if scheme_type is None or len(values) != len(TRANSACTION_COLUMNS):
                raise ValueError(f"Unexpected line in the patterns file: {line}")
            rows.append([str(scheme_number), scheme_type, *values])
    return pd.DataFrame(rows, columns=["scheme_number", "scheme_type", *TRANSACTION_COLUMNS])


def main() -> None:
    patterns = parse_patterns((RAW_DIR / "HI-Small_Patterns.txt").read_text())

    with duckdb.connect(str(DATABASE)) as db:
        db.execute("create schema if not exists raw")
        db.execute(
            f"""
            create or replace table raw.transactions as
            select row_number() over () as source_row, *
            from read_csv(?, header = false, skip = 1, all_varchar = true,
                          names = {TRANSACTION_COLUMNS})
            """,
            [str(RAW_DIR / "HI-Small_Trans.csv")],
        )
        db.execute(
            f"""
            create or replace table raw.accounts as
            select *
            from read_csv(?, header = false, skip = 1, all_varchar = true,
                          names = {ACCOUNT_COLUMNS})
            """,
            [str(RAW_DIR / "HI-Small_accounts.csv")],
        )
        db.register("patterns", patterns)
        db.execute("create or replace table raw.pattern_transactions as select * from patterns")

        for table in ["transactions", "accounts", "pattern_transactions"]:
            count = db.execute(f"select count(*) from raw.{table}").fetchone()[0]
            print(f"raw.{table}: {count:,} rows")


if __name__ == "__main__":
    main()
