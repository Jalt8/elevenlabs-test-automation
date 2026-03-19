"""Click CLI entrypoint for sophia-tests."""

import asyncio
import logging
import os
import sys
from pathlib import Path

import click
from dotenv import load_dotenv

load_dotenv()

# Project root — find config/ relative to this
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _get_config_dir() -> Path:
    return PROJECT_ROOT / "config"


def _get_state_path() -> Path:
    return PROJECT_ROOT / "state" / ".elevenlabs-test-state.json"


def _get_output_dir() -> Path:
    return PROJECT_ROOT / "output"


def _setup_logging(verbose: bool = False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[logging.StreamHandler()],
    )


def _get_api_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not key:
        click.echo("Error: ELEVENLABS_API_KEY not set. Check .env or environment.", err=True)
        sys.exit(1)
    return key


def _get_base_url() -> str:
    return os.environ.get("ELEVENLABS_BASE_URL", "https://api.eu.residency.elevenlabs.io")


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging")
def main(verbose: bool):
    """Sophia Tests — ElevenLabs multilingual test automation."""
    _setup_logging(verbose)


@main.command()
@click.option("--agent", "locale", help="Agent locale (e.g., fr-FR)")
@click.option("--all", "sync_all", is_flag=True, help="Sync all agents")
@click.option("--dry-run", is_flag=True, help="Show actions without executing")
@click.option("--delete-orphans", is_flag=True, help="Delete remote tests not in local manifest")
def sync(locale: str | None, sync_all: bool, dry_run: bool, delete_orphans: bool):
    """Sync tests from manifest to ElevenLabs.

    Use --delete-orphans to remove remote tests that no longer exist in the
    local tests.yaml manifest (gap fix: orphan cleanup support).
    """
    asyncio.run(_sync(locale, sync_all, dry_run, delete_orphans))


async def _sync(
    locale: str | None,
    sync_all: bool,
    dry_run: bool,
    delete_orphans: bool,
):
    from .client import ElevenLabsTestClient
    from .config import load_agents_config, load_tests_config, load_locale, resolve_variables
    from .payload_builder import build_test_payload, discover_tools
    from .sync import load_state, save_state, plan_sync_actions, execute_sync

    config_dir = _get_config_dir()
    agents_config = load_agents_config(config_dir / "agents.yaml")
    tests = load_tests_config(config_dir / "tests.yaml")
    state = load_state(_get_state_path())

    agents_to_sync = agents_config.agents
    if locale and not sync_all:
        agents_to_sync = [a for a in agents_to_sync if a.locale == locale]
        if not agents_to_sync:
            click.echo(f"No agent found for locale: {locale}")
            return

    client = ElevenLabsTestClient(_get_api_key(), _get_base_url())

    try:
        for agent in agents_to_sync:
            agent_key = f"{agent.family.upper()}:{agent.locale}"
            click.echo(f"\nSyncing {agent_key} ({agent.agent_id})")

            locale_config = load_locale(config_dir / "locales", agent.locale)
            locale_vars = {"spoken_email": locale_config.spoken_email}
            variables = resolve_variables(agents_config.defaults, locale_vars, agent.overrides)

            agent_response = await client.get_agent(agent.agent_id)
            tool_registry = await discover_tools(agent_response, client=client)
            tool_names = list(tool_registry.keys())
            click.echo(f"  Discovered {len(tool_names)} tools: {', '.join(tool_names)}")

            payloads = {}
            for test in tests:
                if test.type == "tool" and test.tool_name and test.tool_name not in tool_registry:
                    click.echo(
                        f"  WARNING: Tool '{test.tool_name}' not found, skipping {test.test_id}"
                    )
                    continue
                try:
                    payload = build_test_payload(
                        test, agent, locale_config.messages, variables, tool_registry
                    )
                    payloads[test.test_id] = payload
                except KeyError as e:
                    click.echo(f"  ERROR: {e}, skipping {test.test_id}")
                    continue

            # Fetch remote tests filtered by family name prefix for orphan detection
            remote_tests = []
            family_prefix = f"{agent.family.upper()} | {agent.locale.upper()}"
            try:
                remote_response = await client.list_tests(search=agent.family.upper())
                remote_tests = remote_response.get("tests", [])
            except Exception:
                pass

            agent_state = state.get("agents", {}).get(agent_key, {"tests": {}})
            actions = plan_sync_actions(
                payloads, agent_state, remote_tests, family_prefix=family_prefix
            )

            if dry_run:
                for action in actions:
                    if action.action == "orphan":
                        name = action.payload.get("name", action.remote_id)
                        click.echo(f"  ORPHAN: {name} (dry-run, would delete if --delete-orphans)")
                    else:
                        behavior = (
                            action.payload.get("name", "").split(" | ")[-1]
                            if " | " in action.payload.get("name", "")
                            else action.test_id
                        )
                        click.echo(
                            f"  {action.test_id} | {behavior} -> {action.action.upper()} (dry-run)"
                        )
            else:
                for action in actions:
                    if action.action != "orphan":
                        behavior = (
                            action.payload.get("name", "").split(" | ")[-1]
                            if " | " in action.payload.get("name", "")
                            else action.test_id
                        )
                        click.echo(f"  {action.test_id} | {behavior}", nl=False)

                counts = await execute_sync(
                    actions, client, agent_key, state, delete_orphans=delete_orphans
                )
                save_state(_get_state_path(), state)

                summary = (
                    f"  Summary: {counts['created']} created, "
                    f"{counts['updated']} updated, "
                    f"{counts['unchanged']} unchanged"
                )
                if counts["orphans"]:
                    summary += f", {counts['orphans']} orphans"
                    if counts["deleted_orphans"]:
                        summary += f" ({counts['deleted_orphans']} deleted)"
                click.echo(f"\n{summary}")
    finally:
        await client.close()


