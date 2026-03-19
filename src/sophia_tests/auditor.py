"""Agent tool auditor — validates that agents have the correct tools configured."""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


# --- Data models ---


@dataclass
class ExpectedTool:
    name: str
    type: str  # system, mcp, webhook
    required: bool = True
    mcp_server: str | None = None
    description_contains: str | None = None
    expected_params: list[str] = field(default_factory=list)


@dataclass
class ActualTool:
    name: str
    type: str
    source: str  # "built_in" or MCP server ID
    description: str = ""
    input_params: list[str] = field(default_factory=list)


@dataclass
class ToolFinding:
    tool_name: str
    status: str  # present, missing, unexpected
    severity: str  # critical, warning, info
    issues: list[str] = field(default_factory=list)
    expected: ExpectedTool | None = None
    actual: ActualTool | None = None


@dataclass
class AgentAuditResult:
    agent_key: str
    agent_id: str
    passed: bool
    findings: list[ToolFinding]
    total_expected: int
    total_present: int
    total_missing: int
    total_with_issues: int


# --- Config loading ---


def load_audit_config(path: Path) -> dict:
    """Load tool-audit.yaml."""
    if not path.exists():
        return {"expected_tools": [], "locale_overrides": {}}
    with open(path) as f:
        raw = yaml.safe_load(f) or {}
    return raw


def save_audit_config(path: Path, config: dict) -> None:
    """Save tool-audit.yaml."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False, allow_unicode=True)


def parse_expected_tools(config: dict, locale: str | None = None) -> list[ExpectedTool]:
    """Parse expected tools from config, applying locale overrides."""
    tools = []
    for entry in config.get("expected_tools", []):
        tools.append(
            ExpectedTool(
                name=entry["name"],
                type=entry.get("type", "mcp"),
                required=entry.get("required", True),
                mcp_server=entry.get("mcp_server"),
                description_contains=entry.get("description_contains"),
                expected_params=entry.get("expected_params", []),
            )
        )

    if locale:
        overrides = config.get("locale_overrides", {}).get(locale, {})
        exclude = set(overrides.get("exclude", []))
        tools = [t for t in tools if t.name not in exclude]

        for entry in overrides.get("extra", []):
            tools.append(
                ExpectedTool(
                    name=entry["name"],
                    type=entry.get("type", "mcp"),
                    required=entry.get("required", True),
                    mcp_server=entry.get("mcp_server"),
                    description_contains=entry.get("description_contains"),
                    expected_params=entry.get("expected_params", []),
                )
            )

    return tools


# --- Detailed tool discovery ---


async def discover_tools_detailed(agent_response: dict, client=None) -> dict[str, ActualTool]:
    """Discover all tools with full detail for auditing."""
    registry: dict[str, ActualTool] = {}
    conv_config = agent_response.get("conversation_config", {})
    agent_config = conv_config.get("agent", {})
    prompt_config = agent_config.get("prompt", {})

    # 1. Inline tools (prompt.tools)
    for tool in prompt_config.get("tools", []):
        _register_actual_tool(tool, "built_in", registry)

    # 2. Built-in tools dict
    for name, tool in prompt_config.get("built_in_tools", {}).items():
        if tool is not None and name not in registry:
            _register_actual_tool(tool, "built_in", registry)

    # 3. MCP-served tools
    mcp_server_ids = prompt_config.get("mcp_server_ids", [])
    if client and mcp_server_ids:
        for server_id in mcp_server_ids:
            try:
                mcp_response = await client.list_mcp_tools(server_id)
                for mcp_tool in mcp_response.get("tools", []):
                    name = mcp_tool.get("name", "")
                    if name and name not in registry:
                        input_params = _extract_params(mcp_tool.get("inputSchema", {}))
                        registry[name] = ActualTool(
                            name=name,
                            type="mcp",
                            source=server_id,
                            description=mcp_tool.get("description", ""),
                            input_params=input_params,
                        )
            except Exception as e:
                logger.warning(f"Failed to fetch MCP tools from {server_id}: {e}")

    return registry


def _register_actual_tool(tool: dict, source: str, registry: dict[str, ActualTool]) -> None:
    """Register a single tool from the agent config."""
    tool_type = tool.get("type", "")
    name = tool.get("name", "")

    if tool_type == "system":
        sys_type = tool.get("params", {}).get("system_tool_type", name)
        if sys_type:
            registry[sys_type] = ActualTool(
                name=sys_type,
                type="system",
                source=source,
                description=tool.get("description", ""),
            )
    elif name:
        registry[name] = ActualTool(
            name=name,
            type=tool_type or "webhook",
            source=source,
            description=tool.get("description", ""),
        )


def _extract_params(schema: dict) -> list[str]:
    """Extract parameter names from a JSON Schema inputSchema."""
    if not schema:
        return []
    props = schema.get("properties", {})
    return list(props.keys())


# --- Audit logic ---


async def audit_agent(
    agent_key: str,
    agent_id: str,
    locale: str,
    audit_config: dict,
    client: Any,
) -> AgentAuditResult:
    """Run a full tool audit for a single agent.

    Gap fix: expected_params check is fully implemented (was a stub in the
    backend service). Parameters are extracted from MCP inputSchema and compared
    against expected_params in the audit config.
    """
    expected_tools = parse_expected_tools(audit_config, locale)
    agent_response = await client.get_agent(agent_id)
    actual_tools = await discover_tools_detailed(agent_response, client=client)

    findings: list[ToolFinding] = []

    for expected in expected_tools:
        actual = actual_tools.get(expected.name)

        if actual is None:
            findings.append(
                ToolFinding(
                    tool_name=expected.name,
                    status="missing",
                    severity="critical" if expected.required else "warning",
                    issues=[f"Expected {expected.type} tool not found on agent"],
                    expected=expected,
                )
            )
            continue

        issues: list[str] = []

        # Type mismatch
        if expected.type and actual.type != expected.type:
            issues.append(f"Type mismatch: expected '{expected.type}', got '{actual.type}'")

        # MCP server mismatch
        if expected.mcp_server and actual.source != expected.mcp_server:
            issues.append(
                f"Source mismatch: expected MCP server '{expected.mcp_server}', "
                f"got '{actual.source}'"
            )

        # Description check
        if expected.description_contains:
            if expected.description_contains.lower() not in actual.description.lower():
                issues.append(
                    f"Description missing expected text: '{expected.description_contains}'. "
                    f"Actual: '{actual.description[:100]}'"
                )

        # Parameter check (gap fix: fully implemented, not a stub)
        for param in expected.expected_params:
            if param not in actual.input_params:
                issues.append(f"Missing expected parameter: '{param}'")

        severity = "info"
        if issues:
            severity = "warning"

        findings.append(
            ToolFinding(
                tool_name=expected.name,
                status="present",
                severity=severity,
                issues=issues,
                expected=expected,
                actual=actual,
            )
        )

    total_missing = sum(1 for f in findings if f.status == "missing")
    total_with_issues = sum(1 for f in findings if f.issues)
    total_present = sum(1 for f in findings if f.status == "present")
    critical_failures = sum(
        1 for f in findings if f.status == "missing" and f.severity == "critical"
    )
    has_critical_issues = critical_failures > 0

    return AgentAuditResult(
        agent_key=agent_key,
        agent_id=agent_id,
        passed=not has_critical_issues and total_with_issues == 0,
        findings=findings,
        total_expected=len(expected_tools),
        total_present=total_present,
        total_missing=total_missing,
        total_with_issues=total_with_issues,
    )
