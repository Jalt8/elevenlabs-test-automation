"""Tests for ConversationResult wrapper."""

import json
import pytest
from pathlib import Path

from sophia_tests.conversation import ConversationResult, ToolCall, ToolResult


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_raw_response(
    transcript: list[dict] | None = None,
    call_successful: str = "success",
    transcript_summary: str = "A helpful summary.",
) -> dict:
    """Build a minimal simulate_conversation response dict."""
    return {
        "simulated_conversation": transcript or [],
        "analysis": {
            "call_successful": call_successful,
            "transcript_summary": transcript_summary,
        },
    }


def _tool_call(
    tool_name: str = "freshdesk_list_tickets",
    params: dict | None = None,
    request_id: str = "req-1",
    tool_type: str = "mcp",
    tool_has_been_called: bool = False,
) -> dict:
    return {
        "type": tool_type,
        "request_id": request_id,
        "tool_name": tool_name,
        "params_as_json": json.dumps(params or {}),
        "tool_has_been_called": tool_has_been_called,
    }


def _tool_result(
    tool_name: str = "freshdesk_list_tickets",
    result_value: str = '{"success": true}',
    is_error: bool = False,
    request_id: str = "req-1",
    tool_type: str = "mcp",
    tool_has_been_called: bool = True,
    tool_latency_secs: float = 0.5,
) -> dict:
    return {
        "request_id": request_id,
        "tool_name": tool_name,
        "result_value": result_value,
        "is_error": is_error,
        "tool_has_been_called": tool_has_been_called,
        "tool_latency_secs": tool_latency_secs,
        "type": tool_type,
    }


SAMPLE_RESPONSE = _make_raw_response(
    transcript=[
        {
            "role": "agent",
            "message": "Hello! How can I help you today?",
            "tool_calls": [],
            "tool_results": [],
        },
        {
            "role": "user",
            "message": "Can you check my tickets?",
            "tool_calls": [],
            "tool_results": [],
        },
        {
            "role": "agent",
            "message": None,
            "tool_calls": [
                _tool_call(
                    "freshdesk_list_tickets",
                    {"email": "juvan@xgmi.com"},
                    request_id="req-1",
                ),
            ],
            "tool_results": [
                _tool_result("freshdesk_list_tickets", request_id="req-1"),
            ],
        },
        {
            "role": "agent",
            "message": "I found your tickets. You have 3 open tickets.",
            "tool_calls": [],
            "tool_results": [],
        },
        {
            "role": "agent",
            "message": None,
            "tool_calls": [
                _tool_call(
                    "freshdesk_get_ticket",
                    {"ticket_id": "42"},
                    request_id="req-2",
                ),
            ],
            "tool_results": [
                _tool_result("freshdesk_get_ticket", request_id="req-2"),
            ],
        },
        {
            "role": "agent",
            "message": "Ticket 42 is about your billing issue.",
            "tool_calls": [],
            "tool_results": [],
        },
    ],
    call_successful="success",
    transcript_summary="User asked about tickets, agent retrieved them.",
)


@pytest.fixture
def result():
    return ConversationResult(SAMPLE_RESPONSE)


@pytest.fixture
def empty_result():
    return ConversationResult(_make_raw_response())


# ---------------------------------------------------------------------------
# ToolCall dataclass
# ---------------------------------------------------------------------------

class TestToolCall:
    def test_from_raw_parses_fields(self):
        raw = _tool_call("my_tool", {"key": "value"}, request_id="r1")
        tc = ToolCall.from_raw(raw)
        assert tc.tool_name == "my_tool"
        assert tc.request_id == "r1"
        assert tc.tool_type == "mcp"
        assert tc.params == {"key": "value"}
        assert tc.tool_has_been_called is False

    def test_from_raw_parses_params_json(self):
        raw = _tool_call("x", {"nested": {"a": 1}})
        tc = ToolCall.from_raw(raw)
        assert tc.params == {"nested": {"a": 1}}

    def test_from_raw_empty_params(self):
        raw = _tool_call("x", {})
        tc = ToolCall.from_raw(raw)
        assert tc.params == {}

    def test_from_raw_invalid_json_raises(self):
        raw = _tool_call("x")
        raw["params_as_json"] = "not-valid-json"
        with pytest.raises(json.JSONDecodeError):
            ToolCall.from_raw(raw)