@main.command()
@click.option("--agent", "locale", help="Agent locale")
@click.option("--all", "run_all", is_flag=True, help="Run all agents")
@click.option("--tests", "test_ids_str", help="Comma-separated test IDs")
@click.option(
    "--type",
    "type_filter",
    type=click.Choice(["tool", "llm", "simulation"]),
    help="Filter by test type",
)
def run(locale: str | None, run_all: bool, test_ids_str: str | None, type_filter: str | None):
    """Run tests on an agent and generate reports.

    All test types (tool, llm, simulation) are executed. Use --type to restrict.
    """
    test_ids = test_ids_str.split(",") if test_ids_str else None
    asyncio.run(_run(locale, run_all, test_ids, type_filter))


async def _run(
    locale: str | None,
    run_all: bool,
    test_ids: list[str] | None,
    type_filter: str | None,
):
    from .client import ElevenLabsTestClient
    from .config import load_agents_config, load_tests_config
    from .runner import run_agent_tests
    from .reporter import render_json_report, render_markdown_report
    from .sync import load_state

    config_dir = _get_config_dir()
    agents_config = load_agents_config(config_dir / "agents.yaml")
    tests = load_tests_config(config_dir / "tests.yaml")
    state = load_state(_get_state_path())

    agents_to_run = agents_config.agents
    if locale and not run_all:
        agents_to_run = [a for a in agents_to_run if a.locale == locale]

    if not agents_to_run:
        click.echo(f"No agent found for locale: {locale}")
        return

    client = ElevenLabsTestClient(_get_api_key(), _get_base_url())
    all_agent_results = {}

    try:
        for agent in agents_to_run:
            agent_key = f"{agent.family.upper()}:{agent.locale}"
            click.echo(f"\nRunning tests for {agent_key} ({agent.agent_id})")

            agent_state = state.get("agents", {}).get(agent_key, {"tests": {}})
            results = await run_agent_tests(
                client,
                agent.agent_id,
                agent_state,
                tests,
                type_filter=type_filter,
                test_ids=test_ids,
            )

            for r in results:
                status = "PASS" if r.passed else "FAIL"
                click.echo(f"  {r.test_id} | {r.category} | {r.type} | {status}")

            all_agent_results[agent_key] = {
                "agent_id": agent.agent_id,
                "results": results,
            }

        output_dir = _get_output_dir()
        render_json_report(all_agent_results, output_dir / "latest-results.json")
        render_markdown_report(all_agent_results, output_dir / "latest-results.md")
        click.echo(f"\nReports written to {output_dir}/")

    finally:
        await client.close()


