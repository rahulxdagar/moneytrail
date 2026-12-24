"""Checks the shapes on small made-up networks."""

from datetime import datetime, timedelta

import pytest

from moneytrail.surroundings import Network, Payment, describe, name_shape

NOON = datetime(2022, 9, 7, 12, 0)
INVESTIGATED = NOON + timedelta(hours=24)


def look(alert: tuple, *others: tuple):
    """Each payment is (hours from the alert, sender, receiver)."""
    payments = [
        Payment(NOON + timedelta(hours=hours), f"T{i}", sender, receiver, 100.0)
        for i, (hours, sender, receiver) in enumerate([alert, *others])
    ]
    return describe(Network(payments), payments[0], INVESTIGATED)


@pytest.mark.parametrize(
    ("scheme", "others"),
    {
        "fan_out": [(-1, "A", "C"), (1, "A", "D")],
        "fan_in": [(-1, "C", "B"), (1, "D", "B")],
        "gather_scatter": [(-3, "X", "A"), (-2, "Y", "A"), (-1, "A", "C"), (1, "A", "D")],
        "scatter_gather": [(1, "A", "C"), (2, "B", "Z"), (3, "C", "Z")],
        "cycle": [(1, "B", "C"), (2, "C", "A")],
        "random": [(1, "B", "C")],
    }.items(),
)
def test_shapes_are_recognised(scheme, others):
    facts, _ = look((0, "A", "B"), *others)
    assert name_shape(facts) == scheme


def test_the_same_shape_is_seen_from_the_other_end():
    # The alert is the last step here: X paid A and C, and both pay B.
    facts, evidence = look((0, "A", "B"), (-3, "X", "A"), (-2, "X", "C"), (-1, "C", "B"))
    assert facts["routes_from_same_source"] == 2
    assert {p.sender for p in evidence["same_source"]} == {"X", "A", "C"}


def test_before_and_after_are_counted_apart_and_the_alert_itself_is_not_counted():
    facts, _ = look((0, "A", "B"), (-1, "A", "C"), (1, "A", "D"), (2, "A", "D"))
    assert facts["sender_paid_accounts_before"] == 1
    assert facts["sender_paid_accounts_after"] == 1
    assert facts["sender_usd_sent_after"] == 200


def test_nothing_after_the_investigation_or_long_before_the_alert_is_used():
    alone, _ = look((0, "A", "B"))
    with_others, _ = look((0, "A", "B"), (24.1, "B", "A"), (24.1, "A", "C"), (-72.1, "X", "A"))
    assert with_others == alone


def test_very_busy_accounts_do_not_create_shapes():
    hub = [(-1, "HUB", f"C{i}") for i in range(100)]
    facts, _ = look((0, "A", "B"), (-2, "HUB", "A"), (-1, "HUB", "D"), (0, "D", "B"), *hub)
    assert facts["routes_from_same_source"] == 0
