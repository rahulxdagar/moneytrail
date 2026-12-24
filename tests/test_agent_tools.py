"""Checks the agent's tools on a small made-up network.

A pays B, B pays C, C pays A (a loop), and the alert is raised on C -> A at 12:00.
The alert is investigated 24 hours later. A pays D before that, so the agent may see it. D pays A one
minute too late, so the agent must never see that payment.
HUB makes 300 payments to B.
"""

import json
from datetime import datetime, timedelta

import duckdb
import pytest

from moneytrail.agent.tools import MAX_ROWS, Case
from moneytrail.surroundings import Network, Payment, describe

NOON = datetime(2022, 9, 7, 12, 0)


@pytest.fixture
def case(tmp_path):
    payments = [
        ("T1", NOON - timedelta(hours=100), "A", "B", 1000),  # more than 72 hours before
        ("T2", NOON - timedelta(hours=5), "A", "B", 1000),
        ("T3", NOON - timedelta(hours=3), "B", "C", 990),
        ("T4", NOON, "C", "A", 980),
        ("T5", NOON + timedelta(hours=2), "A", "D", 970),
        ("T6", NOON + timedelta(hours=24, minutes=1), "D", "A", 5000),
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
        payments = [Payment(at, i, f, t, usd) for i, at, f, t, usd in payments]
        alert = next(p for p in payments if p.transaction_id == "T4")
        facts, evidence = describe(Network(payments), alert, NOON + timedelta(hours=24))
        lesson = {"fact": "accounts_paid_by_receiver", "value": 1, "group": "1"}
        lesson |= {"closed_cases": 40, "percent_laundering": 80, "usual_percent": 50}
        db.execute(
            "create table alerts as select 'A1' as alert_id, 'T4' as transaction_id, "
            "cast(0.9 as double) as score, cast(0.654 as double) as estimate, $1 as investigated_at, "
            "$2 as facts, $3 as evidence, $4 as lessons",
            [
                NOON + timedelta(hours=24),
                json.dumps(facts),
                json.dumps({k: [p.transaction_id for p in v] for k, v in evidence.items()}),
                json.dumps([lesson]),
            ],
        )
        db.execute(
            "create table alert_reasons as "
            "select 'A1' as alert_id, 'amount_usd' as feature, '980' as value, 1.0 as effect"
        )
    return Case("A1", path)


def test_nothing_after_the_investigation_is_returned(case):
    everything = [
        case.get_case_file(),
        case.get_account("A"),
        case.list_transactions("A", "received"),
        case.list_transactions("D", "sent"),
        case.follow_money("T4", "forwards"),
        case.follow_money("T4", "backwards"),
        case.follow_money("T6", "backwards"),
        case.find_loops("A"),
    ]
    assert "T6" not in json.dumps(everything[:-2] + everything[-1:])
    assert everything[-2] == {"error": "Unknown transaction: T6"}


def test_payments_after_the_alert_are_marked(case):
    result = case.list_transactions("A", "sent")
    assert {t["transaction_id"]: t["after_alert"] for t in result["transactions"]} == {
        "T5": True,
        "T2": False,
    }
    account = case.get_account("A")
    assert account["72_hours_before_alert"]["payments_sent"] == 1
    assert account["after_alert"]["payments_sent"] == 1


def test_case_file_shows_the_estimate_and_the_proof_of_each_shape(case):
    file = case.get_case_file()
    assert file["estimate_from_closed_cases"]["percent"] == 65
    assert "80% of 40 similar closed cases" in file["estimate_from_closed_cases"]["lessons"][0]
    assert "raises the suspicion" in file["estimate_from_closed_cases"]["lessons"][0]
    assert [t["transaction_id"] for t in file["loops"][0]["transactions"]] == ["T2", "T3", "T4"]
    funded = next(s for s in file["shapes"] if s["shape"] == "Accounts that paid the sender: 1")
    assert [t["transaction_id"] for t in funded["transactions"]] == ["T3"]
    assert file["looks_most_like"] == "cycle"


def test_payments_before_the_72_hours_are_not_listed(case):
    assert "T1" not in json.dumps(case.list_transactions("A", "sent"))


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
