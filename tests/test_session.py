"""Persistent MCP session: opened once per API lifetime, shared by requests, closed at shutdown."""

import asyncio
import threading
import time
from contextlib import asynccontextmanager, closing

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from mcp import Client
from test_api import OTHER, TOPIC, ScriptedModel, record

from grantpilot import api, catalog, mcp_server, serve
from grantpilot.mcp_client import (
    PersistentSession,
    SessionUnavailable,
    server_parameters,
)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(path)) as db:
        catalog.save_call(db, record(TOPIC, "Smart buildings", 191))
        catalog.save_call(db, record(OTHER, "Whole life carbon", 195))
    return path


class Counting:
    """In-memory MCP server behind a connect factory that counts openings and closings."""

    def __init__(self, db_path, fail_first: int = 0):
        self.db_path, self.fail_first = db_path, fail_first
        self.attempts = self.opened = self.closed = 0

    @asynccontextmanager
    async def connect(self):
        self.attempts += 1
        if self.attempts <= self.fail_first:
            raise FileNotFoundError("python executable not found")
        async with Client(mcp_server.create_server(self.db_path, document_search=lambda q, k: [])) as client:
            self.opened += 1
            try:
                yield client
            finally:
                self.closed += 1


def asking(topic_id: str):
    """A fresh scripted model per question: one get_funding_call, then a cited answer."""
    return lambda: ScriptedModel(
        AIMessage(content="", tool_calls=[{"name": "get_funding_call", "args": {"topic_id": topic_id}, "id": "1"}]),
        AIMessage(content=f"Budget EUR 15.75 million ({TOPIC}, p. 191)."),
    )


def app_with(db_path, counting, topic_id=TOPIC, warmup=None):
    session = PersistentSession(counting.connect, warmup=warmup)
    return api.create_app(db_path, api.mcp_agent_runner(session, asking(topic_id)), session=session), session





def test_ready_requires_successful_document_warmup(db_path):
    from types import SimpleNamespace

    async def scenario():
        release = asyncio.Event()

        async def warmup(client):
            await release.wait()
            return SimpleNamespace(is_error=True)

        session = PersistentSession(Counting(db_path).connect, warmup=warmup)
        try:
            client = await session.get()
            assert session.status() == "starting"
            release.set()
            await asyncio.sleep(0)
            assert session.status() == "degraded (document search)"
            assert await session.get() is client
        finally:
            release.set()
            await session.close()

    asyncio.run(scenario())


def test_one_session_for_many_requests_and_clean_shutdown(db_path):
    counting, warmups = Counting(db_path), []

    async def warmup(client):
        warmups.append(client)

    app, session = app_with(db_path, counting, warmup=warmup)
    with TestClient(app) as client:
        for _ in range(5):
            response = client.post("/ask", json={"question": "Budget?"})
            assert response.status_code == 200 and response.json()["confidence"]["level"] == "high"
        assert client.get("/calls").json()["count"] == 2  # catalog routes unaffected
        assert client.get("/health").json()["mcp"] == "ready"
    assert (counting.opened, session.starts, len(warmups)) == (1, 1, 1)
    assert counting.closed == 1 and session.status() == "stopped"


def test_a_tool_error_does_not_destroy_the_session(db_path):
    counting = Counting(db_path)
    session = PersistentSession(counting.connect)
    models = iter([asking("HORIZON-CL5-2026-09"), asking(TOPIC)])  # a call ID first: MCP tool error
    app = api.create_app(db_path, api.mcp_agent_runner(session, lambda: next(models)()), session=session)
    with TestClient(app) as client:
        first = client.post("/ask", json={"question": "Budget?"}).json()
        assert "is a call ID" in first["tool_calls"][0]["error"]
        second = client.post("/ask", json={"question": "Budget?"}).json()
        assert second["tool_calls"][0]["error"] is None
    assert counting.opened == 1


def test_persistent_startup_failure_is_reported_as_503(db_path):
    counting = Counting(db_path, fail_first=99)
    app, _ = app_with(db_path, counting)
    with TestClient(app) as client:
        failed = client.post("/ask", json={"question": "Budget?"})
        assert failed.status_code == 503
        assert failed.json()["detail"].startswith("MCP server unavailable (FileNotFoundError)")
        assert client.get("/health").json()["mcp"] == "error (FileNotFoundError)"
        assert client.get("/calls").status_code == 200  # the rest of the API keeps working


