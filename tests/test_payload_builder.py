import pytest

from sophia_tests.config import AgentConfig, CanonicalTest
from sophia_tests.payload_builder import (
    build_test_name,
    build_test_payload,
    render_message,
    resolve_eval_value,
    discover_tools,
)


def test_build_test_name():
    agent = AgentConfig(
        family="SOPHIA", locale="fr-FR", agent_id="x",
        primary_language="fr",
    )
    test = CanonicalTest(
        test_id="TC04", type="tool", category="FRESHDESK",
        behavior="Exact email lookup", message_key="m",
    )
    name = build_test_name(agent, test)
    assert name == "SOPHIA | FR-FR | FRESHDESK | TC04 | Exact email lookup"


def test_build_test_name_lowercased_family():
    agent = AgentConfig(
        family="sophia", locale="fr-FR", agent_id="x",
        primary_language="fr",
    )
    test = CanonicalTest(
        test_id="TC01", type="simulation", category="LANG",
        behavior="Switch to English", message_key="m",
    )
    name = build_test_name(agent, test)
    assert name == "SOPHIA | FR-FR | LANG | TC01 | Switch to English"


def test_render_message():
    template = "Vérifiez pour {{ canonical_email }}"
    variables = {"canonical_email": "test@example.com"}
    result = render_message(template, variables)
    assert result == "Vérifiez pour test@example.com"


def test_render_message_missing_variable():
    template = "Check {{ missing_var }}"
    with pytest.raises(Exception, match="missing_var"):
        render_message(template, {})


def test_resolve_eval_value_literal():
    eval_block = {"type": "exact", "expected_value": "en"}
    result = resolve_eval_value(eval_block, {})
    assert result == {"type": "exact", "expected_value": "en"}


def test_resolve_eval_value_from():
    eval_block = {"type": "exact", "value_from": "canonical_email"}
    variables = {"canonical_email": "test@example.com"}
    result = resolve_eval_value(eval_block, variables)
    assert result == {"type": "exact", "expected_value": "test@example.com"}


def test_resolve_eval_value_from_missing():
    eval_block = {"type": "exact", "value_from": "missing_key"}
    with pytest.raises(KeyError, match="missing_key"):
        resolve_eval_value(eval_block, {})


def test_resolve_eval_regex():
    eval_block = {"type": "regex", "pattern": r"\w+@\w+\.\w+"}
    result = resolve_eval_value(eval_block, {})
    assert result == {"type": "regex", "pattern": r"\w+@\w+\.\w+"}


def test_resolve_eval_anything():
    eval_block = {"type": "anything"}
    result = resolve_eval_value(eval_block, {})
    assert result == {"type": "anything"}


@pytest.mark.asyncio
async def test_discover_tools_inline():
    """Inline webhook tools at prompt.tools are discovered."""
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [
                        {"name": "freshdesk_list_tickets", "id": "tool_1", "type": "webhook"},
                    ]
                }
            }
        }
    }
    registry = await discover_tools(agent_response)
    assert registry["freshdesk_list_tickets"] == {"id": "tool_1", "type": "webhook"}


@pytest.mark.asyncio
async def test_discover_tools_system():
    """System tools (no id) are discovered via params.system_tool_type."""
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [
                        {"type": "system", "name": "end_call", "params": {"system_tool_type": "end_call"}},
                        {"type": "system", "name": "language_detection", "params": {"system_tool_type": "language_detection"}},
                    ]
                }
            }
        }
    }
    registry = await discover_tools(agent_response)
    assert registry["end_call"] == {"id": "end_call", "type": "system"}
    assert registry["language_detection"] == {"id": "language_detection", "type": "system"}


@pytest.mark.asyncio
async def test_discover_tools_built_in():
    """Enabled built-in tools are discovered from prompt.built_in_tools dict."""
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [],
                    "built_in_tools": {
                        "end_call": {"type": "system", "name": "end_call", "params": {"system_tool_type": "end_call"}},
                        "skip_turn": None,  # disabled
                        "transfer_to_number": None,  # disabled
                    }
                }
            }
        }
    }
    registry = await discover_tools(agent_response)
    assert "end_call" in registry
    assert "skip_turn" not in registry
    assert "transfer_to_number" not in registry


def test_build_tool_test_payload():
    agent = AgentConfig(
        family="SOPHIA", locale="fr-FR", agent_id="agent_123",
        primary_language="fr",
    )
    test = CanonicalTest(
        test_id="TC04", type="tool", category="FRESHDESK",
        behavior="Exact email lookup",
        message_key="freshdesk_exact_email_lookup",
        tool_name="freshdesk_list_tickets",
        should_have_been_called=True,
        expected_parameters=[
            {"path": "email", "eval": {"type": "exact", "value_from": "canonical_email"}}
        ],
    )
    messages = {"freshdesk_exact_email_lookup": "Vérifiez pour {{ canonical_email }}"}
    variables = {"canonical_email": "test@example.com"}
    tool_registry = {"freshdesk_list_tickets": {"id": "tool_1", "type": "webhook"}}

    payload = build_test_payload(test, agent, messages, variables, tool_registry)

    assert payload["type"] == "tool"
    assert payload["name"] == "SOPHIA | FR-FR | FRESHDESK | TC04 | Exact email lookup"
    assert payload["chat_history"][0]["role"] == "user"
    assert payload["chat_history"][0]["message"] == "Vérifiez pour test@example.com"
    assert payload["tool_call_parameters"]["referenced_tool"]["id"] == "tool_1"
    assert payload["tool_call_parameters"]["parameters"][0]["path"] == "email"
    assert payload["tool_call_parameters"]["parameters"][0]["eval"]["expected_value"] == "test@example.com"


def test_build_llm_test_payload():
    agent = AgentConfig(
        family="SOPHIA", locale="fr-FR", agent_id="agent_123",
        primary_language="fr",
    )
    test = CanonicalTest(
        test_id="SC01", type="simulation", category="LANG",
        behavior="Next reply stays in English",
        message_key="switch_to_english",
        simulation_scenario="You asked to switch to English. Ask a follow-up in English.",
        simulation_max_turns=6,
        success_condition="Agent responds in English after the switch",
    )
    messages = {"switch_to_english": "Continuez en anglais"}
    variables = {}
    tool_registry = {}

    payload = build_test_payload(test, agent, messages, variables, tool_registry)

    assert payload["type"] == "simulation"
    assert payload["success_condition"] == "Agent responds in English after the switch"
    assert payload["simulation_max_turns"] == 6


def test_build_simulation_test_payload():
    agent = AgentConfig(
        family="SOPHIA", locale="fr-FR", agent_id="agent_123",
        primary_language="fr",
    )
    test = CanonicalTest(
        test_id="SIM01", type="simulation", category="SIM",
        behavior="No tickets found fallback",
        message_key="freshdesk_no_tickets_scenario",
        simulation_scenario="Customer has no tickets",
        simulation_max_turns=6,
        success_condition="Agent says no tickets found",
    )
    messages = {"freshdesk_no_tickets_scenario": "Vérifiez pour {{ no_account_email }}"}
    variables = {"no_account_email": "nope@example.com"}
    tool_registry = {}

    payload = build_test_payload(test, agent, messages, variables, tool_registry)

    assert payload["type"] == "simulation"
    assert payload["simulation_scenario"] == "Customer has no tickets"
    assert payload["simulation_max_turns"] == 6
    assert payload["success_condition"] == "Agent says no tickets found"
