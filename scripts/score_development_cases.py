"""Compare the agent's reports with the labels, on development cases only.

Usage: uv run python scripts/score_development_cases.py data/cases/dev1
"""

import argparse
import json
from pathlib import Path

import duckdb
import pandas as pd
from sklearn.metrics import roc_auc_score

from moneytrail import risk_model
from moneytrail.agent.tools import AGENT_DATABASE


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
                "seconds": case["seconds"],
            }
        )
    cases = pd.DataFrame(rows)
    with duckdb.connect(str(AGENT_DATABASE), read_only=True) as db:
        db.execute(f"attach '{risk_model.DATABASE}' as main_db (read_only)")
        labels = db.execute(
            """
            select alerts.alert_id, alerts.score as risk_score, labels.split,
                labels.is_laundering, labels.scheme_type as real_scheme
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


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("folder", type=Path)
    cases = load_cases(arguments.parse_args().folder)
    print(cases.sort_values(["is_laundering", "alert_id"]).to_string(index=False))

    done = cases.dropna(subset=["decision"])
    real, false_alarm = done[done["is_laundering"]], done[~done["is_laundering"]]
    print(f"\nReports written: {len(done)} of {len(cases)}")
    print(f"Real laundering escalated: {(real['decision'] == 'escalate').sum()} of {len(real)}")
    print(
        f"False alarms dismissed: {(false_alarm['decision'] == 'dismiss').sum()} of {len(false_alarm)}"
    )
    if len(real) and len(false_alarm):
        # 0.5 is guessing, 1.0 puts every real case above every false alarm.
        for name in ["suspicion", "risk_score"]:
            auc = roc_auc_score(done["is_laundering"], done[name])
            print(f"Ranking quality (AUC) of {name}: {auc:.2f}")
    named = real.dropna(subset=["real_scheme"])
    print(f"Right scheme: {(named['scheme'] == named['real_scheme']).sum()} of {len(named)}")
    print(f"Reports with evidence problems left: {(cases['problems_left'] > 0).sum()}")
    print(f"Median time: {cases['seconds'].median():.0f} seconds")


if __name__ == "__main__":
    main()
