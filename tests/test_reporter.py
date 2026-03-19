import json
import pytest

from sophia_tests.runner import TestResult
from sophia_tests.reporter import (
    build_report_data,
    render_json_report,
    render_markdown_report,
)


@pytest.fixture
def sample_results():
    return {
        "SOPHIA:fr-FR": {
            "agent_id": "agent_123",
            "results": [
                TestResult("TC01", "SOPHIA | FR-FR | LANG | TC01 | Switch", "simulation", "LANG", True),
                TestResult("TC04", "SOPHIA | FR-FR | FRESHDESK | TC04 | Email", "tool", "FRESHDESK", True),
                TestResult("TC05", "SOPHIA | FR-FR | FRESHDESK | TC05 | Spoken", "tool", "FRESHDESK", False,
                           {"expected": "juvan@xgmi.com", "actual": "juvan@xgmipoint.com"}),
            ],
        }
    }


def test_build_report_data(sample_results):
    report = build_report_data(sample_results)
    assert "timestamp" in report
    agent_data = report["agents"]["SOPHIA:fr-FR"]
    assert agent_data["total"] == 3
    assert agent_data["passed"] == 2
    assert agent_data["failed"] == 1


def test_render_json_report(sample_results, tmp_path):
    path = tmp_path / "results.json"
    render_json_report(sample_results, path)
    data = json.loads(path.read_text())
    assert "agents" in data
    assert data["agents"]["SOPHIA:fr-FR"]["total"] == 3


def test_render_markdown_report(sample_results, tmp_path):
    path = tmp_path / "results.md"
    render_markdown_report(sample_results, path)
    content = path.read_text()
    assert "SOPHIA | FR-FR" in content or "SOPHIA:fr-FR" in content
    assert "PASS" in content or "passed" in content
    assert "FAIL" in content or "failed" in content
    assert "FRESHDESK" in content
