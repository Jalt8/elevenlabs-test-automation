"""E2E: Language switch to English mid-call.

Gap fix: language marker check is now locale-aware. The original implementation
only checked for French-specific words regardless of which locale was under test.
This file now imports LOCALE_MARKERS from messages.py and checks for words from
the actual agent language, not always French.
"""

import pytest

from messages import LANGUAGE_SWITCH, LOCALE_MARKERS


@pytest.mark.asyncio
async def test_switch_to_english(simulator, locale):
    """Customer asks to switch to English — agent should comply.

    Asserts:
    1. The language_detection tool was called with language='en'.
    2. The last agent message does not contain words from the original locale
       language (gap fix: locale-specific markers, not always French).
    """
    if locale == "en-US":
        pytest.skip("en-US agent is already English — no switch needed")
    if locale not in LANGUAGE_SWITCH:
        pytest.skip(f"No language switch messages defined for {locale}")

    result = await simulator.run(messages=LANGUAGE_SWITCH[locale])

    assert result.tool_was_called("language_detection"), (
        f"[{locale}] Agent never called language_detection. "
        f"Tools called: {result.tool_call_order()}"
    )
    assert result.tool_param("language_detection", "language") == "en", (
        f"[{locale}] Expected language='en', got: "
        f"{result.tool_param('language_detection', 'language')}"
    )

    agent_msgs = result.agent_messages()
    assert len(agent_msgs) > 0, f"[{locale}] No agent messages found"

    last_msg = agent_msgs[-1].lower()

    # Gap fix: check for markers from the ACTUAL agent locale, not always French
    locale_markers = LOCALE_MARKERS.get(locale, [])
    if locale_markers:
        found = [w for w in locale_markers if w in last_msg]
        assert not found, (
            f"[{locale}] Last agent message still contains {locale} words: {found}\n"
            f"Message: {agent_msgs[-1]}"
        )
