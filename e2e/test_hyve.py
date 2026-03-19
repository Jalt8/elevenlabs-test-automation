"""E2E: Hyve account/subscription lookup."""

import pytest

from messages import HYVE_LOOKUP, ACCOUNT_EMAIL


@pytest.mark.asyncio
async def test_subscription_lookup(simulator, locale):
    """Customer asks about subscription — agent should call hyve_get_customer_info."""
    result = await simulator.run(messages=HYVE_LOOKUP[locale])
    assert result.tool_was_called("hyve_get_customer_info"), (
        f"[{locale}] Agent never called hyve_get_customer_info. "
        f"Tools called: {result.tool_call_order()}"
    )
    assert result.tool_param("hyve_get_customer_info", "email") == ACCOUNT_EMAIL, (
        f"[{locale}] Expected email '{ACCOUNT_EMAIL}', got: "
        f"{result.tool_param('hyve_get_customer_info', 'email')}"
    )
