"""E2E test fixtures: Simulator, client, agent discovery, and failure dumps.

Uses real WebSocket conversations (not simulations) so that MCP tools
are available. Sends text-only messages — no audio needed.

Gap fixes applied vs original implementation:
- TOOL_SETTLE_TIME constant is now actually used (was defined but inline sleep
  was used directly, making the constant misleading).
- TRANSCRIPT_SETTLE_TIME is now an environment-configurable constant.
- Both timing constants can be overridden via env vars for CI/CD environments
  with different API latency characteristics.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
import websockets
import websockets.exceptions
from dotenv import load_dotenv

from sophia_tests.client import ElevenLabsTestClient
from sophia_tests.config import load_agents_config
from sophia_tests.conversation import ConversationResult

load_dotenv()

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Timing constants — configurable via environment variables for CI environments
# where API latency may differ from the defaults.
RESPONSE_TIMEOUT: float = float(os.environ.get("E2E_RESPONSE_TIMEOUT", "30"))
TOOL_SETTLE_TIME: float = float(os.environ.get("E2E_TOOL_SETTLE_TIME", "5"))
TRANSCRIPT_SETTLE_TIME: float = float(os.environ.get("E2E_TRANSCRIPT_SETTLE_TIME", "10"))


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------


class Simulator:
    """Runs e2e conversations via real WebSocket connections.

    Opens a WebSocket to the agent, sends text messages, waits for agent
    responses and tool calls, then fetches the conversation log for
    inspection via ConversationResult.
    """

    def __init__(
        self,
        client: ElevenLabsTestClient,
        agent_id: str,
        locale: str,
    ) -> None:
        self.client = client
        self.agent_id = agent_id
        self.locale = locale
        self._last_result: ConversationResult | None = None

    async def run(
        self,
        messages: list[str],
        *,
        wait_after_last: float = 15.0,
    ) -> ConversationResult:
        """Send text messages to the agent and return the conversation result.

        Args:
            messages: List of user messages to send sequentially.
                      Each message is sent after the agent finishes responding
                      to the previous one.
            wait_after_last: Seconds to wait after the last message for the
                             agent to finish tool calls and respond.
        """
        # 1. Get signed URL
        signed_url = await self.client.get_signed_url(self.agent_id)
        conversation_id: str | None = None

        # 2. Connect and have the conversation
        async with websockets.connect(signed_url) as ws:
            await ws.send(json.dumps({"type": "conversation_initiation_client_data"}))

            msg_queue = list(messages)
            agent_greeted = False
            waiting_for_response = False
            finish_deadline: float | None = None

            for _ in range(500):  # safety limit
                # Check finish deadline before blocking on recv
                if finish_deadline is not None:
                    if asyncio.get_event_loop().time() >= finish_deadline:
                        logger.info("Finish deadline reached — closing conversation")
                        break

                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                except asyncio.TimeoutError:
                    continue
                except websockets.exceptions.ConnectionClosed:
                    logger.info("WebSocket closed by agent (end_call)")
                    break

                data = json.loads(raw)
                etype = data.get("type", "")

                # Handle ping
                if etype == "ping":
                    pe = data.get("ping_event", {})
                    await ws.send(
                        json.dumps(
                            {
                                "type": "pong",
                                "event_id": pe.get("event_id"),
                            }
                        )
                    )
                    continue

                # Skip noisy events
                if etype in (
                    "audio",
                    "internal_vad_score",
                    "internal_turn_probability",
                    "agent_chat_response_part",
                    "mcp_connection_status",
                ):
                    continue

                # Capture conversation ID
                if etype == "conversation_initiation_metadata":
                    meta = data.get("conversation_initiation_metadata_event", {})
                    conversation_id = meta.get("conversation_id")
                    logger.info(f"Conversation started: {conversation_id}")
                    continue

                # Agent greeting / response
                if etype == "agent_response":
                    text = data.get("agent_response_event", {}).get("agent_response", "")
                    logger.info(f"[AGENT] {text[:150]}")

                    if not agent_greeted:
                        agent_greeted = True
                    waiting_for_response = False

                    # If no more messages to send, start the finish countdown
                    if not msg_queue:
                        finish_deadline = asyncio.get_event_loop().time() + wait_after_last

                # After agent responds, send next message
                # Gap fix: use TOOL_SETTLE_TIME constant instead of inline literal
                if agent_greeted and not waiting_for_response and msg_queue:
                    await asyncio.sleep(TOOL_SETTLE_TIME)
                    msg = msg_queue.pop(0)
                    logger.info(f"[USER] {msg[:100]}")
                    await ws.send(
                        json.dumps(
                            {
                                "type": "user_message",
                                "text": msg,
                            }
                        )
                    )
                    waiting_for_response = True
                    finish_deadline = None  # reset — we're expecting a response

        if not conversation_id:
            raise RuntimeError("No conversation_id received from WebSocket")

        # 3. Wait for transcript to be fully populated
        # Gap fix: use TRANSCRIPT_SETTLE_TIME constant (was hardcoded 10s)
        await asyncio.sleep(TRANSCRIPT_SETTLE_TIME)

        # 4. Fetch conversation log
        conv_data = await self.client.get_conversation(conversation_id)
        transcript = conv_data.get("transcript", [])
        analysis = conv_data.get("analysis", {})

        result_data = {
            "agent_responses": transcript,
            "analysis": analysis,
        }
        self._last_result = ConversationResult(result_data)
        return self._last_result


# ---------------------------------------------------------------------------
# CLI option
# ---------------------------------------------------------------------------


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--locale",
        default="fr-FR",
        help="Locale code to test against (default: fr-FR)",
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def locale(request: pytest.FixtureRequest) -> str:
    return request.config.getoption("--locale")


@pytest.fixture(scope="session")
def agent_id(locale: str) -> str:
    agents_path = PROJECT_ROOT / "config" / "agents.yaml"
    agents_file = load_agents_config(agents_path)
    for agent in agents_file.agents:
        if agent.locale == locale:
            return agent.agent_id
    pytest.fail(f"No agent configured for locale {locale!r} in {agents_path}")


@pytest.fixture
def client() -> ElevenLabsTestClient:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    if not api_key:
        pytest.skip("ELEVENLABS_API_KEY not set — skipping e2e tests")
    base_url = os.environ.get(
        "ELEVENLABS_BASE_URL",
        "https://api.eu.residency.elevenlabs.io",
    )
    return ElevenLabsTestClient(api_key=api_key, base_url=base_url)


@pytest.fixture
def simulator(
    client: ElevenLabsTestClient,
    agent_id: str,
    locale: str,
) -> Simulator:
    return Simulator(client=client, agent_id=agent_id, locale=locale)


# ---------------------------------------------------------------------------
# Failure dump hook
# ---------------------------------------------------------------------------


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    report = yield
    if report.when == "call" and report.failed:
        # Access fixture values via the item's funcargs (pytest internal API)
        sim: Simulator | None = getattr(item, "funcargs", {}).get("simulator")
        if sim is not None and sim._last_result is not None:
            output_dir = PROJECT_ROOT / "e2e-output"
            output_dir.mkdir(exist_ok=True)
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            test_name = item.name
            dump_path = output_dir / f"{test_name}_{ts}.txt"
            sim._last_result.dump(dump_path)
    return report
