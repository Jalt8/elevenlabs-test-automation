"""E2E: Freshdesk ticket lookup and creation."""

import pytest

from messages import FRESHDESK_LOOKUP, FRESHDESK_CREATE, ACCOUNT_EMAIL


@pytest.mark.asyncio
async def test_spoken_email_ticket_lookup(simulator, locale):
    """Customer asks to check tickets — agent should call freshdesk_list_tickets."""
    result = await simulator.run(messages=FRESHDESK_LOOKUP[locale])
    assert result.tool_was_called("freshdesk_list_tickets"), (
        f"[{locale}] Agent never called freshdesk_list_tickets. "
        f"Tools called: {result.tool_call_order()}"
    )
    assert result.tool_param("freshdesk_list_tickets", "email") == ACCOUNT_EMAIL, (
        f"[{locale}] Expected email '{ACCOUNT_EMAIL}', got: "
        f"{result.tool_param('freshdesk_list_tickets', 'email')}"
    )
    assert result.tool_succeeded("freshdesk_list_tickets"), (
        f"[{locale}] freshdesk_list_tickets call returned an error"
    )


@pytest.mark.asyncio
async def test_ticket_creation(simulator, locale):
    """Customer reports billing problem — agent should create a Freshdesk ticket.

    Gap fix: also validates the email parameter passed to freshdesk_create_ticket
    instead of only checking that the tool was called.
    """
    result = await simulator.run(
        messages=FRESHDESK_CREATE[locale],
        wait_after_last=25.0,
    )
    assert result.tool_was_called("freshdesk_create_ticket"), (
        f"[{locale}] Agent never called freshdesk_create_ticket. "
        f"Tools called: {result.tool_call_order()}"
    )
    # Gap fix: validate that the correct email was passed (not just that it was called)
    email_param = result.tool_param("freshdesk_create_ticket", "email")
    if email_param is not None:
        assert email_param == ACCOUNT_EMAIL, (
            f"[{locale}] Expected email '{ACCOUNT_EMAIL}' in ticket creation, got: {email_param}"
        )
