"""E2E: Account not found — agent should offer fallback support email."""

import pytest

from messages import FALLBACK


@pytest.mark.asyncio
async def test_account_not_found_offers_support_email(simulator, locale):
    """When no account found, agent should attempt lookup then offer help@f5.live."""
    result = await simulator.run(
        messages=FALLBACK[locale],
        wait_after_last=20.0,
    )
    lookup_attempted = result.tool_was_called("hyve_get_customer_info") or result.tool_was_called(
        "freshdesk_list_tickets"
    )
    assert lookup_attempted, (
        f"[{locale}] Agent never attempted account/ticket lookup. "
        f"Tools called: {result.tool_call_order()}"
    )
    assert result.agent_said("help@f5.live"), (
        f"[{locale}] Agent did not mention help@f5.live fallback email.\n"
        f"Agent said: {result.agent_messages()}"
    )
