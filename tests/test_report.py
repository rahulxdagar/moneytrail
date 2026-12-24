from moneytrail.agent.report import Evidence, Finding, Report, check, remove_unsupported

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
    assert check(report(*good), evidence()) == []


def test_each_kind_of_unsupported_finding_is_caught():
    cases = {
        "no evidence": finding(),
        "no tool returned": finding(transactions=["T0000002"]),
        "no tool returned ": finding(transactions=["T9999999"]),  # only appeared in free text
        "no cited transaction involves it": finding(f"{C} is involved", ["T0000001"]),
        "not an empty tool result": finding("Nothing was sent", empty=["R1"]),
    }
    for message, bad in cases.items():
        problems = check(report(bad), evidence())
        assert len(problems) == 1 and message.strip() in problems[0]


def test_unknown_indicators_are_caught():
    problems = check(
        report(finding(transactions=["T0000001"]), indicator_ids=["FIN-001"]), evidence()
    )
    assert "FIN-001" in problems[0]


def test_a_dismissal_needs_evidence_too():
    only_empty = [finding("The money has not moved on", empty=["R2"])]
    assert "dismiss" in check(report(decision="dismiss"), evidence())[0]
    assert "dismiss" in check(report(decision="dismiss", signs_against=only_empty), evidence())[0]
    supported = [finding(transactions=["T0000001"])]
    assert check(report(decision="dismiss", signs_against=supported), evidence()) == []


def test_unsupported_findings_are_removed():
    good, bad = finding(transactions=["T0000001"]), finding(transactions=["T0000002"])
    cleaned = remove_unsupported(report(good, bad, indicator_ids=["FIN-001"]), evidence())
    assert cleaned.signs_of_laundering == [good]
    assert cleaned.indicator_ids == []
