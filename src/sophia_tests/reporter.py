"""JSON and Markdown report generators."""

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .runner import TestResult


def build_report_data(
    agent_results: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build structured report data from agent results."""
    timestamp = datetime.now(timezone.utc).isoformat()
    report: dict[str, Any] = {
        "timestamp": timestamp,
        "agents": {},
    }

    for agent_key, data in agent_results.items():
        results: list[TestResult] = data["results"]
        passed = sum(1 for r in results if r.passed)
        failed = len(results) - passed

        report["agents"][agent_key] = {
            "agent_id": data.get("agent_id", ""),
            "total": len(results),
            "passed": passed,
            "failed": failed,
            "results": [
                {
                    "test_id": r.test_id,
                    "name": r.name,
                    "type": r.type,
                    "category": r.category,
                    "status": "passed" if r.passed else "failed",
                    "details": r.details,
                }
                for r in results
            ],
        }

    return report


def render_json_report(
    agent_results: dict[str, dict[str, Any]],
    output_path: Path,
) -> None:
    """Write JSON report to file."""
    report = build_report_data(agent_results)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)


def render_markdown_report(
    agent_results: dict[str, dict[str, Any]],
    output_path: Path,
) -> None:
    """Write Markdown report to file."""
    report = build_report_data(agent_results)
    lines = [f"# Test Results — {report['timestamp']}", ""]

    for agent_key, agent_data in report["agents"].items():
        agent_id = agent_data["agent_id"]
        passed = agent_data["passed"]
        total = agent_data["total"]
        lines.append(f"## {agent_key}")
        lines.append(f"Agent: `{agent_id}` | Passed: {passed}/{total}")
        lines.append("")

        # Group by category
        by_category: dict[str, list] = defaultdict(list)
        for r in agent_data["results"]:
            by_category[r["category"]].append(r)

        lines.append("### By Category")
        lines.append("| Category | Passed | Failed | Total |")
        lines.append("|----------|--------|--------|-------|")
        for cat, cat_results in sorted(by_category.items()):
            cat_passed = sum(1 for r in cat_results if r["status"] == "passed")
            cat_failed = len(cat_results) - cat_passed
            lines.append(f"| {cat} | {cat_passed} | {cat_failed} | {len(cat_results)} |")
        lines.append("")

        # All results
        lines.append("### Results")
        lines.append("| Test | Behavior | Status | Details |")
        lines.append("|------|----------|--------|---------|")
        for r in agent_data["results"]:
            details = json.dumps(r["details"]) if r["details"] else ""
            name_parts = r["name"].split(" | ")
            behavior = name_parts[-1] if len(name_parts) >= 5 else r["name"]
            status = "PASS" if r["status"] == "passed" else "FAIL"
            lines.append(f"| {r['test_id']} | {behavior} | {status} | {details} |")
        lines.append("")

        # Failures summary
        failures = [r for r in agent_data["results"] if r["status"] == "failed"]
        if failures:
            lines.append("### Failures")
            lines.append("| Test | Behavior | Details |")
            lines.append("|------|----------|---------|")
            for r in failures:
                details = json.dumps(r["details"]) if r["details"] else ""
                name_parts = r["name"].split(" | ")
                behavior = name_parts[-1] if len(name_parts) >= 5 else r["name"]
                lines.append(f"| {r['test_id']} | {behavior} | {details} |")
            lines.append("")

    # Cross-locale comparison if multiple agents
    if len(report["agents"]) > 1:
        lines.append("## Cross-Locale Comparison")
        lines.append("")

        agent_keys = sorted(report["agents"].keys())
        header = "| Test ID | Behavior | " + " | ".join(agent_keys) + " |"
        separator = "|---------|----------| " + " | ".join("---" for _ in agent_keys) + " |"
        lines.append(header)
        lines.append(separator)

        all_test_ids: dict[str, str] = {}
        for agent_data in report["agents"].values():
            for r in agent_data["results"]:
                if r["test_id"] not in all_test_ids:
                    name_parts = r["name"].split(" | ")
                    all_test_ids[r["test_id"]] = name_parts[-1] if len(name_parts) >= 5 else ""

        for tid, behavior in sorted(all_test_ids.items()):
            cells = []
            for ak in agent_keys:
                result = next(
                    (r for r in report["agents"][ak]["results"] if r["test_id"] == tid),
                    None,
                )
                cells.append(result["status"].upper() if result else "—")
            lines.append(f"| {tid} | {behavior} | " + " | ".join(cells) + " |")
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        f.write("\n".join(lines))
