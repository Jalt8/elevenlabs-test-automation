"""Idempotent sync engine: diff local manifest against remote ElevenLabs tests.

Gap fixes applied:
- Orphan detection: plan_sync_actions() now identifies remote tests that have no
  corresponding local entry and returns them as 'orphan' SyncActions. The CLI
  sync command can report or delete them.
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def compute_checksum(payload: dict) -> str:
    """SHA-256 of deterministic JSON serialization."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()


def load_state(path: Path) -> dict:
    """Load state file, returning empty state if missing or corrupt."""
    if not path.exists():
        return {"version": 1, "agents": {}}
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, KeyError):
        logger.warning(f"State file corrupt, starting fresh: {path}")
        return {"version": 1, "agents": {}}


def save_state(path: Path, state: dict) -> None:
    """Write state file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(state, f, indent=2)


@dataclass
class SyncAction:
    test_id: str
    action: str  # "create", "update", "skip", "orphan"
    payload: dict
    remote_id: str | None = None
    checksum: str = ""


def plan_sync_actions(
    payloads: dict[str, dict],
    agent_state: dict,
    remote_tests: list[dict],
    *,
    family_prefix: str | None = None,
) -> list[SyncAction]:
    """Determine create/update/skip/orphan for each test payload.

    Args:
        payloads: Local test_id -> payload dict.
        agent_state: State for this agent (from state file).
        remote_tests: List of remote tests from ElevenLabs.
        family_prefix: If given, only remote tests whose name starts with this
                       prefix are considered for orphan detection. Prevents
                       marking unrelated tests as orphans.
    """
    test_state = agent_state.get("tests", {})

    # Build name -> remote_id lookup from remote tests
    remote_by_name: dict[str, str] = {}
    for rt in remote_tests:
        remote_by_name[rt.get("name", "")] = rt.get("id", "")

    # Track which remote IDs are accounted for (to find orphans)
    accounted_remote_ids: set[str] = set()

    actions: list[SyncAction] = []

    for test_id, payload in payloads.items():
        checksum = compute_checksum(payload)
        state_entry = test_state.get(test_id)

        remote_id = None

        if state_entry and state_entry.get("remote_id"):
            remote_id = state_entry["remote_id"]
        else:
            # Try to adopt by name match
            name = payload.get("name", "")
            if name in remote_by_name:
                remote_id = remote_by_name[name]
                logger.info(f"Adopted {test_id} by name match -> {remote_id}")

        if remote_id:
            accounted_remote_ids.add(remote_id)
            stored_checksum = ""
            if state_entry:
                stored_checksum = state_entry.get("checksum", "")

            if checksum == stored_checksum:
                actions.append(
                    SyncAction(
                        test_id=test_id,
                        action="skip",
                        payload=payload,
                        remote_id=remote_id,
                        checksum=checksum,
                    )
                )
            else:
                actions.append(
                    SyncAction(
                        test_id=test_id,
                        action="update",
                        payload=payload,
                        remote_id=remote_id,
                        checksum=checksum,
                    )
                )
        else:
            actions.append(
                SyncAction(
                    test_id=test_id,
                    action="create",
                    payload=payload,
                    checksum=checksum,
                )
            )

    # Detect orphans: remote tests not matched to any local payload
    for rt in remote_tests:
        rt_id = rt.get("id", "")
        rt_name = rt.get("name", "")
        if not rt_id or rt_id in accounted_remote_ids:
            continue
        # Only flag as orphan if it belongs to our family (avoid touching other agents' tests)
        if family_prefix and not rt_name.startswith(family_prefix):
            continue
        actions.append(
            SyncAction(
                test_id=f"__orphan__{rt_id}",
                action="orphan",
                payload=rt,
                remote_id=rt_id,
            )
        )

    return actions


async def execute_sync(
    actions: list[SyncAction],
    client: Any,
    agent_key: str,
    state: dict,
    *,
    delete_orphans: bool = False,
) -> dict[str, int]:
    """Execute planned sync actions against ElevenLabs API.

    Args:
        delete_orphans: If True, delete remote tests marked as orphans.
                        Defaults to False (report only).
    """
    now = datetime.now(timezone.utc).isoformat()
    counts = {"created": 0, "updated": 0, "unchanged": 0, "orphans": 0, "deleted_orphans": 0}

    if agent_key not in state["agents"]:
        state["agents"][agent_key] = {"tests": {}, "last_synced": now}

    agent_state = state["agents"][agent_key]

    for action in actions:
        if action.action == "create":
            result = await client.create_test(action.payload)
            remote_id = result.get("id", "")
            agent_state["tests"][action.test_id] = {
                "remote_id": remote_id,
                "checksum": action.checksum,
                "last_synced": now,
            }
            counts["created"] += 1
            logger.info(f"  {action.test_id} -> CREATED ({remote_id})")

        elif action.action == "update":
            await client.update_test(action.remote_id, action.payload)
            agent_state["tests"][action.test_id] = {
                "remote_id": action.remote_id,
                "checksum": action.checksum,
                "last_synced": now,
            }
            counts["updated"] += 1
            logger.info(f"  {action.test_id} -> UPDATED ({action.remote_id})")

        elif action.action == "skip":
            counts["unchanged"] += 1
            logger.info(f"  {action.test_id} -> UNCHANGED")

        elif action.action == "orphan":
            counts["orphans"] += 1
            name = action.payload.get("name", action.remote_id)
            if delete_orphans and action.remote_id:
                await client.delete_test(action.remote_id)
                counts["deleted_orphans"] += 1
                logger.info(f"  ORPHAN DELETED: {name} ({action.remote_id})")
            else:
                logger.warning(f"  ORPHAN (not in local manifest): {name} ({action.remote_id})")

    agent_state["last_synced"] = now
    return counts
