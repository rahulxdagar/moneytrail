"""What the agent can do to investigate one alert.

Two rules hold for every tool:
- Nothing after the time of the investigation is ever returned. That is up to 24 hours after the
  alert, because investigators look at an alert later, when the money may have moved on.
- Results are limited, and when something is left out, the result says so.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

import duckdb

from moneytrail.agent.features import explain, explain_lesson
from moneytrail.surroundings import name_shape

AGENT_DATABASE = Path(__file__).resolve().parents[3] / "data" / "agent.duckdb"

HOURS_BACK = 72
MAX_ROWS = 20
# Some accounts make thousands of payments. Following money through them leads nowhere.
BUSY_ACCOUNT = 200

# The shapes in the case file: how to say it, the fact it is about, and from which number it counts.
SHAPES = {
    "sender_pays_many": ("Accounts the sender paid: {count}", "accounts_paid_by_sender", 3),
    "many_pay_receiver": (
        "Accounts that paid the receiver: {count}",
        "accounts_paying_receiver",
        3,
    ),
    "sender_was_funded_by": (
        "Accounts that paid the sender: {count}",
        "accounts_funding_sender",
        1,
    ),
    "receiver_passes_on_to": (
        "Accounts the receiver paid: {count}",
        "accounts_paid_by_receiver",
        1,
    ),
    "same_destination": (
        "The sender's money reaches one same account through {count} accounts in between",
        "routes_to_same_destination",
        2,
    ),
    "same_source": (
        "One same account's money reaches the receiver through {count} accounts in between",
        "routes_from_same_source",
        2,
    ),
}
MAX_SHAPE_ROWS = 6

COLUMNS = """
    transaction_id, transacted_at, from_account_id, to_account_id, amount_usd, payment_format,
    paid_currency
