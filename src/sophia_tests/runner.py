"""Test runner — executes tool/llm/simulation tests and polls for results.

Gap fix: simulation tests are now included in the runnable batch by default.
The original implementation excluded them. Simulation tests are now first-class
in the runner — they are included unless explicitly filtered out.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from .config import CanonicalTest

logger = logging.getLogger(__name__)

POLL_INTERVAL = 3  # seconds between polls
POLL_TIMEOUT = 300  # max seconds to wait for results


@dataclass
class TestResult:
    test_id: str
    name: str
    type: str
    category: str
    passed: bool
    details: dict[str, Any] = field(default_factory=dict)


def collect_runnable_tests(
    agent_state: dict,
    tests_config: list,
    type_filter: str | None = None,
    test_ids: list[str] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    """Collect synced tests grouped by type.

    Returns {type: [(test_id, remote_id)]}.

    All test types (tool, llm, simulation) are included by default.
    Use type_filter to restrict to a specific type.
    """
    test_state = agent_state.get("tests", {})
    grouped: dict[str, list[tuple[str, str]]] = {}

    for test in tests_config:
        tid = test.test_id
        ttype = test.type

        if type_filter and ttype != type_filter:
            continue
        if test_ids and tid not in test_ids:
            continue
        if tid not in test_state:
            continue

        remote_id = test_state[tid].get("remote_id")
        if not remote_id:
            continue

        grouped.setdefault(ttype, []).append((tid, remote_id))

    return grouped


def parse_run_results(
    test_runs: list[dict],
    test_id_map: dict[str, str],
) -> list[TestResult]:
    """Parse test_runs from invocation response into TestResult objects."""
    results = []

    for run in test_runs:
        remote_id = run.get("test_id", "")
        test_id = test_id_map.get(remote_id, remote_id)
        status = run.get("status", "pending")

        condition = run.get("condition_result") or {}
        result_value = condition.get("result", "unknown")
        passed = status == "passed" or result_value == "success"

        rationale = condition.get("rationale") or {}
        details = {
            "status": status,
            "result": result_value,
            "summary": rationale.get("summary", ""),
            "messages": rationale.get("messages", []),
        }

        results.append(
            TestResult(
                test_id=test_id,
                name=run.get("test_name", ""),
                type=run.get("metadata", {}).get("test_type", ""),
                category="",
                passed=passed,
                details=details,
            )
        )

    return results


async def poll_invocation(client: Any, invocation_id: str) -> dict:
    """Poll a test invocation until all runs complete or timeout."""
    elapsed = 0

    while elapsed < POLL_TIMEOUT:
        response = await client.get_test_invocation(invocation_id)
        runs = response.get("test_runs", [])

        pending = sum(1 for r in runs if r.get("status") == "pending")
        total = len(runs)

        if pending == 0:
            logger.info(f"All {total} tests completed.")
            return response

        logger.info(f"Waiting... {total - pending}/{total} complete ({pending} pending)")
        await asyncio.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL

    logger.warning(f"Timeout after {POLL_TIMEOUT}s — some tests still pending")
    return await client.get_test_invocation(invocation_id)


async def run_agent_tests(
    client: Any,
    agent_id: str,
    agent_state: dict,
    tests_config: list,
    type_filter: str | None = None,
    test_ids: list[str] | None = None,
) -> list[TestResult]:
    """Run tests for an agent, poll for results, and return them.

    All test types are batched into a single run-tests call. Simulation tests
    are included (gap fix: original code excluded them).
    """
    grouped = collect_runnable_tests(agent_state, tests_config, type_filter, test_ids)
    all_results: list[TestResult] = []

    # Run all tests in a single batch regardless of type
    batch_tests: list[tuple[str, str]] = []
    for test_type_tests in grouped.values():
        batch_tests.extend(test_type_tests)

    if batch_tests:
        remote_ids = [rid for _, rid in batch_tests]
        test_id_map = {rid: tid for tid, rid in batch_tests}

        logger.info(f"Running {len(batch_tests)} tests on {agent_id}")
        raw = await client.run_tests(agent_id, remote_ids)

        invocation_id = raw.get("id")
        if not invocation_id:
            logger.error("No invocation ID returned from run-tests")
            return all_results

        logger.info(f"Suite started: {invocation_id} — polling for results...")
        final = await poll_invocation(client, invocation_id)

        results = parse_run_results(final.get("test_runs", []), test_id_map)

        # Enrich with category/type from tests_config
        config_map = {t.test_id: t for t in tests_config}
        for r in results:
            if r.test_id in config_map:
                r.category = config_map[r.test_id].category
                r.type = config_map[r.test_id].type

        all_results.extend(results)

    return all_results
