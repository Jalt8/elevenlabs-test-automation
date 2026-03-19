"""Thin httpx wrapper for ElevenLabs test management API."""

import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class ElevenLabsAPIError(Exception):
    """Raised when the ElevenLabs API returns an error."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"ElevenLabs API error {status_code}: {detail}")


class ElevenLabsTestClient:
    """HTTP client for ElevenLabs test CRUD, run, and agent endpoints."""

    def __init__(self, api_key: str, base_url: str = "https://api.eu.residency.elevenlabs.io"):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"xi-api-key": api_key},
            timeout=httpx.Timeout(30.0),
        )

    async def close(self):
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict | None = None,
        params: dict | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Make an HTTP request with exponential-backoff retry logic."""
        kwargs: dict[str, Any] = {}
        if json is not None:
            kwargs["json"] = json
        if params is not None:
            kwargs["params"] = {k: v for k, v in params.items() if v is not None}
        if timeout is not None:
            kwargs["timeout"] = timeout

        last_error: Exception | None = None
        max_attempts = 3

        for attempt in range(max_attempts):
            try:
                response = await self._client.request(method, path, **kwargs)

                if response.status_code == 429:
                    wait = 2**attempt
                    logger.warning(
                        f"Rate limited (429), retrying in {wait}s (attempt {attempt + 1})"
                    )
                    await asyncio.sleep(wait)
                    continue

                if response.status_code >= 500:
                    if attempt == 0:
                        logger.warning(f"Server error ({response.status_code}), retrying in 2s")
                        await asyncio.sleep(2)
                        continue
                    raise ElevenLabsAPIError(response.status_code, response.text)

                if response.status_code >= 400:
                    raise ElevenLabsAPIError(response.status_code, response.text)

                if response.status_code == 204 or not response.content:
                    return {}

                return response.json()

            except httpx.HTTPError as e:
                last_error = e
                if attempt < max_attempts - 1:
                    await asyncio.sleep(2**attempt)
                    continue
                raise

        raise last_error or Exception("Request failed after retries")

    # --- Test CRUD ---

    async def list_tests(
        self,
        search: str | None = None,
        types: str | None = None,
        page_size: int = 100,
    ) -> dict:
        return await self._request(
            "GET",
            "/v1/convai/agent-testing",
            params={
                "search": search,
                "types": types,
                "page_size": page_size,
            },
        )

    async def get_test(self, test_id: str) -> dict:
        return await self._request("GET", f"/v1/convai/agent-testing/{test_id}")

    async def create_test(self, payload: dict) -> dict:
        return await self._request("POST", "/v1/convai/agent-testing/create", json=payload)

    async def update_test(self, test_id: str, payload: dict) -> dict:
        return await self._request("PUT", f"/v1/convai/agent-testing/{test_id}", json=payload)

    async def delete_test(self, test_id: str) -> None:
        await self._request("DELETE", f"/v1/convai/agent-testing/{test_id}")

    # --- Agent ---

    async def get_agent(self, agent_id: str) -> dict:
        return await self._request("GET", f"/v1/convai/agents/{agent_id}")

    async def update_agent(self, agent_id: str, payload: dict) -> dict:
        return await self._request("PATCH", f"/v1/convai/agents/{agent_id}", json=payload)

    # --- Conversation ---

    async def get_signed_url(self, agent_id: str) -> str:
        """Get a signed WebSocket URL for a conversation."""
        data = await self._request(
            "GET",
            "/v1/convai/conversation/get-signed-url",
            params={"agent_id": agent_id},
        )
        return data["signed_url"]

    async def get_conversation(self, conversation_id: str) -> dict:
        """Fetch a completed conversation with full transcript."""
        return await self._request("GET", f"/v1/convai/conversations/{conversation_id}")

    # --- MCP tools ---

    async def list_mcp_tools(self, server_id: str) -> dict:
        return await self._request("GET", f"/v1/convai/mcp-servers/{server_id}/tools")

    # --- Run tests ---

    async def run_tests(self, agent_id: str, test_ids: list[str]) -> dict:
        return await self._request(
            "POST",
            f"/v1/convai/agents/{agent_id}/run-tests",
            json={"tests": [{"test_id": tid} for tid in test_ids]},
            timeout=120.0,
        )

    async def get_test_invocation(self, invocation_id: str) -> dict:
        return await self._request("GET", f"/v1/convai/test-invocations/{invocation_id}")

    # --- Simulate conversation ---

    async def simulate_conversation(self, agent_id: str, spec: dict) -> dict:
        return await self._request(
            "POST",
            f"/v1/convai/agents/{agent_id}/simulate-conversation",
            json=spec,
            timeout=180.0,
        )