"""


class Case:
    """One alert, and the tools to investigate it."""

    def __init__(self, alert_id: str, database: Path = AGENT_DATABASE):
        self.db = duckdb.connect(str(database), read_only=True)
        rows = self._query("select * from alerts where alert_id = ?", alert_id)
        if not rows:
            raise ValueError(f"Unknown alert: {alert_id}")
        self.alert_id = alert_id
        self.prepared = rows[0]
        self.transaction_id = rows[0]["transaction_id"]
        self.score = rows[0]["score"]
        self.alerted_at = self._query(
            "select transacted_at from transactions where transaction_id = ?", self.transaction_id
        )[0]["transacted_at"]
        self.since = self.alerted_at - timedelta(hours=HOURS_BACK)
        self.cutoff = rows[0]["investigated_at"]
        self.estimate = round(100 * rows[0]["estimate"])

    # ---- Tools

    def get_case_file(self) -> dict:
        """What is known before the investigation starts. Everything in it was worked out by code."""
        payment = self._payments([self.transaction_id])[0]
        reasons = self._query(
            "select feature, value from alert_reasons where alert_id = ? order by effect desc limit 3",
            self.alert_id,
        )
        facts = json.loads(self.prepared["facts"])
        evidence = json.loads(self.prepared["evidence"])
        shapes = [
            {
                "shape": text.format(count=facts[fact]),
                "transactions": self._payments(evidence[name]),
            }
            for name, (text, fact, least) in SHAPES.items()
            if facts[fact] >= least
        ]
        return {
            "alert_id": self.alert_id,
            "investigated_at": f"{self.cutoff:%Y-%m-%d %H:%M}",
            "payment": payment,
            "risk_score": round(self.score, 2),
            "reasons_for_the_score": [
                f"{explain(reason['feature'])}: {reason['value']}" for reason in reasons
            ],
            "estimate_from_closed_cases": {
                "percent": self.estimate,
                "lessons": [explain_lesson(x) for x in json.loads(self.prepared["lessons"])],
            },
            "sender": self.get_account(payment["from"]),
            "receiver": self.get_account(payment["to"]),
            "shapes": shapes,
            # Said openly, because "no loops" is only a fact if someone has looked.
            "loops": [{"transactions": self._payments(evidence["loop"])}]
            if evidence["loop"]
            else [],
            "looks_most_like": name_shape(facts),
        }

    def get_account(self, account_id: str) -> dict:
        """Who owns an account, at which bank, and what it did before and after the alert."""
        rows = self._query(
            """
            select account_id, bank_name, owner_name, owner_type,
                (select count(*) from accounts as others where others.owner_id = accounts.owner_id)
                    as accounts_of_this_owner
            from accounts where account_id = ?
            """,
            account_id,
        )
        if not rows:
            return {"error": f"Unknown account: {account_id}"}
        return {
            **rows[0],
            f"{HOURS_BACK}_hours_before_alert": self._activity(
                account_id, self.since, self.alerted_at
            ),
            "after_alert": self._activity(
                account_id, self.alerted_at + timedelta(minutes=1), self.cutoff
            ),
        }

    def list_transactions(
        self, account_id: str, direction: str, payment_format: str | None = None
    ) -> dict:
        """The payments an account sent or received, from 72 hours before the alert, newest first."""
        if direction not in ("sent", "received"):
            return {"error": "direction must be 'sent' or 'received'"}
        own, other = ("from", "to") if direction == "sent" else ("to", "from")
        where = f"""
            where {own}_account_id = $1 and not is_self_transfer
                and transacted_at between $2 and $3
                and ($4 is null or lower(payment_format) = lower($4))
        """
        values = [
            account_id,
            self.since,
            self.cutoff,
            payment_format or None,
        ]
        summary = self._query(
            f"""
            select count(*) as payments, count(distinct {other}_account_id) as different_accounts,
                cast(coalesce(sum(amount_usd), 0) as double) as total_usd
            from transactions {where}
            """,
            *values,
        )[0]
        rows = self._query(
            f"select {COLUMNS} from transactions {where} order by transaction_id desc limit {MAX_ROWS}",
            *values,
        )
        result = {**summary, "transactions": self._readable(rows)}
        if summary["payments"] > MAX_ROWS:
            result["note"] = f"Only the newest {MAX_ROWS} of {summary['payments']} are listed."
        return result

    def follow_money(self, transaction_id: str, direction: str, max_steps: int = 3) -> dict:
        """Follow a payment from account to account, forwards or backwards in time.

        Forwards: what did the receiver do with the money afterwards?
        Backwards: where did the sender get the money from?
        """
        if direction not in ("forwards", "backwards"):
            return {"error": "direction must be 'forwards' or 'backwards'"}
        start = self._query(
            f"select {COLUMNS} from transactions where transaction_id = ? and transacted_at <= ?",
            transaction_id,
            self.cutoff,
        )
        if not start:
            return {"error": f"Unknown transaction: {transaction_id}"}

        forwards = direction == "forwards"
        current, steps, notes = start, [], []
        seen = {transaction_id}
        visited_accounts = set()
        for step in range(1, min(max_steps, 5) + 1):
            following = []
            for payment in current:
                account = payment["to_account_id" if forwards else "from_account_id"]
                if account in visited_accounts:
                    continue
                visited_accounts.add(account)
                candidates = self._next_payments(payment, account, forwards)
                if len(candidates) > BUSY_ACCOUNT:
                    notes.append(
                        f"{account} has over {BUSY_ACCOUNT} payments, so it was not followed."
                    )
                    continue
                if len(candidates) > 5:
                    notes.append(
                        f"{account} has {len(candidates)} possible payments. Only the 5 most similar "
                        "in type and amount are shown."
                    )
                for candidate in candidates[:5]:
                    if candidate["transaction_id"] not in seen:
                        seen.add(candidate["transaction_id"])
                        following.append(candidate)
                        steps.append(
                            {
                                "step": step,
                                "linked_to": payment["transaction_id"],
                                **self._readable([candidate])[0],
                            }
                        )
            # Keep the result small enough to read: at most 10 payments are followed further.
            current = following[:10]
            if not current:
                break
        return {"start": transaction_id, "direction": direction, "steps": steps, "notes": notes}

    def find_loops(self, account_id: str) -> dict:
        """Look for money that left an account and came back to it through other accounts."""
        rows = self._query(
            f"""
            with recursive payments as (
                select transaction_id, transacted_at, from_account_id, to_account_id
                from transactions
                where not is_self_transfer and payment_format = (
                    select payment_format from transactions where transaction_id = $4
                ) and transacted_at between $2 and $3
            ),
            busy as (
                select from_account_id from payments group by all having count(*) > {BUSY_ACCOUNT}
            ),
            followed as (
                select * from payments
                where from_account_id not in (select from_account_id from busy)
            ),
            paths as (
                select to_account_id as at_account, transacted_at, [transaction_id] as path
                from followed where from_account_id = $1
                union all
                select f.to_account_id, f.transacted_at, list_append(p.path, f.transaction_id)
                from paths as p
                inner join followed as f
                    on f.from_account_id = p.at_account and f.transacted_at >= p.transacted_at
                where p.at_account <> $1 and len(p.path) < 6
                    and not list_contains(p.path, f.transaction_id)
            )
            select path from paths where at_account = $1 order by len(path), path limit 3
            """,
            account_id,
            self.since,
            self.cutoff,
            self.transaction_id,
        )
        loops = []
        for row in rows:
            payments = self._query(
                f"select {COLUMNS} from transactions where list_contains($1, transaction_id) "
                "order by transaction_id",
                row["path"],
            )
            loops.append({"length": len(payments), "transactions": self._readable(payments)})
        return {
            "loops": loops,
            "note": "Checked loops of up to 6 payments of the same type as the alert.",
        }

    # ---- Helpers

    def _payments(self, transaction_ids: list[str]) -> list[dict]:
        rows = self._query(
            f"select {COLUMNS} from transactions where transaction_id in (select unnest($1)) "
            "order by transaction_id",
            transaction_ids[:MAX_SHAPE_ROWS],
        )
        return self._readable(rows)

    def _activity(self, account_id: str, start: datetime, end: datetime) -> dict:
        return self._query(
            """
            select
                count(*) filter (where from_account_id = $1) as payments_sent,
                count(distinct to_account_id) filter (where from_account_id = $1) as paid_accounts,
                cast(coalesce(sum(amount_usd) filter (where from_account_id = $1), 0) as double)
                    as usd_sent,
                count(*) filter (where to_account_id = $1) as payments_received,
                count(distinct from_account_id) filter (where to_account_id = $1) as paid_by_accounts,
                cast(coalesce(sum(amount_usd) filter (where to_account_id = $1), 0) as double)
                    as usd_received
            from transactions
            where (from_account_id = $1 or to_account_id = $1)
                and not is_self_transfer and transacted_at between $2 and $3
            """,
            account_id,
            start,
            end,
        )[0]

    def _next_payments(self, payment: dict, account: str, forwards: bool) -> list[dict]:
        """Payments that could carry the same money on, the most similar ones first."""
        window = timedelta(hours=HOURS_BACK)
        if forwards:
            column, start, end = "from", payment["transacted_at"], payment["transacted_at"] + window
        else:
            column, start, end = "to", payment["transacted_at"] - window, payment["transacted_at"]
        return self._query(
            f"""
            select {COLUMNS} from transactions
            where {column}_account_id = $1 and not is_self_transfer and transaction_id <> $2
                and transacted_at between $3 and least($4, $5)
            order by
                payment_format <> $6,
                abs(ln((cast(amount_usd as double) + 1) / (cast($7 as double) + 1))),
                transaction_id
            limit {BUSY_ACCOUNT + 1}
            """,
            account,
            payment["transaction_id"],
            start,
            end,
            self.cutoff,
            payment["payment_format"],
            payment["amount_usd"],
        )

    def _query(self, sql: str, *values) -> list[dict]:
        cursor = self.db.execute(sql, list(values))
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    def _readable(self, payments: list[dict]) -> list[dict]:
        return [
            {
                "transaction_id": p["transaction_id"],
                "time": p["transacted_at"].strftime("%Y-%m-%d %H:%M"),
                "from": p["from_account_id"],
                "to": p["to_account_id"],
                "usd": float(p["amount_usd"]),
                "type": p["payment_format"],
                "currency": p["paid_currency"],
                "after_alert": p["transacted_at"] > self.alerted_at,
            }
            for p in payments
        ]
