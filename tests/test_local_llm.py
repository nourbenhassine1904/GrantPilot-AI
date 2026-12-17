"""No sockets, weights, keys or model downloads. Real ChatOllama serialization."""

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage

from grantpilot import api, llm, mcp_server
from grantpilot.config import Settings
from grantpilot.mcp_client import tool_specs
from mcp import Client

LOCAL = Settings(provider="ollama")
TOPIC = "HORIZON-CL5-2026-09-D4-01"


@pytest.mark.parametrize("url", ["https://example.com", "http://127.0.0.1:0", "http://localhost:80@other:80"])
def test_no_nonlocal_destination(url):
    with pytest.raises(ValueError):
        llm.chat_model(Settings(provider="ollama", ollama_url=url))


def test_key_never_enables_network_implicitly(monkeypatch):
    monkeypatch.setenv("GRANTPILOT_MODE", "offline")
    monkeypatch.setenv("GRANTPILOT_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    with pytest.raises(ValueError, match="disabled"):
        llm.chat_model(Settings.from_env())
    monkeypatch.setenv("GRANTPILOT_MODE", "live")
    assert Settings.from_env().provider == "groq"  # explicit choice is kept
    monkeypatch.setenv("GRANTPILOT_PROVIDER", "disabled")
    assert Settings.from_env().provider == "ollama"  # live without a provider stays local, never Groq
    with pytest.raises(ValueError):
        llm.chat_model(Settings(provider="ollama", ollama_model="example:cloud"))


def test_missing_model_never_posts(monkeypatch):
    def tags(url, **kw):
        assert url == "http://127.0.0.1:11434/api/tags" and not kw["trust_env"]
        return httpx.Response(200, request=httpx.Request("GET", url), json={"models": []})
    monkeypatch.setattr(httpx, "get", tags)
    with pytest.raises(llm.LocalError, match="missing"):
        llm.inventory(LOCAL)


@pytest.mark.parametrize("error, status", [("missing", 503), ("timeout", 504), ("invalid", 502),
                                          ("tool", 502), ("server", 503)])
def test_local_error_codes(tmp_path, error, status):
    async def fail(question):
        raise llm.LocalError(error)
    db = tmp_path / "catalog.db"
    db.touch()
    result = TestClient(api.create_app(db, fail)).post("/ask", json={"question": "q"})
    assert result.status_code == status and "Ollama" in result.text or (
        status == 503 and "Local model missing" in result.text and result.status_code == status)


@pytest.mark.parametrize("message", [
    AIMessage(content=""), AIMessage(content="<tool_call>bad"),
    AIMessage(content="draft", response_metadata={"done_reason": "length"}),
    AIMessage(content="", tool_calls=[{"id": "a", "name": "invented", "args": {}}]),
    AIMessage(content="", tool_calls=[{"id": "a", "name": "get_funding_call", "args": {}}]),
])
def test_bad_local_turn_stops(message):
    with pytest.raises(llm.LocalError):
        llm.check_message(message, {"get_funding_call": {"required": ["topic_id"]}}, LOCAL)


def test_chatollama_protocol_with_six_schemas(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "inventory", lambda s: {})
    async def send(self, request, **kwargs):
        body = json.loads(request.content)
        assert str(request.url) == LOCAL.ollama_url + "/api/chat"
        assert body["model"] == LOCAL.ollama_model and body["stream"] is False
        assert body["options"]["num_ctx"] == 8192 and body["options"]["num_predict"] == 768
        assert len(body["tools"]) == 6
        msg = {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "get_funding_call", "arguments": {"topic_id": TOPIC}}}
        ]}
        return httpx.Response(200, request=request, json={"message": msg, "done": True, "model": body["model"]})

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    async def exercise():
        async with Client(mcp_server.create_server(tmp_path / "catalog.db")) as client:
            specs = await tool_specs(client)
            bound = llm.chat_model(LOCAL).bind_tools(specs)
            msg = await bound.ainvoke([HumanMessage("Budget?")])
            assert msg.tool_calls[0]["args"] == {"topic_id": TOPIC}
    asyncio.run(exercise())


def test_no_fallback_on_timeout(monkeypatch):
    monkeypatch.setattr(llm, "inventory", lambda s: {})
    async def timeout(messages):
        raise httpx.ReadTimeout("sensitive")
    with pytest.raises(llm.LocalError, match="time limit"):
        asyncio.run(llm.LocalChat(LOCAL, SimpleNamespace(ainvoke=timeout)).ainvoke([]))


def test_replay_route_with_real_mcp(tmp_path, monkeypatch):
    from grantpilot import catalog
    from grantpilot.catalog import CallRecord, Evidence
    from contextlib import closing
    db = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(db)) as conn:
        catalog.save_call(conn, CallRecord(topic_id=TOPIC, source_document="cluster5.pdf",
                          indicative_budget=15.75, source_pages=[191], evidence_quotes=[
                              Evidence(field="indicative_budget", quote="EUR 15.75 million", page=191)]))
    monkeypatch.setenv("GRANTPILOT_MODE", "offline")
    session = api.PersistentSession(lambda: Client(mcp_server.create_server(db)))
    with TestClient(api.create_app(db, session=session)) as client:
        assert client.post("/ask", json={"question": "anything"}).status_code == 503
        r = client.post("/replay")
        assert r.status_code == 200
        data = r.json()
        assert data["generation"] == "replay" and data["model_calls"] == 2
        assert data["tool_calls"][0]["tool"] == "get_funding_call"
        assert data["citations"] == [{"ref": "cluster5.pdf", "page": 191, "valid": True}]
        assert data["scenario"] == "dat-06" and data["recording"]["model"] == "openai/gpt-oss-20b"

        listed = client.get("/replay/scenarios").json()
        ids = [s["id"] for s in listed["scenarios"]]
        assert "dat-06" in ids and "oot-04" not in ids  # runs stopped by the input guard are not replayable
        other = client.post("/replay", json={"id": "dat-01"})
        assert other.status_code == 200 and other.json()["scenario"] == "dat-01"
        assert other.json()["tool_calls"] and other.json()["steps"][0]["detail"] == listed["scenarios"][ids.index(
            "dat-01")]["question"]
        assert client.post("/replay", json={"id": "zzz-99"}).status_code == 404
        assert client.post("/replay", json={"id": "../x"}).status_code == 422


def test_groq_rate_limit_is_reported_not_retried_forever(tmp_path):
    from groq import RateLimitError
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")

    async def limited(question):
        raise RateLimitError("limit", response=httpx.Response(429, headers={"retry-after": "7"}, request=request),
                             body=None)
    db = tmp_path / "catalog.db"
    db.touch()
    r = TestClient(api.create_app(db, limited)).post("/ask", json={"question": "q"})
    assert r.status_code == 429 and r.headers["retry-after"] == "7" and "free tier" in r.json()["detail"]


def test_groq_client_retries_are_bounded():
    from grantpilot.mcp_client import groq_model
    model = groq_model(Settings(groq_api_key="dummy"))
    assert model.max_retries == 2 and model.request_timeout == 60
