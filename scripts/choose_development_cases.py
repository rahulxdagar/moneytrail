"""Pick 20 alerts to develop the agent on: 10 real ones and 10 false alarms.

Usage: uv run python scripts/choose_development_cases.py

All of them come from the validation days, never from the test period. The file lists only the
alert IDs in random order, not which ones are real.
"""

import json

import duckdb

from moneytrail import risk_model
from moneytrail.agent.tools import AGENT_DATABASE

CASES_FILE = risk_model.ROOT / "evaluation" / "development_cases.json"


def main() -> None:
    with duckdb.connect(str(AGENT_DATABASE), read_only=True) as db:
        db.execute(f"attach '{risk_model.DATABASE}' as main_db (read_only)")
        rows = db.execute(
            """
            with candidates as (
                select
                    alerts.alert_id,
                    labels.is_laundering,
                    -- One alert per scheme or sender, so that the cases differ from each other.
                    row_number() over (
                        partition by coalesce(
                            'scheme ' || labels.scheme_id, transactions.from_account_id
                        )
                        order by md5(alerts.alert_id)
                    ) as position
                from alerts
                inner join transactions using (transaction_id)
                inner join main_db.evaluation.transaction_labels as labels using (transaction_id)
                where labels.split = 'validation'
            )

            select alert_id
            from candidates
            where position = 1
            qualify row_number() over (partition by is_laundering order by md5(alert_id)) <= 10
            order by md5(alert_id || 'shuffle')
            """
        ).fetchall()
    CASES_FILE.write_text(json.dumps([alert_id for (alert_id,) in rows], indent=2) + "\n")
    print(f"Chose {len(rows)} cases")


if __name__ == "__main__":
    main()
