"""Config loader for agents, tests, and locale YAML files."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AgentConfig:
    family: str
    locale: str
    agent_id: str
    primary_language: str
    switch_languages: list[str] = field(default_factory=list)
    overrides: dict[str, str] = field(default_factory=dict)


@dataclass
class AgentsFile:
    agents: list[AgentConfig]
    defaults: dict[str, str]


@dataclass
class CanonicalTest:
    test_id: str
    type: str  # "tool", "llm", "simulation"
    category: str
    behavior: str
    message_key: str
    # tool-specific
    tool_name: str | None = None
    should_have_been_called: bool = True
    expected_parameters: list[dict[str, Any]] = field(default_factory=list)
    # llm-specific
    success_condition: str | None = None
    success_examples: list[str] = field(default_factory=list)
    failure_examples: list[str] = field(default_factory=list)
    # multi-turn chat history (overrides message_key for single-turn)
    chat_history: list[dict[str, Any]] | None = None
    # simulation-specific
    simulation_scenario: str | None = None
    simulation_max_turns: int = 5


@dataclass
class LocaleConfig:
    locale: str
    spoken_email: str = ""
    messages: dict[str, str] = field(default_factory=dict)


def load_agents_config(path: Path) -> AgentsFile:
    """Load and validate agents.yaml."""
    with open(path) as f:
        raw = yaml.safe_load(f)

    agents = []
    for entry in raw.get("agents", []):
        agents.append(
            AgentConfig(
                family=entry["family"],
                locale=entry["locale"],
                agent_id=entry["agent_id"],
                primary_language=entry["primary_language"],
                switch_languages=entry.get("switch_languages", []),
                overrides=entry.get("overrides", {}),
            )
        )

    return AgentsFile(
        agents=agents,
        defaults=raw.get("defaults", {}),
    )


def _validate_eval_block(eval_block: dict, test_id: str, path: str) -> None:
    """Validate that expected_value and value_from are mutually exclusive."""
    if "expected_value" in eval_block and "value_from" in eval_block:
        raise ValueError(
            f"Test {test_id}, parameter '{path}': "
            f"'expected_value' and 'value_from' are mutually exclusive"
        )


def load_tests_config(path: Path) -> list[CanonicalTest]:
    """Load and validate tests.yaml."""
    with open(path) as f:
        raw = yaml.safe_load(f)

    tests = []
    for entry in raw.get("tests", []):
        # Validate eval blocks
        for param in entry.get("expected_parameters", []):
            _validate_eval_block(
                param.get("eval", {}),
                entry["test_id"],
                param.get("path", ""),
            )

        tests.append(
            CanonicalTest(
                test_id=entry["test_id"],
                type=entry["type"],
                category=entry["category"],
                behavior=entry["behavior"],
                message_key=entry["message_key"],
                tool_name=entry.get("tool_name"),
                should_have_been_called=entry.get("should_have_been_called", True),
                expected_parameters=entry.get("expected_parameters", []),
                chat_history=entry.get("chat_history"),
                success_condition=entry.get("success_condition"),
                success_examples=entry.get("success_examples", []),
                failure_examples=entry.get("failure_examples", []),
                simulation_scenario=entry.get("simulation_scenario"),
                simulation_max_turns=entry.get("simulation_max_turns", 5),
            )
        )

    return tests


def load_locale(locales_dir: Path, locale: str) -> LocaleConfig:
    """Load a locale YAML file."""
    path = locales_dir / f"{locale}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Locale file not found: {locale} (expected {path})")

    with open(path) as f:
        raw = yaml.safe_load(f)

    return LocaleConfig(
        locale=raw.get("locale", locale),
        spoken_email=raw.get("spoken_email", ""),
        messages=raw.get("messages", {}),
    )


def resolve_variables(
    defaults: dict[str, str],
    locale_vars: dict[str, str],
    agent_overrides: dict[str, str],
) -> dict[str, str]:
    """Merge variables with precedence: agent_overrides > locale_vars > defaults."""
    merged: dict[str, str] = {}
    merged.update(defaults)
    merged.update(locale_vars)
    merged.update(agent_overrides)
    return merged
