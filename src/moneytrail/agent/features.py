"""Explains the risk model's features in plain words, for the agent and for people."""

import re

BASIC = {
    "amount_usd": "amount of this payment in US dollars",
    "amount_paid": "amount of this payment in its own currency",
    "payment_format": "type of this payment",
    "paid_currency": "currency paid",
    "received_currency": "currency received",
    "hour_of_day": "hour of the day",
    "is_self_transfer": "sender and receiver are the same account",
    "is_same_bank": "both accounts are at the same bank",
    "earlier_payments_to_receiver_72h": "earlier payments from this sender to this receiver in 72 hours",
    "payments_back_from_receiver_72h": "payments from this receiver back to this sender in 72 hours",
}
ACTIVITY = {
    "sent": "payments sent by the {side}",
    "received": "payments received by the {side}",
    "receivers": "different accounts paid by the {side}",
    "senders": "different accounts that paid the {side}",
    "usd_sent": "US dollars sent by the {side}",
    "usd_received": "US dollars received by the {side}",
    "largest_sent": "largest payment sent by the {side}, in US dollars",
    "largest_received": "largest payment received by the {side}, in US dollars",
}


def explain(feature: str) -> str:
    if feature in BASIC:
        return BASIC[feature]
    side, rest = feature.split("_", 1)
    if rest == "minutes_since_previous":
        return f"minutes since the previous payment of the {side}"
    name, same_format, hours = re.fullmatch(r"(.+?)(_same_format)?_(\d+)h", rest).groups()
    text = ACTIVITY[name].format(side=side)
    if same_format:
        text += ", only this type of payment"
    return f"{text}, in {hours} hours"


FACTS = {
    "amount_usd": "amount of the alert payment",
    "accounts_paid_by_sender": "accounts the sender paid, before and after the alert",
    "accounts_paying_receiver": "accounts that paid the receiver, before and after the alert",
    "accounts_funding_sender": "accounts that paid the sender, before and after the alert",
    "accounts_paid_by_receiver": "accounts the receiver paid, before and after the alert",
    "routes_to_same_destination": "routes through which the sender's money reaches one same account",
    "routes_from_same_source": "routes through which one same account's money reaches the receiver",
    "payments_in_loop": "payments in a loop that brings the money back to the sender",
}
SIDE_FACTS = {
    "paid_accounts": "accounts the {side} paid",
    "usd_sent": "US dollars the {side} sent",
    "was_paid_by": "accounts that paid the {side}",
    "usd_received": "US dollars the {side} received",
}


def explain_fact(fact: str) -> str:
    """The same for the facts in the case file (see surroundings.py)."""
    if fact in FACTS:
        return FACTS[fact]
    side, rest = fact.split("_", 1)
    name, period = rest.rsplit("_", 1)
    return f"{SIDE_FACTS[name].format(side=side)} {period} the alert"


def explain_lesson(lesson: dict) -> str:
    """What similar closed cases turned out to be, and whether that is more or less than usual."""
    share, usual = lesson["percent_laundering"], lesson["usual_percent"]
    if share >= usual + 10:
        meaning = "raises the suspicion"
    elif share <= usual - 10:
        meaning = "lowers the suspicion"
    else:
        meaning = "says little"
    return (
        f"{explain_fact(lesson['fact'])}: {lesson['group']}. {share}% of {lesson['closed_cases']} "
        f"similar closed cases were laundering, usual is {usual}%. This {meaning}."
    )
