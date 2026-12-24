"""Prepare a case file for every alert: facts, shapes, and what similar closed cases turned out to be.

Usage: uv run python scripts/learn_from_closed_cases.py            (practice: cases of 8 September)
       uv run python scripts/learn_from_closed_cases.py --test     (final test: 9-10 September)

The practice run also shows how well the estimate works, compared with the risk score.
"""

import argparse
import json
from datetime import timedelta

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from moneytrail import risk_model
from moneytrail.closed_cases import PERIODS, WEAK_ALERT, Experience
from moneytrail.surroundings import HOURS_AFTER, HOURS_BEFORE, Payment, describe, load_network

TEST_PLAN = risk_model.ROOT / "docs" / "agent_test_plan.md"
FACTS_TO_EXPLAIN = 5
REPEATS = 1000


def score_6_september() -> None:
    """The risk model was trained on this day, so score it with a model that only saw earlier days."""
    with duckdb.connect(str(risk_model.DATABASE)) as db:
        tables = db.execute("select table_name from information_schema.tables").fetchall()
        if ("earlier_scores",) in tables:
            return
        threshold = db.execute(
            "select min(score) from risk.transaction_scores where is_alert"
        ).fetchone()[0]
        days = db.execute(
            """
            select transaction_id, transacted_at >= '2022-09-06' as is_last_day
            from marts.fct_transactions where transacted_at < '2022-09-07'
            """
        ).df()
    data = risk_model.load("train")
    features = risk_model.feature_sets(data)["network"]
    data = data.merge(days, on="transaction_id", validate="one_to_one")
    earlier, last_day = data[~data["is_last_day"]], data[data["is_last_day"]]
    matrix = risk_model.matrix(earlier, features)
    parameters = json.loads(risk_model.PARAMETERS_FILE.read_text())["network"]
    model = risk_model.train(matrix, parameters, seed=0, threads=6)
    scores = last_day[["transaction_id"]].assign(
        score=model.predict(risk_model.matrix(last_day, features, matrix))
    )
    scores["is_alert"] = scores["score"] >= threshold
    with duckdb.connect(str(risk_model.DATABASE)) as db:
        db.register("scores", scores)
        db.execute("create table risk.earlier_scores as select * from scores")


def load_alerts(db: duckdb.DuckDBPyConnection, period) -> pd.DataFrame:
    return db.execute(
        """
        select t.transaction_id, t.transacted_at, t.from_account_id, t.to_account_id,
            cast(t.amount_usd as double) as amount_usd, s.score, t.transacted_at < $2 as is_closed,
            -- The outcome is only read for closed cases, and in practice to check the estimate.
            labels.is_laundering,
            coalesce('scheme ' || labels.scheme_id, t.from_account_id) as bootstrap_group
        from (
            select * from risk.transaction_scores where is_alert
            union all
            select * from risk.earlier_scores where is_alert
        ) as s
        inner join marts.fct_transactions as t using (transaction_id)
        inner join evaluation.transaction_labels as labels using (transaction_id)
        where t.transacted_at between $1 and $3
        order by t.transaction_id
        """,
        [period.closed_from, period.cases_from, period.end],
    ).df()


def show_quality(cases: pd.DataFrame) -> None:
    """Compare the estimate with the risk score. 0.5 is guessing, 1.0 is perfect."""
    print("Ranking quality (AUC)     risk score   closed cases   difference (95% interval)")
    for name, chosen in (
        ("all alerts", cases),
        ("weak alerts", cases[cases["score"] < WEAK_ALERT]),
    ):
        real = chosen["is_laundering"].to_numpy(dtype=bool)
        scores, estimates = chosen["score"].to_numpy(), chosen["estimate"].to_numpy()
        # Alerts of one scheme stay together, because they are right or wrong together.
        groups = list(chosen.reset_index(drop=True).groupby("bootstrap_group").indices.values())
        random = np.random.default_rng(0)
        differences = []
        for _ in range(REPEATS):
            i = np.concatenate([groups[g] for g in random.integers(len(groups), size=len(groups))])
            differences.append(
                roc_auc_score(real[i], estimates[i]) - roc_auc_score(real[i], scores[i])
            )
        low, high = np.percentile(differences, [2.5, 97.5])
        before, after = roc_auc_score(real, scores), roc_auc_score(real, estimates)
        print(
            f"{len(chosen):4} {name:20}{before:10.2f}{after:15.2f}{after - before:+12.2f} "
            f"({low:+.2f} to {high:+.2f})"
        )


def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--test", action="store_true")
    name = "test" if arguments.parse_args().test else "development"
    if name == "test" and not TEST_PLAN.exists():
        raise SystemExit(f"Write {TEST_PLAN.name} first. The test days are used only once.")
    period = PERIODS[name]

    score_6_september()
    with duckdb.connect(str(risk_model.DATABASE), read_only=True) as db:
        db.execute("set enable_progress_bar = false")
        alerts = load_alerts(db, period)
        network = load_network(db, period.closed_from - timedelta(hours=HOURS_BEFORE), period.end)

    alerts["investigated_at"] = (alerts["transacted_at"] + timedelta(hours=HOURS_AFTER)).clip(
        upper=period.end
    )
    described = [
        describe(
            network,
            Payment(
                row.transacted_at.to_pydatetime(),
                row.transaction_id,
                row.from_account_id,
                row.to_account_id,
                row.amount_usd,
            ),
            row.investigated_at.to_pydatetime(),
        )
        for row in alerts.itertuples()
    ]
    facts = pd.DataFrame([facts for facts, _ in described]).astype(float)
    known = facts.assign(risk_score=alerts["score"])
    closed = alerts["is_closed"].to_numpy()
    experience = Experience(known[closed], alerts.loc[closed, "is_laundering"])

    cases = alerts[~closed].copy()
    cases["estimate"] = experience.estimate(known[~closed])
    explained = experience.most_important_facts(known[~closed], FACTS_TO_EXPLAIN + 1)
    rows = []
    for (i, case), important in zip(cases.iterrows(), explained, strict=True):
        case_facts, evidence = described[i]
        lessons = []
        for fact in [fact for fact in important if fact != "risk_score"][:FACTS_TO_EXPLAIN]:
            similar = experience.similar_cases(fact, case_facts[fact], case["score"])
            if similar:
                lessons.append({"fact": fact, "value": case_facts[fact], **similar})
        rows.append(
            {
                "transaction_id": case["transaction_id"],
                "investigated_at": case["investigated_at"],
                "estimate": case["estimate"],
                "closed_cases": int(closed.sum()),
                "lessons": json.dumps(lessons),
                "facts": json.dumps(case_facts),
                "evidence": json.dumps(
                    {shape: [p.transaction_id for p in found] for shape, found in evidence.items()}
                ),
            }
        )
    case_files = pd.DataFrame(rows)
    with duckdb.connect(str(risk_model.DATABASE)) as db:
        db.register("new_case_files", case_files)
        db.execute(f"create or replace table risk.case_files_{name} as from new_case_files")
    print(f"{closed.sum()} closed cases, {len(cases)} case files written")

    if name == "development":
        show_quality(cases)


if __name__ == "__main__":
    main()
