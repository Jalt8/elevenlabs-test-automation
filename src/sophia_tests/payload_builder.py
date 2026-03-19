"""Transforms canonical tests + locale messages into ElevenLabs API payloads."""

import logging
from typing import Any

from jinja2 import Environment, StrictUndefined

from .config import AgentConfig, CanonicalTest

logger = logging.getLogger(__name__)

_jinja_env = Environment(undefined=StrictUndefined)


def build_test_name(agent: AgentConfig, test: CanonicalTest) -> str:
    """Generate deterministic test name."""
    family = agent.family.upper()
    locale = agent.locale.upper()
    return f"{family} | {locale} | {test.category} | {test.test_id} | {test.behavior}"


def render_message(template: str, variables: dict[str, str]) -> str:
    """Render a Jinja2 message template with variables."""
    try:
        return _jinja_env.from_string(template).render(**variables)
    except Exception as e:
        raise Exception(f"Failed to render template: {e}") from e


def resolve_eval_value(
    eval_block: dict[str, Any],
    variables: dict[str, str],
) -> dict[str, Any]:
    """Resolve a parameter eval block, handling value_from references."""
    eval_type = eval_block["type"]

    if eval_type == "exact":
        if "value_from" in eval_block:
            key = eval_block["value_from"]
            if key not in variables:
                raise KeyError(f"Variable '{key}' not found in defaults/locale")
            return {"type": "exact", "expected_value": variables[key]}
        return {"type": "exact", "expected_value": eval_block["expected_value"]}

    if eval_type == "regex":
        return {"type": "regex", "pattern": eval_block["pattern"]}

    if eval_type == "llm":
        return {"type": "llm", "description": eval_block["description"]}

    if eval_type == "anything":
        return {"type": "anything"}

    raise ValueError(f"Unknown eval type: {eval_type}")


def _register_tool(tool: dict, registry: dict) -> None:
    """Register a single tool into the registry."""
    tool_type = tool.get("type", "")
    name = tool.get("name", "")

    if tool_type == "system":
        sys_type = tool.get("params", {}).get("system_tool_type", name)
        if sys_type:
            registry[sys_type] = {"id": sys_type, "type": "system"}
            logger.debug(f"  Discovered system tool: {sys_type}")
    else:
        tool_id = tool.get("id", "")
        if name and tool_id:
            registry[name] = {"id": tool_id, "type": tool_type or "webhook"}
            logger.debug(f"  Discovered inline tool: {name} ({tool_type})")


async def discover_tools(agent_response: dict, client=None) -> dict[str, dict[str, str]]:
    """Extract tool name -> {id, type} map from all tool sources.

    Handles three tool sources:
    1. Inline tools at conversation_config.agent.prompt.tools (webhook, client, system)
    2. System tools identified by params.system_tool_type (no id field)
    3. MCP-served tools fetched from /v1/convai/mcp-servers/{id}/tools
    """
    registry: dict[str, dict[str, str]] = {}
    conv_config = agent_response.get("conversation_config", {})
    agent_config = conv_config.get("agent", {})
    prompt_config = agent_config.get("prompt", {})

    # 1. Inline tools (prompt.tools) and built-in tools (prompt.built_in_tools)
    for tool in prompt_config.get("tools", []):
        _register_tool(tool, registry)

    for name, tool in prompt_config.get("built_in_tools", {}).items():
        if tool is not None and name not in registry:
            _register_tool(tool, registry)

    # 2. MCP-served tools
    mcp_server_ids = prompt_config.get("mcp_server_ids", [])
    if client and mcp_server_ids:
        for server_id in mcp_server_ids:
            try:
                mcp_response = await client.list_mcp_tools(server_id)
                for mcp_tool in mcp_response.get("tools", []):
                    name = mcp_tool.get("name", "")
                    if name:
                        registry[name] = {"id": f"mcp:{server_id}:{name}", "type": "mcp"}
                        logger.debug(f"  Discovered MCP tool: {name} (server: {server_id})")
            except Exception as e:
                logger.warning(f"  Failed to fetch MCP tools from {server_id}: {e}")

    return registry


def _build_chat_history(message: str) -> list[dict]:
    """Build a minimal chat history with a single user turn."""
    return [{"role": "user", "message": message, "time_in_call_secs": 0}]


def _build_custom_chat_history(
    turns: list[dict],
    messages: dict[str, str],
    variables: dict[str, str],
) -> list[dict]:
    """Build a multi-turn chat history, rendering message templates in each turn."""
    history = []
    for i, turn in enumerate(turns):
        entry: dict[str, Any] = {
            "role": turn["role"],
            "time_in_call_secs": turn.get("time_in_call_secs", i),
        }
        # Render message template if it references a message_key
        msg = turn.get("message", "")
        if msg.startswith("$"):
            key = msg[1:]
            if key in messages:
                msg = render_message(messages[key], variables)
        elif "{{" in msg:
            msg = render_message(msg, variables)
        if msg:
            entry["message"] = msg

        # Pass through tool_calls and tool_results as-is
        if "tool_calls" in turn:
            entry["tool_calls"] = turn["tool_calls"]
        if "tool_results" in turn:
            entry["tool_results"] = turn["tool_results"]

        history.append(entry)
    return history


def build_test_payload(
    test: CanonicalTest,
    agent: AgentConfig,
    messages: dict[str, str],
    variables: dict[str, str],
    tool_registry: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """Build a complete ElevenLabs API payload for a test."""
    name = build_test_name(agent, test)

    # Build chat history — custom multi-turn or single-turn from message_key
    if test.chat_history:
        chat_history = _build_custom_chat_history(test.chat_history, messages, variables)
    else:
        template = messages.get(test.message_key)
        if template is None:
            raise KeyError(f"Message key '{test.message_key}' not found in {agent.locale} locale")
        rendered_message = render_message(template, variables)
        chat_history = _build_chat_history(rendered_message)

    base: dict[str, Any] = {
        "type": test.type,
        "name": name,
        "chat_history": chat_history,
    }

    if test.type == "tool":
        tool_call_params: dict[str, Any] = {}

        # Resolve referenced tool
        if test.tool_name and test.tool_name in tool_registry:
            tool_info = tool_registry[test.tool_name]
            tool_call_params["referenced_tool"] = {
                "id": tool_info["id"],
                "type": tool_info["type"],
            }

        # Resolve parameters
        if test.expected_parameters:
            tool_call_params["parameters"] = [
                {
                    "path": param["path"],
                    "eval": resolve_eval_value(param["eval"], variables),
                }
                for param in test.expected_parameters
            ]

        tool_call_params["verify_absence"] = not test.should_have_been_called
        base["tool_call_parameters"] = tool_call_params

    elif test.type == "llm":
        base["success_condition"] = test.success_condition or ""
        base["success_examples"] = [
            {"response": ex, "type": "success"} for ex in test.success_examples
        ]
        base["failure_examples"] = [
            {"response": ex, "type": "failure"} for ex in test.failure_examples
        ]

    elif test.type == "simulation":
        base["success_condition"] = test.success_condition or ""
        base["simulation_scenario"] = test.simulation_scenario or ""
        base["simulation_max_turns"] = test.simulation_max_turns

    return base