@main.command()
@click.option("--agent", "locale", help="Agent locale")
@click.option("--all", "show_all", is_flag=True, help="Show all agents")
def status(locale: str | None, show_all: bool):
    """Show sync status for tests (reads local state file — no API calls)."""
    from .config import load_agents_config
    from .sync import load_state

    config_dir = _get_config_dir()
    agents_config = load_agents_config(config_dir / "agents.yaml")
    state = load_state(_get_state_path())

    agents = agents_config.agents
    if locale and not show_all:
        agents = [a for a in agents if a.locale == locale]

    for agent in agents:
        agent_key = f"{agent.family.upper()}:{agent.locale}"
        agent_state = state.get("agents", {}).get(agent_key, {})
        last_synced = agent_state.get("last_synced", "never")
        test_count = len(agent_state.get("tests", {}))
        click.echo(f"\n{agent_key} — {test_count} tests synced, last sync: {last_synced}")

        for tid, tstate in agent_state.get("tests", {}).items():
            remote_id = tstate.get("remote_id", "")[:12]
            checksum = tstate.get("checksum", "")[:8]
            click.echo(f"  {tid}: remote_id={remote_id}... checksum={checksum}...")


@main.command(name="list")
@click.option("--agent", "locale", required=True, help="Agent locale")
def list_cmd(locale: str):
    """List remote tests from ElevenLabs."""
    asyncio.run(_list(locale))


async def _list(locale: str):
    from .client import ElevenLabsTestClient
    from .config import load_agents_config

    config_dir = _get_config_dir()
    agents_config = load_agents_config(config_dir / "agents.yaml")
    agent = next((a for a in agents_config.agents if a.locale == locale), None)

    if not agent:
        click.echo(f"No agent found for locale: {locale}")
        return

    client = ElevenLabsTestClient(_get_api_key(), _get_base_url())
    try:
        response = await client.list_tests(search=agent.family.upper())
        tests = response.get("tests", [])
        click.echo(f"\nRemote tests for {agent.family.upper()}:{locale} ({len(tests)} found):")
        for t in tests:
            click.echo(
                f"  [{t.get('type', '?')}] {t.get('name', 'unnamed')} (id: {t.get('id', '?')})"
            )
    finally:
        await client.close()


@main.command()
@click.option("--agent", "locale", help="Agent locale")
@click.option("--all", "audit_all", is_flag=True, help="Audit all agents")
def audit(locale: str | None, audit_all: bool):
    """Audit agent tool configuration against expected tools."""
    asyncio.run(_audit(locale, audit_all))


async def _audit(locale: str | None, audit_all: bool):
    from .client import ElevenLabsTestClient
    from .config import load_agents_config
    from .auditor import load_audit_config, audit_agent

    config_dir = _get_config_dir()
    agents_config = load_agents_config(config_dir / "agents.yaml")
    audit_config = load_audit_config(config_dir / "tool-audit.yaml")

    agents_to_audit = agents_config.agents
    if locale and not audit_all:
        agents_to_audit = [a for a in agents_to_audit if a.locale == locale]
        if not agents_to_audit:
            click.echo(f"No agent found for locale: {locale}")
            return

    client = ElevenLabsTestClient(_get_api_key(), _get_base_url())
    all_passed = True

    try:
        for agent in agents_to_audit:
            agent_key = f"{agent.family.upper()}:{agent.locale}"
            click.echo(f"\nAuditing {agent_key} ({agent.agent_id})")

            result = await audit_agent(
                agent_key, agent.agent_id, agent.locale, audit_config, client
            )

            status = "PASS" if result.passed else "FAIL"
            click.echo(
                f"  Status: {status} "
                f"({result.total_present}/{result.total_expected} present, "
                f"{result.total_missing} missing, "
                f"{result.total_with_issues} with issues)"
            )

            for f in result.findings:
                if f.status == "missing":
                    style = click.style("MISSING", fg="red", bold=True)
                elif f.issues:
                    style = click.style("ISSUES", fg="yellow", bold=True)
                else:
                    style = click.style("OK", fg="green")

                click.echo(f"    {style}  {f.tool_name} ({f.expected.type if f.expected else '?'})")
                for issue in f.issues:
                    click.echo(f"         {issue}")

            if not result.passed:
                all_passed = False

    finally:
        await client.close()

    if not all_passed:
        click.echo(click.style("\nAudit FAILED — missing required tools.", fg="red", bold=True))
        sys.exit(1)
    else:
        click.echo(click.style("\nAudit PASSED.", fg="green", bold=True))


@main.command()
@click.option("--port", default=8765, help="Port to serve on")
def serve(port: int):
    """Start the web dashboard."""
    try:
        import uvicorn
        from sophia_tests.web.app import app  # type: ignore[import]

        click.echo(f"Starting dashboard at http://localhost:{port}")
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
    except ImportError:
        click.echo("Web dashboard dependencies not installed. Run: pip install sophia-tests[web]")
        sys.exit(1)
