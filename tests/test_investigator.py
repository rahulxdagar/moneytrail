"""Runs the agent's steps with a scripted model, so no language model is needed."""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from moneytrail.agent import investigator
from moneytrail.agent.report import Evidence

PAYMENT = {"transaction_id": "T1", "from": "1-80000AAA0", "to": "2-80000BBB0"}


@tool
def get_account(account_id: str) -> str:
    """Look up an account."""
    return json.dumps({"payments": [PAYMENT]})


@tool
def search_guidance(query: str) -> str:
    """Search the guidance."""
    return json.dumps({"indicators": [{"indicator_id": "FIN-001"}]})


def call(name: str, **arguments) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": arguments, "id": name}])


def report(transaction_id: str = "T1", as_text: bool = False) -> AIMessage:
    signs = [{"statement": "Money moved on at once.", "transaction_ids": [transaction_id]}]
    return call(
        "Report",
        signs_of_laundering=json.dumps(signs) if as_text else signs,
        signs_against=[],
        indicator_ids=["FIN-001"],
        scheme="fan_out",
        summary="Money moved on at once.",
        suspicion=80,
        decision="escalate",
    )


LOOK_UP = call("get_account", account_id="1-80000AAA0")
SEARCH = call("search_guidance", query="money moves on at once")
FINISHED = AIMessage("I have seen enough.")


@pytest.fixture
def run(monkeypatch):
    """Run the agent on a list of answers. Returns the final state and the settings of each call."""

    def run_with(answers: list[AIMessage]):
        remaining, settings = list(answers), []

        class ScriptedModel:
            def __init__(self, **options):
                self.options = options

            def bind_tools(self, tools):
                return self

            async def ainvoke(self, messages):
                settings.append(self.options)
                # Every real answer has its own ID. Two messages with the same ID count as one.
                new_id = {"id": f"answer-{len(settings)}"}
                return remaining.pop(0).model_copy(update=new_id, deep=True)

        monkeypatch.setattr(investigator, "ChatOllama", ScriptedModel)
        graph = investigator.build_graph([get_account, search_guidance], Evidence(), 70)
        start = {
            "messages": [HumanMessage("Investigate this alert.")],
            "tool_calls": 0,
            "repairs": 0,
            "report": None,
            "unreadable": "",
            "problems": [],
        }
        state = asyncio.run(graph.ainvoke(start, {"recursion_limit": 60}))
        assert not remaining, "the agent stopped before it had used all answers"
        return state, settings

    return run_with


def test_a_good_report_is_accepted_at_once(run):
    state, _ = run([LOOK_UP, SEARCH, FINISHED, report()])
    assert state["report"].decision == "escalate"
    assert state["problems"] == []
    assert state["repairs"] == 0


def test_guidance_is_searched_even_if_the_agent_forgets(run):
    state, _ = run([LOOK_UP, FINISHED, SEARCH, report()])
    assert state["problems"] == []


def test_an_invented_transaction_is_sent_back(run):
    state, _ = run([LOOK_UP, SEARCH, FINISHED, report("T999"), report()])
    complaint = [m for m in state["messages"] if isinstance(m, ToolMessage)][-1]
    assert "T999" in complaint.content
    assert state["problems"] == []
    assert state["repairs"] == 1


def test_calling_another_tool_instead_of_the_report_is_explained_and_retried(run):
    state, settings = run([LOOK_UP, SEARCH, FINISHED, LOOK_UP, report()])
    complaint = [m for m in state["messages"] if isinstance(m, ToolMessage)][-1]
    assert "get_account can't be used any more" in complaint.content
    assert state["report"] is not None
    assert settings[-1]["temperature"] > 0, "the retry must vary, or it repeats the mistake"


def test_a_report_with_lists_as_text_is_accepted(run):
    state, _ = run([LOOK_UP, SEARCH, FINISHED, report(as_text=True)])
    assert state["report"].signs_of_laundering[0].transaction_ids == ["T1"]
    assert state["repairs"] == 0


def test_it_gives_up_after_two_repairs_and_keeps_the_problem(run):
    state, _ = run([LOOK_UP, SEARCH, FINISHED, LOOK_UP, LOOK_UP, LOOK_UP])
    assert state["report"] is None
    assert state["problems"]
    assert state["repairs"] == investigator.MAX_REPAIRS


def test_tool_calls_are_limited(run):
    state, _ = run([LOOK_UP] * investigator.MAX_TOOL_CALLS + [SEARCH, report()])
    assert state["tool_calls"] == investigator.MAX_TOOL_CALLS
    assert state["problems"] == []
