"""Learns from closed cases: what did earlier alerts that looked like this one turn out to be?

A bank knows the outcome of the alerts it has already investigated. Here the alerts of the two days
before play that role. Only their outcomes are used, never those of the days being investigated.
"""

from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
import xgboost as xgb

MODELS = 5
SETTINGS = {
    "n_estimators": 120,
    "max_depth": 3,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.5,
    "min_child_weight": 3,
    "n_jobs": 4,
}
MIN_SIMILAR_CASES = 10
WEAK_ALERT = 0.5  # alerts with a lower risk score are the hard ones
COUNT_GROUPS = [
    (0, 0, "none"),
    (1, 1, "1"),
    (2, 2, "2"),
    (3, 4, "3 or 4"),
    (5, np.inf, "5 or more"),
]
USD_GROUPS = [
    (0, 999.995, "less than $1,000"),
    (999.995, 9_999.995, "$1,000 to $10,000"),
    (9_999.995, 99_999.995, "$10,000 to $100,000"),
    (99_999.995, np.inf, "$100,000 or more"),
]


@dataclass(frozen=True)
class Period:
    """Which alerts are closed, which are investigated, and the last minute anyone may look at."""

    closed_from: datetime
    cases_from: datetime
    end: datetime


PERIODS = {
    "development": Period(datetime(2022, 9, 6), datetime(2022, 9, 8), datetime(2022, 9, 8, 23, 59)),
    # Ends on 10 September, because after that day almost only laundering is left in the data.
    "test": Period(datetime(2022, 9, 7), datetime(2022, 9, 9), datetime(2022, 9, 10, 23, 59)),
}


class Experience:
    """A small model trained on closed cases, which can also say what its estimate is based on."""

    def __init__(self, closed: pd.DataFrame, is_laundering: np.ndarray):
        self.closed, self.is_laundering = closed, np.asarray(is_laundering, dtype=int)
        self.models = [
            xgb.XGBClassifier(**SETTINGS, random_state=seed).fit(closed, self.is_laundering)
            for seed in range(MODELS)
        ]

    def estimate(self, cases: pd.DataFrame) -> np.ndarray:
        """How likely each case is laundering, judging by the closed cases."""
        return np.mean([model.predict_proba(cases)[:, 1] for model in self.models], axis=0)

    def most_important_facts(self, cases: pd.DataFrame, how_many: int) -> list[list[str]]:
        """The facts that moved each estimate the most, up or down (SHAP values)."""
        matrix = xgb.DMatrix(cases)
        effects = np.mean(
            [m.get_booster().predict(matrix, pred_contribs=True)[:, :-1] for m in self.models],
            axis=0,
        )
        order = np.argsort(-np.abs(effects), axis=1)[:, :how_many]
        return [[cases.columns[i] for i in row] for row in order]

    def similar_cases(self, fact: str, value: float, risk_score: float) -> dict | None:
        """What closed cases with about the same value turned out to be.

        Only alerts of similar strength are compared, because most strong alerts are laundering
        whatever else is true. The usual share shows if the fact raises or lowers the suspicion.
        """
        groups = USD_GROUPS if "usd" in fact else COUNT_GROUPS
        low, high, name = next(g for g in groups if g[0] <= value <= g[1])
        same_strength = (self.closed["risk_score"] < WEAK_ALERT) == (risk_score < WEAK_ALERT)
        similar = same_strength.to_numpy() & self.closed[fact].between(low, high).to_numpy()
        if similar.sum() < MIN_SIMILAR_CASES:
            return None
        return {
            "group": name,
            "closed_cases": int(similar.sum()),
            "percent_laundering": round(100 * self.is_laundering[similar].mean()),
            "usual_percent": round(100 * self.is_laundering[same_strength].mean()),
        }
