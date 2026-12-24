"""Create the database that the agent works with. It contains no labels.

Usage: uv run python scripts/export_agent_data.py

The agent never opens the main database. It gets its own file with only the transactions, the
accounts and the case files, so it can't see the answers, not even by accident. The case files say
how often similar closed cases of earlier days were laundering, but not which ones.
"""

import duckdb
import pandas as pd
import xgboost as xgb

from moneytrail import risk_model
from moneytrail.agent.tools import AGENT_DATABASE

MODEL_FILE = risk_model.ROOT / "data" / "risk_model.ubj"
REASONS_PER_ALERT = 6


def reasons_for_alerts(alerts: pd.DataFrame) -> pd.DataFrame:
    """The features that raised the score of each alert the most (SHAP values)."""
    model = xgb.Booster(model_file=MODEL_FILE)
    data = pd.concat([risk_model.load("validation"), risk_model.load("test")])
    data = alerts.merge(data, on="transaction_id", validate="one_to_one")
    features = model.feature_names
    matrix = xgb.DMatrix(data[features], enable_categorical=True)
    contributions = pd.DataFrame(
        model.predict(matrix, pred_contribs=True)[:, :-1], columns=features
    )

    rows = []
    for i, alert_id in enumerate(data["alert_id"]):
        for feature, effect in contributions.iloc[i].nlargest(REASONS_PER_ALERT).items():
            if effect > 0:
                rows.append((alert_id, feature, str(data[feature].iloc[i]), float(effect)))
    return pd.DataFrame(rows, columns=["alert_id", "feature", "value", "effect"])


def main() -> None:
    with duckdb.connect(str(risk_model.DATABASE), read_only=True) as db:
        prepared = db.execute(
            "select table_name from information_schema.tables where table_name like 'case_files_%'"
        ).fetchall()
    if not prepared:
        raise SystemExit("Run scripts/learn_from_closed_cases.py first.")
    case_files = " union all ".join(f"select * from main_db.risk.{name}" for (name,) in prepared)

    AGENT_DATABASE.unlink(missing_ok=True)
    with duckdb.connect(str(AGENT_DATABASE)) as db:
        db.execute(f"attach '{risk_model.DATABASE}' as main_db (read_only)")
        db.execute(
            """
            create table transactions as
            select * from main_db.marts.fct_transactions order by transaction_id
            """
        )
        db.execute("create table accounts as select * from main_db.marts.dim_accounts")
        db.execute(
            f"""
            create table alerts as
            with numbered as (
                select
                    'A' || lpad(
                        cast(row_number() over (order by transaction_id) as varchar), 5, '0'
                    ) as alert_id,
                    transaction_id,
                    score
                from main_db.risk.transaction_scores
                where is_alert
            )

            select numbered.*, case_files.* exclude (transaction_id)
            from numbered
            inner join ({case_files}) as case_files using (transaction_id)
            """
        )
        db.execute("detach main_db")
        alerts = db.execute("select alert_id, transaction_id from alerts").df()

    reasons = reasons_for_alerts(alerts)
    with duckdb.connect(str(AGENT_DATABASE)) as db:
        db.register("reasons", reasons)
        db.execute("create table alert_reasons as select * from reasons")
        columns = db.execute("select column_name from information_schema.columns").fetchall()
    leaks = [name for (name,) in columns if "launder" in name or "scheme" in name]
    if leaks:
        AGENT_DATABASE.unlink()
        raise SystemExit(f"Labels must not reach the agent: {leaks}")
    print(f"{AGENT_DATABASE.name}: {len(alerts):,} alerts")


if __name__ == "__main__":
    main()