# ---------------------------------------------------------------------------
# ToolResult dataclass
# ---------------------------------------------------------------------------

class TestToolResult:
    def test_from_raw_parses_fields(self):
        raw = _tool_result("my_tool", '{"ok": true}', is_error=False)
        tr = ToolResult.from_raw(raw)
        assert tr.tool_name == "my_tool"
        assert tr.result_value == '{"ok": true}'
        assert tr.is_error is False
        assert tr.tool_has_been_called is True
        assert tr.tool_latency_secs == 0.5
        assert tr.tool_type == "mcp"

    def test_from_raw_error_result(self):
        raw = _tool_result("my_tool", "timeout", is_error=True)
        tr = ToolResult.from_raw(raw)
        assert tr.is_error is True


# ---------------------------------------------------------------------------
# ConversationResult — tool_calls()
# ---------------------------------------------------------------------------

class TestToolCalls:
    def test_all_tool_calls(self, result):
        calls = result.tool_calls()
        assert len(calls) == 2
        names = [c.tool_name for c in calls]
        assert "freshdesk_list_tickets" in names
        assert "freshdesk_get_ticket" in names

    def test_filter_by_name(self, result):
        calls = result.tool_calls("freshdesk_list_tickets")
        assert len(calls) == 1
        assert calls[0].tool_name == "freshdesk_list_tickets"

    def test_filter_nonexistent(self, result):
        assert result.tool_calls("nonexistent") == []

    def test_empty_transcript(self, empty_result):
        assert empty_result.tool_calls() == []


# ---------------------------------------------------------------------------
# ConversationResult — tool_results()
# ---------------------------------------------------------------------------

class TestToolResults:
    def test_all_tool_results(self, result):
        results = result.tool_results()
        assert len(results) == 2

    def test_filter_by_name(self, result):
        results = result.tool_results("freshdesk_get_ticket")
        assert len(results) == 1
        assert results[0].tool_name == "freshdesk_get_ticket"

    def test_filter_nonexistent(self, result):
        assert result.tool_results("nonexistent") == []

    def test_empty_transcript(self, empty_result):
        assert empty_result.tool_results() == []


# ---------------------------------------------------------------------------
# ConversationResult — tool_was_called()
# ---------------------------------------------------------------------------

class TestToolWasCalled:
    def test_returns_true(self, result):
        assert result.tool_was_called("freshdesk_list_tickets") is True

    def test_returns_false(self, result):
        assert result.tool_was_called("nonexistent") is False


# ---------------------------------------------------------------------------
# ConversationResult — tool_param()
# ---------------------------------------------------------------------------

class TestToolParam:
    def test_returns_param_value(self, result):
        assert result.tool_param("freshdesk_list_tickets", "email") == "juvan@xgmi.com"

    def test_returns_none_for_missing_param(self, result):
        assert result.tool_param("freshdesk_list_tickets", "nonexistent") is None

    def test_returns_none_for_missing_tool(self, result):
        assert result.tool_param("nonexistent", "email") is None


# ---------------------------------------------------------------------------
# ConversationResult — tool_succeeded()
# ---------------------------------------------------------------------------

class TestToolSucceeded:
    def test_returns_true_when_no_error(self, result):
        assert result.tool_succeeded("freshdesk_list_tickets") is True

    def test_returns_false_when_all_errors(self):
        response = _make_raw_response(transcript=[
            {
                "role": "agent",
                "message": None,
                "tool_calls": [_tool_call("bad_tool")],
                "tool_results": [
                    _tool_result("bad_tool", "error msg", is_error=True),
                ],
            },
        ])
        r = ConversationResult(response)
        assert r.tool_succeeded("bad_tool") is False

    def test_returns_false_when_tool_not_found(self, result):
        assert result.tool_succeeded("nonexistent") is False


# ---------------------------------------------------------------------------
# ConversationResult — tool_call_order()
# ---------------------------------------------------------------------------

