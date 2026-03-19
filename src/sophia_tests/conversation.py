"""ConversationResult wrapper for simulate_conversation API responses."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ToolCall:
    """A single tool call extracted from a conversation turn."""

    tool_name: str
    request_id: str
    tool_type: str
    params: dict[str, Any]
    tool_has_been_called: bool

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> ToolCall:
        """Parse a raw tool_call dict from the API response."""
        return cls(
            tool_name=raw["tool_name"],
            request_id=raw["request_id"],
            tool_type=raw["type"],
            params=json.loads(raw["params_as_json"]),
            tool_has_been_called=raw["tool_has_been_called"],
        )


@dataclass(frozen=True)
class ToolResult:
    """A single tool result extracted from a conversation turn."""

    tool_name: str
    request_id: str
    result_value: str
    is_error: bool
    tool_has_been_called: bool
    tool_latency_secs: float
    tool_type: str

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> ToolResult:
        """Parse a raw tool_result dict from the API response."""
        return cls(
            tool_name=raw["tool_name"],
            request_id=raw["request_id"],
            result_value=raw.get("result_value", ""),
            is_error=raw.get("is_error", False),
            tool_has_been_called=raw.get("tool_has_been_called", False),
            tool_latency_secs=raw.get("tool_latency_secs", 0.0),
            tool_type=raw.get("type", ""),
        )


class ConversationResult:
    """High-level wrapper around a simulate_conversation API response.

    Provides convenience methods for querying tool calls, agent messages,
    and overall conversation analysis in test assertions.
    """

    def __init__(self, raw: dict[str, Any]) -> None:
        self._raw = raw
        # Support both simulate_conversation and run_tests response formats
        self._transcript: list[dict[str, Any]] = (
            raw.get("simulated_conversation") or raw.get("agent_responses") or []
        )
        self._analysis: dict[str, Any] = raw.get("analysis") or {}

    @property
    def transcript(self) -> list[dict[str, Any]]:
        """Raw transcript turns for direct access."""
        return self._transcript

    # -- Tool queries -------------------------------------------------------

    @staticmethod
    def _tool_name_matches(actual: str, query: str) -> bool:
        """Check if *actual* tool name matches *query*.

        Supports exact match and suffix match so that short names like
        ``freshdesk_list_tickets`` match MCP-prefixed names like
        ``XGMISophiaProductionToolHub_freshdesk_list_tickets``.
        """
        return actual == query or actual.endswith(f"_{query}")

    def tool_calls(self, tool_name: str | None = None) -> list[ToolCall]:
        """Return all tool calls, optionally filtered by tool name."""
        calls: list[ToolCall] = []
        for turn in self._transcript:
            for raw_call in turn.get("tool_calls", []):
                tc = ToolCall.from_raw(raw_call)
                if tool_name is None or self._tool_name_matches(tc.tool_name, tool_name):
                    calls.append(tc)
        return calls

    def tool_results(self, tool_name: str | None = None) -> list[ToolResult]:
        """Return all tool results, optionally filtered by tool name."""
        results: list[ToolResult] = []
        for turn in self._transcript:
            for raw_result in turn.get("tool_results", []):
                tr = ToolResult.from_raw(raw_result)
                if tool_name is None or self._tool_name_matches(tr.tool_name, tool_name):
                    results.append(tr)
        return results

    def tool_was_called(self, tool_name: str) -> bool:
        """Return True if at least one tool call exists for the given name."""
        return len(self.tool_calls(tool_name)) > 0

    def tool_param(self, tool_name: str, param: str) -> Any | None:
        """Return the param value from the first call to *tool_name*, or None."""
        calls = self.tool_calls(tool_name)
        if not calls:
            return None
        return calls[0].params.get(param)

    def tool_succeeded(self, tool_name: str) -> bool:
        """Return True if any non-error result exists for *tool_name*."""
        results = self.tool_results(tool_name)
        return any(not r.is_error for r in results)

    def tool_call_order(self) -> list[str]:
        """Return tool names in the order they were called."""
        order: list[str] = []
        for turn in self._transcript:
            for raw_call in turn.get("tool_calls", []):
                order.append(raw_call["tool_name"])
        return order

    # -- Transcript queries -------------------------------------------------

    def agent_messages(self) -> list[str]:
        """Return all non-None agent messages in order."""
        return [
            turn["message"]
            for turn in self._transcript
            if turn.get("role") == "agent" and turn.get("message") is not None
        ]

    def agent_said(self, substring: str, *, after_turn: int | None = None) -> bool:
        """Check if any agent message contains *substring* (case-insensitive).

        If *after_turn* is given, only messages strictly after that turn index
        are considered.
        """
        needle = substring.lower()
        for i, turn in enumerate(self._transcript):
            if after_turn is not None and i <= after_turn:
                continue
            if turn.get("role") == "agent" and turn.get("message") is not None:
                if needle in turn["message"].lower():
                    return True
        return False

    def turn_count(self) -> int:
        """Return the number of turns in the transcript."""
        return len(self._transcript)

    # -- Analysis queries ---------------------------------------------------

    def call_successful(self) -> bool:
        """Return True if analysis.call_successful == 'success'."""
        return self._analysis.get("call_successful") == "success"

    def summary(self) -> str:
        """Return the transcript summary from analysis."""
        return self._analysis.get("transcript_summary", "")

    # -- Dump ---------------------------------------------------------------

    def dump(self, path: str | Path) -> None:
        """Write a human-readable conversation dump to *path*."""
        path = Path(path)
        lines: list[str] = []

        lines.append("=" * 60)
        lines.append("CONVERSATION DUMP")
        lines.append("=" * 60)
        lines.append("")

        for i, turn in enumerate(self._transcript):
            role = turn.get("role", "unknown").upper()
            message = turn.get("message")
            lines.append(f"--- Turn {i} [{role}] ---")

            if message is not None:
                lines.append(message)
            else:
                lines.append("(no message)")

            for tc in turn.get("tool_calls", []):
                lines.append(f"  [TOOL CALL] {tc['tool_name']} params={tc['params_as_json']}")

            for tr in turn.get("tool_results", []):
                error_tag = " ERROR" if tr.get("is_error") else ""
                lines.append(
                    f"  [TOOL RESULT{error_tag}] {tr['tool_name']} "
                    f"latency={tr.get('tool_latency_secs', '?')}s "
                    f"value={tr['result_value']}"
                )

            lines.append("")

        lines.append("=" * 60)
        lines.append("ANALYSIS")
        lines.append("=" * 60)
        lines.append(f"Call successful: {self._analysis.get('call_successful', 'N/A')}")
        lines.append(f"Summary: {self._analysis.get('transcript_summary', 'N/A')}")
        lines.append("")

        path.write_text("\n".join(lines))
