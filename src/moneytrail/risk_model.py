"""The risk model: scores every transaction, and the highest scores become alerts."""

from pathlib import Path

import duckdb
import pandas as pd
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / "data" / "moneytrail.duckdb"
PARAMETERS_FILE = ROOT / "results" / "risk_model_parameters.json"
RESULTS_FILE = ROOT / "results" / "risk_model.json"

BASIC_FEATURES = [
    "amount_usd",
    "amount_paid",
    "payment_format",
    "paid_currency",
    "received_currency",
    "hour_of_day",
    "is_self_transfer",
    "is_same_bank",
]
CATEGORIES = ["payment_format", "paid_currency", "received_currency"]


def load(split: str) -> pd.DataFrame:
    """Features and labels of one split: train, validation or test."""
    with duckdb.connect(str(DATABASE), read_only=True) as db:
        db.execute("set enable_progress_bar = false")
        data = db.execute(
            """
            select
                features.*,
                labels.is_laundering,
                labels.scheme_id,
                labels.scheme_type,
                labels.is_after_main_period,
                -- For the bootstrap: a scheme is one group, everything else is grouped by sender.
                coalesce('scheme ' || labels.scheme_id, transactions.from_account_id) as bootstrap_group
            from features.transaction_features as features
            inner join evaluation.transaction_labels as labels using (transaction_id)
            inner join marts.fct_transactions as transactions using (transaction_id)
            where labels.split = ?
            order by transaction_id
            """,
            [split],
        ).df()
        for column in CATEGORIES:
            # The same categories in every split, so that the model always sees the same codes.
            source = "marts.fct_transactions"
            values = db.execute(f"select distinct {column} from {source} order by 1").fetchall()
            data[column] = pd.Categorical(data[column], [value for (value,) in values])
    return data


def feature_sets(data: pd.DataFrame) -> dict[str, list[str]]:
    not_features = {
        "transaction_id",
        "is_laundering",
        "scheme_id",
        "scheme_type",
        "is_after_main_period",
        "bootstrap_group",
    }
    everything = [column for column in data.columns if column not in not_features]
    return {"basic": BASIC_FEATURES, "network": everything}


def train(train_matrix: xgb.DMatrix, parameters: dict, seed: int, threads: int) -> xgb.Booster:
    parameters = dict(parameters)
    trees = parameters.pop("trees")
    return xgb.train(
        {
            "objective": "binary:logistic",
            "tree_method": "hist",
            "nthread": threads,
            "seed": seed,
            **parameters,
        },
        train_matrix,
        num_boost_round=trees,
    )


def matrix(
    data: pd.DataFrame, features: list[str], reference: xgb.DMatrix | None = None
) -> xgb.QuantileDMatrix:
    """Convert to XGBoost's compact format. Validation and test data need the training matrix."""
    return xgb.QuantileDMatrix(
        data[features], data["is_laundering"], enable_categorical=True, ref=reference
    )
