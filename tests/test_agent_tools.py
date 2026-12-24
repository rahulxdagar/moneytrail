"""Checks the agent's tools on a small made-up network.

A pays B, B pays C, C pays A (a loop), and the alert is raised on C -> A at 12:00.
D pays A one minute later, so the agent must never see that payment.
HUB makes 300 payments to B.
"""

import json
from datetime import datetime, timedelta

import duckdb
import pytest

from moneytrail.agent.tools import MAX_ROWS, Case

NOON = datetime(2022, 9, 7, 12, 0)


@pytest.fixture
def case(tmp_path):
    payments = [
        ("T1", NOON - timedelta(hours=100), "A", "B", 1000),  # more than 72 hours before
        ("T2", NOON - timedelta(hours=5), "A", "B", 1000),
        ("T3", NOON - timedelta(hours=3), "B", "C", 990),
        ("T4", NOON, "C", "A", 980),
        ("T5", NOON + timedelta(minutes=1), "D", "A", 5000),
    ]
    payments += [(f"H{i:03d}", NOON - timedelta(hours=4), "HUB", "B", 10) for i in range(300)]
    path = tmp_path / "agent.duckdb"
    with duckdb.connect(str(path)) as db:
        db.execute(
            "create table transactions (transaction_id text, transacted_at timestamp, "
            "from_account_id text, to_account_id text, amount_usd decimal(20, 2), "
            "payment_format text, paid_currency text, is_self_transfer boolean)"
        )
        db.executemany(
            "insert into transactions values (?, ?, ?, ?, ?, 'ACH', 'US Dollar', false)", payments
        )
        db.execute(
            "create table accounts as select unnest(['A', 'B', 'C', 'D', 'HUB']) as account_id, "
            "'Bank' as bank_name, 'Owner' as owner_name, 'Corporation' as owner_type, "
            "account_id as owner_id"
        )
        db.execute(
            "create table alerts as select 'A1' as alert_id, 'T4' as transaction_id, cast(0.9 as double) as score"
        )
        db.execute(
            "create table alert_reasons as "
            "select 'A1' as alert_id, 'amount_usd' as feature, '980' as value, 1.0 as effect"
        )
    return Case("A1", path)


def test_nothing_after_the_alert_is_returned(case):
    everything = [
        case.get_alert(),
        case.get_account("A"),
        case.list_transactions("A", "received"),
        case.list_transactions("D", "sent"),
        case.follow_money("T4", "forwards"),
        case.follow_money("T4", "backwards"),
        case.follow_money("T5", "backwards"),
        case.find_loops("A"),
    ]
    assert "T5" not in json.dumps(everything[:-2] + everything[-1:])
    assert everything[-2] == {"error": "Unknown transaction: T5"}


def test_only_the_last_72_hours_are_listed(case):
    result = case.list_transactions("A", "sent")
    assert [t["transaction_id"] for t in result["transactions"]] == ["T2"]


def test_long_lists_are_cut_and_say_so(case):
    result = case.list_transactions("HUB", "sent")
    assert len(result["transactions"]) == MAX_ROWS
    assert result["payments"] == 300
    assert "newest 20 of 300" in result["note"]


def test_money_is_followed_back_to_its_source(case):
    steps = case.follow_money("T4", "backwards")["steps"]
    assert [(s["step"], s["transaction_id"], s["linked_to"]) for s in steps][:1] == [
        (1, "T3", "T4")
    ]


def test_very_busy_accounts_are_not_followed(case):
    result = case.follow_money("T4", "backwards")
    assert not any(s["transaction_id"].startswith("H") for s in result["steps"])
    assert "not followed" in result["notes"][0]


def test_loop_is_found(case):
    loops = case.find_loops("A")["loops"]
    assert [[t["transaction_id"] for t in loop["transactions"]] for loop in loops] == [
        ["T2", "T3", "T4"]
    ]


def test_wrong_input_gives_an_error_the_agent_can_read(case):
    assert "error" in case.get_account("nobody")
    assert "error" in case.list_transactions("A", "sideways")
    assert "error" in case.follow_money("T4", "sideways")