def test_transient_startup_failure_is_retried_on_the_next_request(db_path):
    counting = Counting(db_path, fail_first=1)  # the startup attempt fails
    app, session = app_with(db_path, counting)
    with TestClient(app) as client:
        assert client.post("/ask", json={"question": "Budget?"}).status_code == 200
        assert client.post("/ask", json={"question": "Budget?"}).status_code == 200
    assert (counting.attempts, counting.opened, session.starts) == (2, 1, 1)


def test_missing_groq_key_starts_no_extra_mcp_work(db_path, monkeypatch):
    counting = Counting(db_path)
    session = PersistentSession(counting.connect)
    monkeypatch.setenv("GROQ_API_KEY", "")
    app = api.create_app(db_path, api.mcp_agent_runner(session), session=session)
    with TestClient(app) as client:
        response = client.post("/ask", json={"question": "Budget?"})
        assert response.status_code == 503 and "GROQ_API_KEY" in response.json()["detail"]
    assert counting.opened <= 1  # only the startup session, never one per request


def test_concurrent_requests_share_one_session(db_path):
    counting = Counting(db_path)

    async def scenario():
        session = PersistentSession(counting.connect)
        clients = await asyncio.gather(*(session.get() for _ in range(10)))
        results = await asyncio.gather(*(c.call_tool("get_funding_call", {"topic_id": TOPIC}) for c in clients))
        await session.close()
        return clients, results

    clients, results = asyncio.run(scenario())
    assert len({id(c) for c in clients}) == 1 and not any(r.is_error for r in results)
    assert (counting.opened, counting.closed) == (1, 1)


def test_unavailable_session_raises_a_clear_error(db_path):
    async def scenario():
        session = PersistentSession(Counting(db_path, fail_first=99).connect)
        with pytest.raises(SessionUnavailable, match="FileNotFoundError"):
            await session.get()
        return session.status()

    assert asyncio.run(scenario()) == "error (FileNotFoundError)"


def test_single_process_site_forwards_the_api_lifespan(db_path, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>GrantPilot AI</title>", encoding="utf-8")
    counting = Counting(db_path)
    app, _ = app_with(db_path, counting)
    with TestClient(serve.create_site(dist, db_path, api=app)) as site:
        assert site.post("/api/ask", json={"question": "Budget?"}).status_code == 200
        assert site.get("/api/health").json()["mcp"] == "ready"
    assert (counting.opened, counting.closed) == (1, 1)


def test_document_search_loads_model_and_index_once_under_concurrency(monkeypatch):
    import grantpilot.embeddings
    import grantpilot.hybrid
    import grantpilot.index

    loads = []
    barrier = threading.Barrier(4)

    def slow_load():
        loads.append("model")
        time.sleep(0.05)  # widen the race window: without the lock, every thread would load
        return object()

    monkeypatch.setattr(grantpilot.index, "connect", lambda settings: object())
    monkeypatch.setattr(grantpilot.hybrid.HybridIndex, "from_collection", classmethod(lambda cls, c, n: object()))
    monkeypatch.setattr(grantpilot.embeddings, "load_embedder", slow_load)
    monkeypatch.setattr(grantpilot.hybrid, "hybrid_search", lambda *a, **k: [])
    search = mcp_server.qdrant_document_search()

    def call():
        barrier.wait()
        search("page limit", 3)

    threads = [threading.Thread(target=call) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert loads == ["model"]


def test_real_mcp_subprocess_is_reused(db_path):
    """Integration: the real MCP server in a subprocess (catalog tools; no Qdrant or MiniLM needed)."""
    async def scenario():
        session = PersistentSession(lambda: Client(server_parameters(db_path)))
        first = await session.get()
        bad = await first.call_tool("get_funding_call", {"topic_id": "HORIZON-X"})
        clients = [await session.get() for _ in range(6)]
        results = await asyncio.gather(*(
            c.call_tool("get_funding_call", {"topic_id": t}) for c, t in zip(clients, (TOPIC, OTHER) * 3)))
        same = (await session.get()) is first
        await session.close()
        return bad, results, same, session

    bad, results, same, session = asyncio.run(scenario())
    assert bad.is_error and not any(r.is_error for r in results)
    assert same and session.starts == 1 and session.status() == "stopped"


def test_server_subprocess_receives_qdrant_settings_but_not_the_groq_key(monkeypatch, tmp_path):
    monkeypatch.setenv("QDRANT_URL", "http://127.0.0.1:6333")
    monkeypatch.setenv("GROQ_API_KEY", "not-for-the-server")
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    env = server_parameters(tmp_path / "c.db").env
    assert env["QDRANT_URL"] == "http://127.0.0.1:6333" and "PATH" in env
    assert "GROQ_API_KEY" not in env
    assert env["PYTHON_DOTENV_DISABLED"] == "1"
