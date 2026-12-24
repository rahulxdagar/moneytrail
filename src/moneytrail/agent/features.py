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
