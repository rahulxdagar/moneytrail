import json

from moneytrail.agent.report import (
    Evidence,
    Finding,
    Report,
    check,
    read_report,
    remove_unsupported,
)

A, B, C = "1-800000001", "2-800000002", "3-800000003"


def evidence() -> Evidence:
    result = Evidence()
    result.add_result(
        "R1",
        {
            "note": "the text T9999999 in a note is not evidence",
            "transactions": [{"transaction_id": "T0000001", "from": A, "to": B}],
        },
    )
    result.add_result("R2", {"loops": [], "note": "nothing"})
    result.add_result("R3", {"indicators": [{"indicator_id": "FIN-044", "text": "..."}]})
    return result


def report(*signs: Finding, **changes) -> Report:
    values = {
        "signs_of_laundering": list(signs),
        "signs_against": [],
        "indicator_ids": ["FIN-044"],
        "scheme": "none",
        "suspicion": 70,
        "decision": "escalate",
        "summary": "",
    }
    return Report(**{**values, **changes})


def finding(statement="A fact", transactions=(), empty=()) -> Finding:
    return Finding(
        statement=statement, transaction_ids=list(transactions), empty_result_ids=list(empty)
    )


def test_supported_findings_pass():
    good = [
        finding(f"{A} paid {B}", ["T0000001"]),
        finding("No loops were found", empty=["R2"]),
    ]
    assert check(report(*good), evidence(), 70) == []


def test_each_kind_of_unsupported_finding_is_caught():
    cases = {
        "no evidence": finding(),
        "no tool returned": finding(transactions=["T0000002"]),
        "no tool returned ": finding(transactions=["T9999999"]),  # only appeared in free text
        "no cited transaction involves it": finding(f"{C} is involved", ["T0000001"]),
        "not an empty tool result": finding("Nothing was sent", empty=["R1"]),
    }
    for message, bad in cases.items():
        problems = check(report(bad), evidence(), 70)
        assert len(problems) == 1 and message.strip() in problems[0]


def test_unknown_indicators_are_caught():
    problems = check(
        report(finding(transactions=["T0000001"]), indicator_ids=["FIN-001"]), evidence(), 70
    )
    assert "FIN-001" in problems[0]


def test_a_dismissal_needs_evidence_too():
    only_empty = [finding("The money has not moved on", empty=["R2"])]
    dismissed = {"decision": "dismiss", "suspicion": 30}
    assert "dismiss" in check(report(**dismissed), evidence(), 30)[0]
    assert "dismiss" in check(report(**dismissed, signs_against=only_empty), evidence(), 30)[0]
    supported = [finding(transactions=["T0000001"])]
    assert check(report(**dismissed, signs_against=supported), evidence(), 30) == []


def test_an_amount_needs_a_payment_behind_it():
    problems = check(report(finding(f"{A} received $5,000", empty=["R2"])), evidence(), 70)
    assert "states an amount" in problems[0]


def test_a_count_of_zero_shows_that_there_was_nothing():
    nothing_sent = Evidence()
    nothing_sent.add_result("R1", {"after_alert": {"payments_sent": 0, "payments_received": 3}})
    nothing_sent.add_result("R2", {"after_alert": {"payments_sent": 1, "payments_received": 3}})
    assert nothing_sent.empty_results == {"R1"}


def test_the_suspicion_stays_near_the_estimate_and_fits_the_decision():
    good = finding(f"{A} paid {B}", ["T0000001"])
    assert "at most 20 points" in check(report(good, suspicion=95), evidence(), 70)[0]
    assert "does not fit" in check(report(good, suspicion=40), evidence(), 50)[0]


def test_unsupported_findings_are_removed():
    good, bad = finding(transactions=["T0000001"]), finding(transactions=["T0000002"])
    cleaned = remove_unsupported(report(good, bad, indicator_ids=["FIN-001"]), evidence())
    assert cleaned.signs_of_laundering == [good]
    assert cleaned.indicator_ids == []


def test_a_report_with_lists_written_as_text_is_accepted():
    expected = report(finding(transactions=["T0000001"]))
    args = expected.model_dump()
    args["signs_of_laundering"] = json.dumps(args["signs_of_laundering"])
    args["indicator_ids"] = json.dumps(args["indicator_ids"])
    assert read_report([{"name": "Report", "args": args}]) == (expected, "")


def test_an_unreadable_report_is_explained():
    assert "did not call" in read_report([])[1]
    assert "get_account can't be used" in read_report([{"name": "get_account", "args": {}}])[1]
    args = report().model_dump() | {"suspicion": 140}
    assert "suspicion" in read_report([{"name": "Report", "args": args}])[1]
