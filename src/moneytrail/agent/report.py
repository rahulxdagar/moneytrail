"""The case report, and the code that checks its evidence."""

import json
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field, ValidationError

ACCOUNT_ID = re.compile(r"\b\d+-[0-9A-F]{9}\b")
AMOUNT = re.compile(r"\$\s?\d")

ESCALATE_FROM = 50
MAX_CHANGE = 20  # how far the agent may move away from the estimate, in points

Scheme = Literal[
    "fan_out",
    "fan_in",
    "gather_scatter",
    "scatter_gather",
    "cycle",
    "bipartite",
    "stack",
    "random",
    "none",
]


def as_list(value: Any) -> Any:
    """The model sometimes writes a list as text. The content is the same, so accept it."""
    if isinstance(value, str) and value.strip().startswith("["):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


class Finding(BaseModel):
    statement: str = Field(description="One fact, in one or two sentences.")
    transaction_ids: Annotated[list[str], BeforeValidator(as_list)] = Field(
        max_length=20,  # more than it is asked for, so that one ID too many doesn't cost the report
        description="Up to 6 transactions that show this fact, copied exactly from the tool results.",
    )
    empty_result_ids: Annotated[list[str], BeforeValidator(as_list)] = Field(
        default=[],
        max_length=2,
        description="Only for facts about something that was NOT found, such as no loops or no "
        "payments sent: the result_id that shows it, for example R4, or CASE for the case file.",
    )


class Report(BaseModel):
    signs_of_laundering: Annotated[list[Finding], BeforeValidator(as_list)] = Field(
        max_length=5, description="Facts that point to money laundering."
    )
    signs_against: Annotated[list[Finding], BeforeValidator(as_list)] = Field(
        max_length=5,
        description="Facts that point to normal business. Leave empty if there are none.",
    )
    indicator_ids: Annotated[list[str], BeforeValidator(as_list)] = Field(
        max_length=5,
        description="FINTRAC indicators from search_guidance that match, for example FIN-044.",
    )
    scheme: Scheme = Field(description="The pattern the payments form, or none.")
    summary: str = Field(description="Two or three sentences for the person who decides.")
    suspicion: int = Field(
        ge=0, le=100, description="How likely this is laundering, from 0 to 100 percent."
    )
    decision: Literal["escalate", "dismiss"]


def read_report(tool_calls: list[dict]) -> tuple[Report | None, str]:
    """The report, or a clear explanation for the model of why there is none."""
    if not tool_calls:
        return None, "You did not call the Report tool. Call it now with the full report."
    call = tool_calls[0]
    if call["name"] != "Report":
        return None, (
            f"{call['name']} can't be used any more, the investigation is over. Call the Report "
            "tool now, with what you already know."
        )
    try:
        return Report.model_validate(call["args"]), ""
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(str(part) for part in e['loc'])}: {e['msg']}" for e in error.errors()[:5]
        )
        return None, f"The report does not have the right form: {details}"


def shows_nothing(result: dict) -> bool:
    """Does some part of a result say that there was nothing, such as no loops or no payments sent?"""
    for name, value in result.items():
        if isinstance(value, dict) and shows_nothing(value):
            return True
        if name in ("loops", "transactions", "steps") and value == []:
            return True
        if name in ("payments_sent", "payments_received") and value == 0:
            return True
    return False


class Evidence:
    """Everything the tools returned during one investigation."""

    def __init__(self) -> None:
        self.transactions: dict[str, set[str]] = {}
        self.indicators: set[str] = set()
        self.empty_results: set[str] = set()

    def add_result(self, result_id: str, result: dict) -> None:
        self.add(result)
        if shows_nothing(result):
            self.empty_results.add(result_id)

    def add(self, result) -> None:
        """Collect IDs from the fields of a tool result, never from free text such as names."""
        if isinstance(result, list):
            for item in result:
                self.add(item)
        elif isinstance(result, dict):
            if "transaction_id" in result and "from" in result and "to" in result:
                self.transactions[result["transaction_id"]] = {result["from"], result["to"]}
            if "indicator_id" in result:
                self.indicators.add(result["indicator_id"])
            for value in result.values():
                self.add(value)


def problems_with(finding: Finding, evidence: Evidence) -> list[str]:
    label = f'"{finding.statement[:80]}"'
    not_empty = [i for i in finding.empty_result_ids if i not in evidence.empty_results]
    if not_empty:
        return [f"{label} cites {', '.join(not_empty)}, but that is not an empty tool result."]
    if not finding.transaction_ids:
        if finding.empty_result_ids and AMOUNT.search(finding.statement):
            return [f"{label} states an amount. Cite the transactions it comes from."]
        if finding.empty_result_ids:
            return []
        return [
            f"{label} has no evidence. Cite transaction IDs, or the result_id of an empty result."
        ]
    unknown = [i for i in finding.transaction_ids if i not in evidence.transactions]
    if unknown:
        return [f"{label} cites {', '.join(unknown)}, which no tool returned."]
    in_evidence = set().union(*(evidence.transactions[i] for i in finding.transaction_ids))
    missing = sorted(set(ACCOUNT_ID.findall(finding.statement)) - in_evidence)
    if missing:
        return [f"{label} is about {', '.join(missing)}, but no cited transaction involves it."]
    return []


def check(report: Report, evidence: Evidence, estimate: int) -> list[str]:
    """What is wrong with a report. An empty list means that it holds up."""
    problems = []
    for finding in report.signs_of_laundering + report.signs_against:
        problems += problems_with(finding, evidence)
    unknown = [i for i in report.indicator_ids if i not in evidence.indicators]
    if unknown:
        problems.append(
            f"The indicators {', '.join(unknown)} were not returned by search_guidance."
        )
    if abs(report.suspicion - estimate) > MAX_CHANGE:
        problems.append(
            f"The suspicion is {report.suspicion}, but the estimate is {estimate}. Move it by at "
            f"most {MAX_CHANGE} points."
        )
    if (report.decision == "escalate") != (report.suspicion >= ESCALATE_FROM):
        problems.append(
            f"The decision to {report.decision} does not fit a suspicion of {report.suspicion}. "
            f"Escalate from {ESCALATE_FROM}."
        )
    if report.decision == "escalate" and not report.signs_of_laundering:
        problems.append("The decision is to escalate, but there are no signs of laundering.")
    # Every tool stops at the time of the investigation. That something was not found by then proves
    # little, so an empty result alone is not enough to dismiss an alert.
    if report.decision == "dismiss" and not any(f.transaction_ids for f in report.signs_against):
        problems.append(
            "The decision is to dismiss, but no sign against laundering cites a transaction."
        )
    return problems


def remove_unsupported(report: Report, evidence: Evidence) -> Report:
    """Last resort: drop every finding that the evidence does not support."""
    return report.model_copy(
        update={
            "signs_of_laundering": [
                f for f in report.signs_of_laundering if not problems_with(f, evidence)
            ],
            "signs_against": [f for f in report.signs_against if not problems_with(f, evidence)],
            "indicator_ids": [i for i in report.indicator_ids if i in evidence.indicators],
        }
    )
