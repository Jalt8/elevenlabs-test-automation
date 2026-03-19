import pytest

from sophia_tests.auditor import (
    parse_expected_tools,
    discover_tools_detailed,
    audit_agent,
    ExpectedTool,
)


def test_parse_expected_tools_basic():
    config = {
        "expected_tools": [
            {"name": "end_call", "type": "system", "required": True},
            {"name": "freshdesk_list_tickets", "type": "mcp", "required": True, "mcp_server": "abc123"},
        ],
        "locale_overrides": {},
    }
    tools = parse_expected_tools(config)
    assert len(tools) == 2
    assert tools[0].name == "end_call"
    assert tools[0].type == "system"
    assert tools[1].mcp_server == "abc123"


def test_parse_expected_tools_locale_exclude():
    config = {
        "expected_tools": [
            {"name": "end_call", "type": "system"},
            {"name": "skip_turn", "type": "system"},
        ],
        "locale_overrides": {
            "de-DE": {"exclude": ["skip_turn"], "extra": []},
        },
    }
    tools = parse_expected_tools(config, locale="de-DE")
    assert len(tools) == 1
    assert tools[0].name == "end_call"


def test_parse_expected_tools_locale_extra():
    config = {
        "expected_tools": [
            {"name": "end_call", "type": "system"},
        ],
        "locale_overrides": {
            "fr-FR": {
                "exclude": [],
                "extra": [
                    {"name": "special_fr_tool", "type": "mcp", "required": True},
                ],
            },
        },
    }
    tools = parse_expected_tools(config, locale="fr-FR")
    assert len(tools) == 2
    assert tools[1].name == "special_fr_tool"


@pytest.mark.asyncio
async def test_discover_tools_detailed_system():
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [
                        {
                            "type": "system",
                            "name": "end_call",
                            "description": "Ends the call",
                            "params": {"system_tool_type": "end_call"},
                        },
                    ],
                    "built_in_tools": {
                        "end_call": {
                            "type": "system",
                            "name": "end_call",
                            "description": "Ends the call",
                            "params": {"system_tool_type": "end_call"},
                        },
                        "skip_turn": None,
                    },
                }
            }
        }
    }
    tools = await discover_tools_detailed(agent_response)
    assert "end_call" in tools
    assert tools["end_call"].type == "system"
    assert tools["end_call"].description == "Ends the call"
    assert "skip_turn" not in tools


@pytest.mark.asyncio
async def test_audit_agent_missing_tool():
    config = {
        "expected_tools": [
            {"name": "end_call", "type": "system", "required": True},
            {"name": "missing_tool", "type": "mcp", "required": True},
        ],
    }
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [
                        {
                            "type": "system",
                            "name": "end_call",
                            "description": "",
                            "params": {"system_tool_type": "end_call"},
                        },
                    ],
                }
            }
        }
    }

    class MockClient:
        async def get_agent(self, agent_id):
            return agent_response
        async def list_mcp_tools(self, server_id):
            return {"tools": []}

    result = await audit_agent("TEST:en", "agent_x", "en", config, MockClient())
    assert not result.passed
    assert result.total_missing == 1
    assert result.total_present == 1

    missing = [f for f in result.findings if f.status == "missing"]
    assert len(missing) == 1
    assert missing[0].tool_name == "missing_tool"


@pytest.mark.asyncio
async def test_audit_agent_description_mismatch():
    config = {
        "expected_tools": [
            {
                "name": "language_detection",
                "type": "system",
                "required": True,
                "description_contains": "switch to english",
            },
        ],
    }
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [
                        {
                            "type": "system",
                            "name": "language_detection",
                            "description": "Detects language only",
                            "params": {"system_tool_type": "language_detection"},
                        },
                    ],
                }
            }
        }
    }

    class MockClient:
        async def get_agent(self, agent_id):
            return agent_response
        async def list_mcp_tools(self, server_id):
            return {"tools": []}

    result = await audit_agent("TEST:en", "agent_x", "en", config, MockClient())
    assert not result.passed
    assert result.total_with_issues == 1
    issues_finding = [f for f in result.findings if f.issues]
    assert "Description missing expected text" in issues_finding[0].issues[0]


@pytest.mark.asyncio
async def test_audit_agent_all_pass():
    config = {
        "expected_tools": [
            {"name": "end_call", "type": "system", "required": True},
        ],
    }
    agent_response = {
        "conversation_config": {
            "agent": {
                "prompt": {
                    "tools": [
                        {
                            "type": "system",
                            "name": "end_call",
                            "description": "",
                            "params": {"system_tool_type": "end_call"},
                        },
                    ],
                }
            }
        }
    }

    class MockClient:
        async def get_agent(self, agent_id):
            return agent_response
        async def list_mcp_tools(self, server_id):
            return {"tools": []}

    result = await audit_agent("TEST:en", "agent_x", "en", config, MockClient())
    assert result.passed
    assert result.total_present == 1
    assert result.total_missing == 0
