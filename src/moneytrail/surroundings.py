"""What happened around an alert: what both accounts did, and what shape the payments form.

Code is better at counting and at finding shapes than a language model, so this is done here. The
facts are used twice: to learn from closed cases, and as the first page of the agent's case file.

Only payments of the alert's type (ACH) count, from 72 hours before the alert to the investigation.
"""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import NamedTuple

import duckdb

HOURS_BEFORE = 72
HOURS_AFTER = 24
# Accounts with more payments than this connect everything with everything, so they are skipped.
BUSY_ACCOUNT = 60
MAX_LOOP = 7


class Payment(NamedTuple):
    at: datetime
    transaction_id: str
    sender: str
    receiver: str
    usd: float


@dataclass
class Network:
    """All payments, sorted by time, for looking up what an account sent and received."""

    payments: list[Payment]
    sent_by: dict[str, list[Payment]] = field(default_factory=lambda: defaultdict(list))
    received_by: dict[str, list[Payment]] = field(default_factory=lambda: defaultdict(list))

    def __post_init__(self) -> None:
        for payment in sorted(self.payments):
            self.sent_by[payment.sender].append(payment)
            self.received_by[payment.receiver].append(payment)

    def sent(self, account: str, start: datetime, end: datetime) -> list[Payment]:
        return between(self.sent_by.get(account, []), start, end)

    def received(self, account: str, start: datetime, end: datetime) -> list[Payment]:
        return between(self.received_by.get(account, []), start, end)


def between(payments: list[Payment], start: datetime, end: datetime) -> list[Payment]:
    """Payments from `start` to `end`, both included."""
    first = bisect_left(payments, start, key=lambda payment: payment.at)
    last = bisect_right(payments, end, key=lambda payment: payment.at)
    return payments[first:last]


def load_network(db: duckdb.DuckDBPyConnection, start: datetime, end: datetime) -> Network:
    rows = db.execute(
        """
        select transacted_at, transaction_id, from_account_id, to_account_id,
            cast(amount_usd as double)
        from marts.fct_transactions
        where payment_format = 'ACH' and not is_self_transfer and transacted_at between ? and ?
        """,
        [start, end],
    ).fetchall()
    return Network([Payment(*row) for row in rows])


def describe(network: Network, alert: Payment, investigated_at: datetime) -> tuple[dict, dict]:
    """The facts about one alert, and for each shape the payments that prove it."""
    start = alert.at - timedelta(hours=HOURS_BEFORE)
    minute = timedelta(minutes=1)
    facts = {"amount_usd": alert.usd}
    for name, account in (("sender", alert.sender), ("receiver", alert.receiver)):
        for period, first, last in (
            ("before", start, alert.at),
            ("after", alert.at + minute, investigated_at),
        ):
            sent = without(network.sent(account, first, last), alert)
            received = without(network.received(account, first, last), alert)
            facts |= {
                f"{name}_paid_accounts_{period}": len({p.receiver for p in sent}),
                f"{name}_usd_sent_{period}": sum(p.usd for p in sent),
                f"{name}_was_paid_by_{period}": len({p.sender for p in received}),
                f"{name}_usd_received_{period}": sum(p.usd for p in received),
            }

    def sent(account: str) -> list[Payment]:
        payments = network.sent(account, start, investigated_at)
        return payments if len(payments) <= BUSY_ACCOUNT else []

    def received(account: str) -> list[Payment]:
        payments = network.received(account, start, investigated_at)
        return payments if len(payments) <= BUSY_ACCOUNT else []

    # A payroll account pays everyone, and a shop is paid by everyone. That they are what two accounts
    # have in common means nothing.
    def is_busy(account: str) -> bool:
        return (
            max(
                len(network.sent(account, start, investigated_at)),
                len(network.received(account, start, investigated_at)),
            )
            > BUSY_ACCOUNT
        )

    paid_by_sender = [alert, *without(sent(alert.sender), alert)]
    paid_to_receiver = [alert, *without(received(alert.receiver), alert)]
    evidence = {
        "sender_pays_many": one_each(paid_by_sender, "receiver"),
        "many_pay_receiver": one_each(paid_to_receiver, "sender"),
        "sender_was_funded_by": one_each(received(alert.sender), "sender"),
        "receiver_passes_on_to": one_each(sent(alert.receiver), "receiver"),
        "same_destination": meeting_point(paid_by_sender, "receiver", sent, is_busy),
        "same_source": meeting_point(paid_to_receiver, "sender", received, is_busy),
        "loop": find_loop(alert, sent),
    }
    facts |= {
        "accounts_paid_by_sender": len(evidence["sender_pays_many"]),
        "accounts_paying_receiver": len(evidence["many_pay_receiver"]),
        "accounts_funding_sender": len(evidence["sender_was_funded_by"]),
        "accounts_paid_by_receiver": len(evidence["receiver_passes_on_to"]),
        "routes_to_same_destination": len(evidence["same_destination"]) // 2,
        "routes_from_same_source": len(evidence["same_source"]) // 2,
        "payments_in_loop": len(evidence["loop"]),
    }
    return facts, evidence


def without(payments: list[Payment], alert: Payment) -> list[Payment]:
    return [p for p in payments if p.transaction_id != alert.transaction_id]


def one_each(payments: list[Payment], side: str) -> list[Payment]:
    """The first payment for each different account on that side."""
    first = {}
    for payment in payments:
        first.setdefault(getattr(payment, side), payment)
    return list(first.values())


def meeting_point(payments: list[Payment], side: str, next_payments, is_busy) -> list[Payment]:
    """Several accounts in the middle that all lead to the same account: two payments per route.

    With side "receiver", the sender pays the accounts in the middle, and they all pay one account.
    With side "sender" it is the same backwards: one account paid everyone who pays the receiver.
    """
    other_side = {"receiver": "sender", "sender": "receiver"}[side]
    start = getattr(payments[0], other_side)
    middle = {getattr(p, side): p for p in reversed(payments)}
    routes = defaultdict(list)
    for account, first in middle.items():
        for second in one_each(next_payments(account), side):
            end = getattr(second, side)
            if end != start and end not in middle and not is_busy(end):
                routes[end].append((first, second))
    if not routes:
        return []
    best = max(routes.values(), key=len)
    return [payment for route in best for payment in route]


def find_loop(alert: Payment, sent) -> list[Payment]:
    """The shortest way for money to get from the receiver back to the sender, with the alert."""
    paths = {alert.receiver: [alert]}
    current = [alert.receiver]
    while current and len(paths) < 400:
        following = []
        for account in current:
            if len(paths[account]) >= MAX_LOOP:
                continue
            for payment in sent(account):
                if payment.receiver == alert.sender:
                    return [*paths[account], payment]
                if payment.receiver not in paths:
                    paths[payment.receiver] = [*paths[account], payment]
                    following.append(payment.receiver)
        current = following
    return []


def name_shape(facts: dict) -> str:
    """The laundering scheme that the shape looks like most. A simple rule, right about half the time."""
    if facts["routes_to_same_destination"] >= 2 or facts["routes_from_same_source"] >= 2:
        return "scatter_gather"
    if facts["payments_in_loop"] >= 3:
        return "cycle"
    pays_many = facts["accounts_paid_by_sender"] >= 3
    paid_by_many = facts["accounts_paying_receiver"] >= 3
    if (pays_many and facts["accounts_funding_sender"] >= 2) or (
        paid_by_many and facts["accounts_paid_by_receiver"] >= 2
    ):
        return "gather_scatter"
    if pays_many:
        return "fan_out"
    if paid_by_many:
        return "fan_in"
    return "random"
