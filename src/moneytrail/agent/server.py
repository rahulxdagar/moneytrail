"""Offers the investigation tools over MCP (Model Context Protocol), for one alert.

Usage: uv run python -m moneytrail.agent.server A00227

The alert is fixed when the server starts. The agent can't ask for another one, and can't change
the point in time after which nothing is shown.
"""

import sys
from typing import Literal

from mcp.server.fastmcp import FastMCP

from moneytrail.agent.tools import Case
from moneytrail.guidance import search


def create_server(alert_id: str) -> FastMCP:
    case = Case(alert_id)
    server = FastMCP("moneytrail", log_level="WARNING")

    @server.tool()
    def get_account(account_id: str) -> dict:
        """Who owns an account, at which bank, and how much it sent and received before and after
        the alert."""
        return case.get_account(account_id)

    @server.tool()
    def list_transactions(
        account_id: str,
        direction: Literal["sent", "received"],
        payment_format: str | None = None,
    ) -> dict:
        """The payments an account sent or received, from 72 hours before the alert, newest first.
        Set payment_format (for example ACH) to see only one type of payment."""
        return case.list_transactions(account_id, direction, payment_format)

    @server.tool()
    def follow_money(transaction_id: str, direction: Literal["forwards", "backwards"]) -> dict:
        """Follow a payment from account to account for up to 3 steps. Backwards shows where the
        sender may have got the money. Forwards shows what the receiver did afterwards."""
        return case.follow_money(transaction_id, direction)

    @server.tool()
    def find_loops(account_id: str) -> dict:
        """Look for money that left an account and came back to it through other accounts."""
        return case.find_loops(account_id)

    @server.tool()
    def search_guidance(question: str) -> dict:
        """Search the official FINTRAC list of money laundering indicators. Describe the behaviour
        you see in plain words, for example: money leaves the account minutes after it arrives."""
        return {
            "indicators": [
                {"indicator_id": i.indicator_id, "text": i.text} for i in search(question, limit=5)
            ]
        }

    return server


if __name__ == "__main__":
    create_server(sys.argv[1]).run()
