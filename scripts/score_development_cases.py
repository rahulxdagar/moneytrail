"""Compare the agent's reports with the labels, on development cases only.

Usage: uv run python scripts/score_development_cases.py data/cases/development
"""

import argparse
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from moneytrail import risk_model
from moneytrail.agent.tools import AGENT_DATABASE

RANKINGS = {"risk score": "risk_score", "closed cases": "estimate", "agent": "suspicion"}
REPEATS = 2000


def load_cases(folder: Path) -> pd.DataFrame:
    rows = []
    for path in sorted(folder.glob("*.json")):
        case = json.loads(path.read_text())
        report = case["report"] or {}
        rows.append(
            {
                "alert_id": case["alert_id"],
                "decision": report.get("decision"),
                "suspicion": report.get("suspicion"),
                "scheme": report.get("scheme"),
                "findings": len(report.get("signs_of_laundering", []))
                + len(report.get("signs_against", [])),
                "problems_left": len(case["problems_left"]),
                "repairs": case["repairs"],
                "tool_calls": case["tool_calls"],
                "seconds": case["seconds"],
            }
        )
    cases = pd.DataFrame(rows)
    with duckdb.connect(str(AGENT_DATABASE), read_only=True) as db:
        db.execute(f"attach '{risk_model.DATABASE}' as main_db (read_only)")
        labels = db.execute(
            """
            select alerts.alert_id, alerts.score as risk_score, 100 * alerts.estimate as estimate,
                labels.split, labels.is_laundering, labels.scheme_type as real_scheme
            from alerts
            inner join main_db.evaluation.transaction_labels as labels using (transaction_id)
            where alerts.alert_id in (select unnest(?))
            """,
            [cases["alert_id"].tolist()],
        ).df()
    if (labels["split"] == "test").any():
        raise SystemExit(
            "These cases are from the test period. This script is for development only."
        )
    return cases.merge(labels.drop(columns="split"), on="alert_id")


def interval(real: np.ndarray, ranking: np.ndarray) -> str:
    """95% bootstrap interval of the AUC."""
    random = np.random.default_rng(0)
    groups = [np.flatnonzero(real), np.flatnonzero(~real)]
    values = []
    for _ in range(REPEATS):
        chosen = np.concatenate([random.choice(group, len(group)) for group in groups])
        values.append(roc_auc_score(real[chosen], ranking[chosen]))
    low, high = np.percentile(values, [2.5, 97.5])
    return f"{low:.2f} to {high:.2f}"


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("folder", type=Path)
    cases = load_cases(arguments.parse_args().folder)
    print(cases.sort_values(["is_laundering", "alert_id"]).round(2).to_string(index=False))

    done = cases.dropna(subset=["decision"])
    real = done["is_laundering"].to_numpy(dtype=bool)
    print(f"\nReports written: {len(done)} of {len(cases)}")
    if real.any() and not real.all():
        print(f"\n{'':14}real escalated   false alarms dismissed   ranking quality (AUC)")
        for name, column in RANKINGS.items():
            ranking = done[column].to_numpy(dtype=float)
            # The risk score is no percentage. 0.5 is where this project separates weak from strong.
            escalated = ranking >= (0.5 if name == "risk score" else 50)
            print(
                f"{name:14}{escalated[real].sum():7} of {real.sum():<7}"
                f"{(~escalated[~real]).sum():11} of {(~real).sum():<9}"
                f"{roc_auc_score(real, ranking):9.2f} ({interval(real, ranking)})"
            )
    named = done[real].dropna(subset=["real_scheme"])
    print(f"\nRight scheme: {(named['scheme'] == named['real_scheme']).sum()} of {len(named)}")
    print(f"Reports with problems left: {(cases['problems_left'] > 0).sum()}")
    print(f"Median time: {cases['seconds'].median():.0f} seconds")


if __name__ == "__main__":
    main()
