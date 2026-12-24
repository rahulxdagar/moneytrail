"""Pick alerts of 8 September to work with: 40 to improve the agent on, and 40 others to check it once.

Usage: uv run python scripts/choose_development_cases.py

Each set has 20 false alarms and 20 real ones, and half of the real ones are weak alerts, because
those are the hard ones. The files list only the alert IDs in random order, not which ones are real.
"""

import json

import duckdb

from moneytrail import risk_model
from moneytrail.agent.tools import AGENT_DATABASE
from moneytrail.closed_cases import WEAK_ALERT

FOLDER = risk_model.ROOT / "evaluation"
SETS = ["development_cases", "check_cases"]


def main() -> None:
    already_used = json.loads((FOLDER / "first_cases.json").read_text())
    with duckdb.connect(str(AGENT_DATABASE), read_only=True) as db:
        db.execute(f"attach '{risk_model.DATABASE}' as main_db (read_only)")
        rows = db.execute(
            """
            with candidates as (
                select
                    alerts.alert_id,
                    labels.is_laundering,
                    labels.is_laundering and alerts.score < $1 as is_weak_real,
                    -- One alert per scheme or sender, so that the cases differ from each other.
                    row_number() over (
                        partition by coalesce(
                            'scheme ' || labels.scheme_id, transactions.from_account_id
                        )
                        order by alerts.score >= $1, md5(alerts.alert_id)
                    ) as position
                from alerts
                inner join transactions using (transaction_id)
                inner join main_db.evaluation.transaction_labels as labels using (transaction_id)
                where labels.split = 'validation' and alerts.alert_id not in (select unnest($2))
            ),

            shuffled as (
                select *, row_number() over (
                    partition by is_laundering, is_weak_real order by md5(alert_id)
                ) as place
                from candidates
                where position = 1
            )

            select alert_id, (place - 1) // if(is_laundering, 10, 20) as set_number
            from shuffled
            where set_number < 2
            order by md5(alert_id || 'shuffle')
            """,
            [WEAK_ALERT, already_used],
        ).fetchall()
    for number, name in enumerate(SETS):
        chosen = [alert_id for alert_id, set_number in rows if set_number == number]
        (FOLDER / f"{name}.json").write_text(json.dumps(chosen, indent=2) + "\n")
        print(f"{name}: {len(chosen)} cases")


if __name__ == "__main__":
    main()
