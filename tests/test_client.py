import pytest
import httpx
import respx

from sophia_tests.client import ElevenLabsTestClient


@pytest.fixture
def client():
    return ElevenLabsTestClient(
        api_key="test-key",
        base_url="https://api.eu.residency.elevenlabs.io",
    )


@respx.mock
@pytest.mark.asyncio
async def test_list_tests(client):
    respx.get("https://api.eu.residency.elevenlabs.io/v1/convai/agent-testing").mock(
        return_value=httpx.Response(200, json={
            "tests": [{"id": "t1", "name": "Test 1", "type": "tool"}],
            "has_more": False,
        })
    )
    result = await client.list_tests()
    assert len(result["tests"]) == 1
    assert result["tests"][0]["id"] == "t1"


@respx.mock
@pytest.mark.asyncio
async def test_create_test(client):
    respx.post("https://api.eu.residency.elevenlabs.io/v1/convai/agent-testing/create").mock(
        return_value=httpx.Response(200, json={"id": "new_test_id"})
    )
    result = await client.create_test({"type": "tool", "name": "Test"})
    assert result["id"] == "new_test_id"


@respx.mock
@pytest.mark.asyncio
async def test_update_test(client):
    respx.put("https://api.eu.residency.elevenlabs.io/v1/convai/agent-testing/t1").mock(
        return_value=httpx.Response(200, json={"id": "t1", "name": "Updated"})
    )
    result = await client.update_test("t1", {"type": "tool", "name": "Updated"})
    assert result["id"] == "t1"


@respx.mock
@pytest.mark.asyncio
async def test_delete_test(client):
    respx.delete("https://api.eu.residency.elevenlabs.io/v1/convai/agent-testing/t1").mock(
        return_value=httpx.Response(200, json={})
    )
    await client.delete_test("t1")  # should not raise


@respx.mock
@pytest.mark.asyncio
async def test_get_agent(client):
    respx.get("https://api.eu.residency.elevenlabs.io/v1/convai/agents/agent_123").mock(
        return_value=httpx.Response(200, json={
            "agent_id": "agent_123",
            "name": "Sophia FR",
            "conversation_config": {
                "agent": {
                    "prompt": {},
                    "tools": [
                        {"name": "freshdesk_list_tickets", "id": "tool_1", "type": "webhook"},
                        {"name": "language_detection", "id": "tool_2", "type": "system"},
                    ]
                }
            }
        })
    )
    result = await client.get_agent("agent_123")
    assert result["agent_id"] == "agent_123"


@respx.mock
@pytest.mark.asyncio
async def test_run_tests(client):
    respx.post("https://api.eu.residency.elevenlabs.io/v1/convai/agents/agent_123/run-tests").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    result = await client.run_tests("agent_123", ["t1", "t2"])
    assert "results" in result


@respx.mock
@pytest.mark.asyncio
async def test_api_key_header(client):
    route = respx.get("https://api.eu.residency.elevenlabs.io/v1/convai/agent-testing").mock(
        return_value=httpx.Response(200, json={"tests": [], "has_more": False})
    )
    await client.list_tests()
    assert route.calls[0].request.headers["xi-api-key"] == "test-key"


@respx.mock
@pytest.mark.asyncio
async def test_401_raises(client):
    respx.get("https://api.eu.residency.elevenlabs.io/v1/convai/agent-testing").mock(
        return_value=httpx.Response(401, json={"detail": "Unauthorized"})
    )
    with pytest.raises(Exception, match="401"):
        await client.list_tests()
