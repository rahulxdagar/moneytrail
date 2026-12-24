import numpy as np
import pandas as pd
import pytest

from moneytrail.agent.features import explain_lesson
from moneytrail.closed_cases import PERIODS, Experience


@pytest.fixture(scope="module")
def experience():
    """Among weak alerts, paying many accounts always means laundering. Strong ones always are."""
    closed = pd.DataFrame(
        {
            "accounts_paid_by_sender": [1.0] * 40 + [6.0] * 40 + [1.0] * 40,
            "risk_score": [0.2] * 80 + [0.9] * 40,
        }
    )
    return Experience(closed, np.array([0] * 40 + [1] * 80))


def test_the_estimate_follows_the_closed_cases(experience):
    cases = pd.DataFrame({"accounts_paid_by_sender": [1.0, 6.0], "risk_score": [0.2, 0.2]})
    low, high = experience.estimate(cases)
    assert low < 0.3
    assert high > 0.7


def test_similar_cases_are_compared_with_alerts_of_the_same_strength(experience):
    lesson = experience.similar_cases("accounts_paid_by_sender", 1, risk_score=0.2)
    assert lesson == {
        "group": "1",
        "closed_cases": 40,
        "percent_laundering": 0,
        "usual_percent": 50,
    }
    text = explain_lesson({"fact": "accounts_paid_by_sender", "value": 1, **lesson})
    assert "lowers the suspicion" in text


def test_too_few_similar_cases_teach_nothing(experience):
    assert experience.similar_cases("accounts_paid_by_sender", 2, risk_score=0.2) is None


def test_closed_cases_are_always_older_than_the_cases_to_investigate():
    for period in PERIODS.values():
        assert period.closed_from < period.cases_from < period.end
