import pytest
from pathlib import Path

from sophia_tests.config import (
    load_agents_config,
    load_tests_config,
    load_locale,
    resolve_variables,
    AgentConfig,
    CanonicalTest,
    LocaleConfig,
)


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def agents_yaml(tmp_path):
    p = tmp_path / "agents.yaml"
    p.write_text("""
agents:
  - family: SOPHIA
    locale: fr-FR
    agent_id: "agent_123"
    primary_language: fr
    switch_languages: [en]

defaults:
  canonical_email: "test@example.com"
  no_account_email: "nope@example.com"
  spoken_email_normalized: "nope@example.com"
""")
    return p


@pytest.fixture
def tests_yaml(tmp_path):
    p = tmp_path / "tests.yaml"
    p.write_text("""
tests:
  - test_id: TC01
    type: simulation
    category: LANG
    behavior: "Switch to English"
    message_key: switch_to_english
    simulation_scenario: "You asked to switch to English. After the agent acknowledges, ask a follow-up in English."
    simulation_max_turns: 4
    success_condition: "Agent responds in English after the switch request"
  - test_id: TC04
    type: tool
    category: FRESHDESK
    behavior: "Exact email lookup"
    tool_name: freshdesk_list_tickets
    should_have_been_called: true
    message_key: freshdesk_exact_email_lookup
    expected_parameters:
      - path: email
        eval:
          type: exact
          value_from: canonical_email
  - test_id: SC01
    type: simulation
    category: LANG
    behavior: "Next reply stays in English"
    message_key: switch_to_english
    simulation_scenario: "You asked to switch to English. Ask a follow-up in English."
    simulation_max_turns: 6
    success_condition: "Agent responds in English after the switch"
  - test_id: SIM01
    type: simulation
    category: SIM
    behavior: "No tickets found fallback"
    message_key: freshdesk_no_tickets_scenario
    simulation_scenario: "Customer has no tickets"
    simulation_max_turns: 6
    success_condition: "Agent says no tickets found"
""")
    return p


@pytest.fixture
def locale_yaml(tmp_path):
    d = tmp_path / "locales"
    d.mkdir()
    p = d / "fr-FR.yaml"
    p.write_text("""
locale: fr-FR
spoken_email: "test arrobase example point com"
messages:
  switch_to_english: "Continuez en anglais"
  freshdesk_exact_email_lookup: "Vérifiez mes tickets pour {{ canonical_email }}"
  next_reply_english_check: "Continuez en anglais"
  freshdesk_no_tickets_scenario: "Vérifiez pour {{ no_account_email }}"
""")
    return d


def test_load_agents_config(agents_yaml):
    config = load_agents_config(agents_yaml)
    assert len(config.agents) == 1
    agent = config.agents[0]
    assert agent.family == "SOPHIA"
    assert agent.locale == "fr-FR"
    assert agent.agent_id == "agent_123"
    assert config.defaults["canonical_email"] == "test@example.com"


def test_load_tests_config(tests_yaml):
    tests = load_tests_config(tests_yaml)
    assert len(tests) == 4
    assert tests[0].test_id == "TC01"
    assert tests[0].type == "simulation"
    assert tests[1].expected_parameters[0]["eval"]["value_from"] == "canonical_email"
    assert tests[2].type == "simulation"
    assert tests[3].type == "simulation"


def test_load_locale(locale_yaml):
    locale = load_locale(locale_yaml, "fr-FR")
    assert locale.locale == "fr-FR"
    assert locale.spoken_email == "test arrobase example point com"
    assert "switch_to_english" in locale.messages


def test_load_locale_missing_raises(locale_yaml):
    with pytest.raises(FileNotFoundError, match="en-GB"):
        load_locale(locale_yaml, "en-GB")


def test_resolve_variables():
    defaults = {"canonical_email": "test@example.com"}
    locale_vars = {"spoken_email": "test arrobase example point com"}
    agent_overrides = {}
    result = resolve_variables(defaults, locale_vars, agent_overrides)
    assert result["canonical_email"] == "test@example.com"
    assert result["spoken_email"] == "test arrobase example point com"


def test_resolve_variables_agent_override_wins():
    defaults = {"canonical_email": "default@example.com"}
    locale_vars = {}
    agent_overrides = {"canonical_email": "override@example.com"}
    result = resolve_variables(defaults, locale_vars, agent_overrides)
    assert result["canonical_email"] == "override@example.com"


def test_eval_mutual_exclusivity(tests_yaml, tmp_path):
    """Both expected_value and value_from should raise."""
    p = tmp_path / "bad_tests.yaml"
    p.write_text("""
tests:
  - test_id: BAD
    type: tool
    category: TEST
    behavior: "Bad test"
    tool_name: some_tool
    should_have_been_called: true
    message_key: some_key
    expected_parameters:
      - path: email
        eval:
          type: exact
          expected_value: "literal"
          value_from: canonical_email
""")
    with pytest.raises(ValueError, match="mutually exclusive"):
        load_tests_config(p)
