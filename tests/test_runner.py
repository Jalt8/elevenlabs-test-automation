import pytest

from sophia_tests.runner import (
    collect_runnable_tests,
    parse_run_results,
    TestResult,
)


def test_collect_runnable_tests_all():
    agent_state = {
        "tests": {
            "TC01": {"remote_id": "r1"},
            "TC04": {"remote_id": "r4"},
            "SIM01": {"remote_id": "s1"},
        }
    }
    tests_config = [
        type("T", (), {"test_id": "TC01", "type": "simulation"})(),
        type("T", (), {"test_id": "TC04", "type": "tool"})(),
        type("T", (), {"test_id": "SIM01", "type": "simulation"})(),
    ]
    runnable = collect_runnable_tests(agent_state, tests_config)
    assert len(runnable["tool"]) == 1
    assert len(runnable["simulation"]) == 2


def test_collect_runnable_tests_filter_type():
    agent_state = {
        "tests": {
            "TC01": {"remote_id": "r1"},
            "SC01": {"remote_id": "s1"},
        }
    }
    tests_config = [
        type("T", (), {"test_id": "TC01", "type": "simulation"})(),
        type("T", (), {"test_id": "SC01", "type": "simulation"})(),
    ]
    runnable = collect_runnable_tests(agent_state, tests_config, type_filter="simulation")
    assert len(runnable["simulation"]) == 2


def test_collect_runnable_tests_filter_ids():
    agent_state = {
        "tests": {
            "TC01": {"remote_id": "r1"},
            "TC04": {"remote_id": "r4"},
        }
    }
    tests_config = [
        type("T", (), {"test_id": "TC01", "type": "simulation"})(),
        type("T", (), {"test_id": "TC04", "type": "tool"})(),
    ]
    runnable = collect_runnable_tests(agent_state, tests_config, test_ids=["TC01"])
    assert len(runnable["simulation"]) == 1


def test_parse_run_results_basic():
    test_map = {"r1": "TC01", "r4": "TC04"}
    test_runs = [
        {
            "test_id": "r1",
            "test_name": "TC01 test",
            "status": "passed",
            "condition_result": {"result": "success", "rationale": {"summary": "OK", "messages": []}},
            "metadata": {"test_type": "tool_call"},
        },
        {
            "test_id": "r4",
            "test_name": "TC04 test",
            "status": "failed",
            "condition_result": {"result": "failure", "rationale": {"summary": "Wrong param", "messages": ["email mismatch"]}},
            "metadata": {"test_type": "tool_call"},
        },
    ]
    results = parse_run_results(test_runs, test_map)
    assert len(results) == 2
    assert results[0].test_id == "TC01"
    assert results[0].passed is True
    assert results[1].test_id == "TC04"
    assert results[1].passed is False
    assert results[1].details["summary"] == "Wrong param"