class TestToolCallOrder:
    def test_returns_names_in_order(self, result):
        assert result.tool_call_order() == [
            "freshdesk_list_tickets",
            "freshdesk_get_ticket",
        ]

    def test_empty_transcript(self, empty_result):
        assert empty_result.tool_call_order() == []

    def test_multiple_calls_same_tool(self):
        response = _make_raw_response(transcript=[
            {
                "role": "agent",
                "message": None,
                "tool_calls": [_tool_call("a", request_id="r1")],
                "tool_results": [],
            },
            {
                "role": "agent",
                "message": None,
                "tool_calls": [_tool_call("b", request_id="r2")],
                "tool_results": [],
            },
            {
                "role": "agent",
                "message": None,
                "tool_calls": [_tool_call("a", request_id="r3")],
                "tool_results": [],
            },
        ])
        r = ConversationResult(response)
        assert r.tool_call_order() == ["a", "b", "a"]


# ---------------------------------------------------------------------------
# ConversationResult — agent_messages()
# ---------------------------------------------------------------------------

class TestAgentMessages:
    def test_returns_non_none_agent_messages(self, result):
        msgs = result.agent_messages()
        assert len(msgs) == 3
        assert "Hello! How can I help you today?" in msgs
        assert "I found your tickets. You have 3 open tickets." in msgs
        assert "Ticket 42 is about your billing issue." in msgs

    def test_excludes_user_messages(self, result):
        for msg in result.agent_messages():
            assert "Can you check my tickets?" not in msg

    def test_empty_transcript(self, empty_result):
        assert empty_result.agent_messages() == []


# ---------------------------------------------------------------------------
# ConversationResult — agent_said()
# ---------------------------------------------------------------------------

class TestAgentSaid:
    def test_case_insensitive_match(self, result):
        assert result.agent_said("HELLO") is True
        assert result.agent_said("hello") is True

    def test_substring_match(self, result):
        assert result.agent_said("3 open tickets") is True

    def test_no_match(self, result):
        assert result.agent_said("banana") is False

    def test_after_turn_filters(self, result):
        # Turn 0 is the "Hello!" agent message
        # Turn 3 is "I found your tickets..."
        assert result.agent_said("Hello", after_turn=0) is False
        assert result.agent_said("3 open tickets", after_turn=0) is True
        assert result.agent_said("3 open tickets", after_turn=2) is True
        assert result.agent_said("3 open tickets", after_turn=3) is False

    def test_empty_transcript(self, empty_result):
        assert empty_result.agent_said("anything") is False


# ---------------------------------------------------------------------------
# ConversationResult — turn_count()
# ---------------------------------------------------------------------------

class TestTurnCount:
    def test_returns_len_of_transcript(self, result):
        assert result.turn_count() == 6

    def test_empty_transcript(self, empty_result):
        assert empty_result.turn_count() == 0


# ---------------------------------------------------------------------------
# ConversationResult — call_successful()
# ---------------------------------------------------------------------------

class TestCallSuccessful:
    def test_returns_true_on_success(self, result):
        assert result.call_successful() is True

    def test_returns_false_on_failure(self):
        r = ConversationResult(_make_raw_response(call_successful="failure"))
        assert r.call_successful() is False

    def test_returns_false_on_other_value(self):
        r = ConversationResult(_make_raw_response(call_successful="unknown"))
        assert r.call_successful() is False


# ---------------------------------------------------------------------------
# ConversationResult — summary()
# ---------------------------------------------------------------------------

class TestSummary:
    def test_returns_summary(self, result):
        assert result.summary() == "User asked about tickets, agent retrieved them."


# ---------------------------------------------------------------------------
# ConversationResult — dump()
# ---------------------------------------------------------------------------

class TestDump:
    def test_dump_creates_file(self, result, tmp_path):
        out = tmp_path / "dump.txt"
        result.dump(out)
        assert out.exists()
        content = out.read_text()
        assert "Hello! How can I help you today?" in content
        assert "freshdesk_list_tickets" in content

    def test_dump_string_path(self, result, tmp_path):
        out = str(tmp_path / "dump2.txt")
        result.dump(out)
        assert Path(out).exists()

    def test_dump_contains_analysis(self, result, tmp_path):
        out = tmp_path / "dump.txt"
        result.dump(out)
        content = out.read_text()
        assert "success" in content.lower()
        assert "User asked about tickets" in content

    def test_dump_empty_conversation(self, empty_result, tmp_path):
        out = tmp_path / "dump.txt"
        empty_result.dump(out)
        assert out.exists()
        content = out.read_text()
        assert len(content) > 0  # should still produce output
