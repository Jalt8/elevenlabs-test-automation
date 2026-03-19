import json
import hashlib
import pytest

from sophia_tests.sync import (
    compute_checksum,
    load_state,
    save_state,
    SyncAction,
    plan_sync_actions,
)


def test_compute_checksum():
    payload = {"name": "test", "type": "tool"}
    checksum = compute_checksum(payload)
    # Deterministic
    assert checksum == compute_checksum(payload)
    # Different payload = different checksum
    assert checksum != compute_checksum({"name": "other", "type": "tool"})


def test_compute_checksum_key_order_independent():
    a = compute_checksum({"b": 2, "a": 1})
    b = compute_checksum({"a": 1, "b": 2})
    assert a == b


def test_load_state_missing_file(tmp_path):
    state = load_state(tmp_path / "nonexistent.json")
    assert state == {"version": 1, "agents": {}}


def test_save_and_load_state(tmp_path):
    path = tmp_path / "state.json"
    state = {
        "version": 1,
        "agents": {
            "SOPHIA:fr-FR": {
                "agent_id": "agent_123",
                "last_synced": "2026-01-01T00:00:00Z",
                "tests": {
                    "TC01": {
                        "remote_id": "remote_1",
                        "checksum": "abc",
                        "last_synced": "2026-01-01T00:00:00Z",
                    }
                },
            }
        },
    }
    save_state(path, state)
    loaded = load_state(path)
    assert loaded == state


def test_plan_sync_actions_create_new():
    payloads = {
        "TC01": {"type": "tool", "name": "Test 1"},
        "TC02": {"type": "tool", "name": "Test 2"},
    }
    agent_state = {"tests": {}}
    remote_tests = []

    actions = plan_sync_actions(payloads, agent_state, remote_tests)

    assert len(actions) == 2
    assert all(a.action == "create" for a in actions)


def test_plan_sync_actions_unchanged():
    payload = {"type": "tool", "name": "Test 1"}
    checksum = compute_checksum(payload)
    payloads = {"TC01": payload}
    agent_state = {
        "tests": {
            "TC01": {"remote_id": "r1", "checksum": checksum, "last_synced": "x"}
        }
    }
    remote_tests = []

    actions = plan_sync_actions(payloads, agent_state, remote_tests)

    assert len(actions) == 1
    assert actions[0].action == "skip"


def test_plan_sync_actions_update_changed():
    old_payload = {"type": "tool", "name": "Old"}
    new_payload = {"type": "tool", "name": "New"}
    old_checksum = compute_checksum(old_payload)
    payloads = {"TC01": new_payload}
    agent_state = {
        "tests": {
            "TC01": {"remote_id": "r1", "checksum": old_checksum, "last_synced": "x"}
        }
    }
    remote_tests = []

    actions = plan_sync_actions(payloads, agent_state, remote_tests)

    assert len(actions) == 1
    assert actions[0].action == "update"
    assert actions[0].remote_id == "r1"


def test_plan_sync_actions_adopt_by_name():
    payload = {"type": "tool", "name": "SOPHIA | FR-FR | LANG | TC01 | Switch"}
    payloads = {"TC01": payload}
    agent_state = {"tests": {}}
    remote_tests = [{"id": "found_id", "name": "SOPHIA | FR-FR | LANG | TC01 | Switch", "type": "tool"}]

    actions = plan_sync_actions(payloads, agent_state, remote_tests)

    assert len(actions) == 1
    # Adopted and then compared — will be update or skip depending on checksum
    assert actions[0].action in ("update", "skip")
    assert actions[0].remote_id == "found_id"
