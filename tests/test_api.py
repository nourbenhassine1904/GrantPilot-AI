"""FastAPI tests: temporary catalog, real routes, real agent graph over in-memory MCP, no Groq."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from mcp import Client
from mcp.shared.exceptions import MCPError

from grantpilot import api, catalog, mcp_server
from grantpilot.agent import run_agent
from grantpilot.catalog import CallRecord, Evidence

CALL = "HORIZON-CL5-2026-09"
TOPIC, OTHER = f"{CALL}-D4-01", f"{CALL}-D4-03"


def record(topic_id: str, title: str, budget_page: int) -> CallRecord:
    values = {"call_id": CALL, "title": title, "opening_date": "2026-05-05", "deadline": "2026-09-15",
              "indicative_budget": 15.75}
    pages = {"call_id": 31, "title": budget_page, "opening_date": 31, "deadline": 31, "indicative_budget": budget_page}
    evidence = [Evidence(field=f, page=pages[f], quote=f"{f} quote {v}") for f, v in values.items()]
    evidence.append(Evidence(field="requirements", page=190, quote="TRL 4-5 by the end of the project."))
    return CallRecord(topic_id=topic_id, source_document="cluster5.pdf", requirements=[evidence[-1].quote],
                      source_pages=sorted({e.page for e in evidence}), evidence_quotes=evidence, **values)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(path)) as db:
        catalog.save_call(db, record(TOPIC, "Smart buildings", 191))
        catalog.save_call(db, record(OTHER, "Whole life carbon", 195))
    return path


class ScriptedModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def scripted_runner(db_path, *replies):
    """Real LangGraph agent and MCP protocol (in-memory server); only the chat model is scripted."""
    async def runner(question):
        async with Client(mcp_server.create_server(db_path)) as client:
            return await run_agent(client, ScriptedModel(*replies), question)
    return runner


@pytest.fixture
def client(db_path):
    return TestClient(api.create_app(db_path))


def test_health_reports_catalog(client, tmp_path):
    assert client.get("/health").json() == {"status": "ok", "catalog": True, "mcp": "stopped"}  # lifespan not run
    assert TestClient(api.create_app(tmp_path / "absent.db")).get("/health").json()["catalog"] is False


def test_search_returns_sources_and_field_pages(client):
    body = client.get("/calls", params={"keyword": "smart"}).json()
    assert body["count"] == 1
    (hit,) = body["results"]
    assert hit["topic_id"] == TOPIC and hit["source_document"] == "cluster5.pdf"
    assert hit["source_pages"] == [31, 190, 191]
    assert hit["field_pages"]["opening_date"] == [31] and hit["field_pages"]["indicative_budget"] == [191]
    assert "evidence_quotes" not in hit
    assert client.get("/calls", params={"deadline_to": "2026-12-31"}).json()["count"] == 2
    assert client.get("/calls", params={"keyword": "no such topic"}).json() == {"count": 0, "results": []}


def test_action_type_does_not_match_research_suffix(db_path, client):
    ia = "Innovation Actions"
    ria = "Research and Innovation Actions"
    with closing(catalog.open_catalog(db_path)) as db:
        for topic, action in [(TOPIC, ria), (OTHER, ia), ("C", ia), ("D", ia)]:
            call = CALL if topic in (TOPIC, OTHER) else "OTHER"
            catalog.save_call(db, CallRecord(
                topic_id=topic, call_id=call, action_type=action, source_document="cluster5.pdf",
                source_pages=[31], evidence_quotes=[
                    Evidence(field="action_type", page=31, quote=action),
                    Evidence(field="call_id", page=31, quote=call),
                ],
            ))

    for params, count in [
        ({}, 4), ({"action_type": ia}, 3), ({"action_type": ria}, 1),
        ({"keyword": CALL}, 2), ({"keyword": CALL, "action_type": ia.lower()}, 1),
    ]:
        data = client.get("/calls", params=params).json()
        assert data["count"] == count
        if count == 1:
            assert data["results"][0]["topic_id"] == (OTHER if "keyword" in params else TOPIC)


def test_search_validates_query_parameters(client):
    assert client.get("/calls", params={"deadline_from": "not-a-date"}).status_code == 422
    assert client.get("/calls", params={"keyword": "x" * 201}).status_code == 422


def test_get_call_returns_evidence_quotes_with_pages(client):
    body = client.get(f"/calls/{TOPIC}").json()
    assert body["indicative_budget"] == 15.75 and body["field_pages"]["indicative_budget"] == [191]
    assert {"field": "requirements", "page": 190, "quote": "TRL 4-5 by the end of the project."} in body["evidence_quotes"]


def test_get_call_unknown_topic_and_call_id(client):
    unknown = client.get("/calls/HORIZON-CL5-2028-01-D4-01")
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Unknown topic in catalog: HORIZON-CL5-2028-01-D4-01"
    call_id = client.get(f"/calls/{CALL}")
    assert call_id.status_code == 404 and f"{CALL} is a call ID, not a topic ID" in call_id.json()["detail"]


def test_compare_with_field_pages_and_errors(client):
    body = client.post("/calls/compare", json={"topic_ids": [TOPIC, OTHER]}).json()
    assert body["title"] == {TOPIC: "Smart buildings", OTHER: "Whole life carbon"}
    assert body["field_pages"][OTHER]["indicative_budget"] == [195]
    assert client.post("/calls/compare", json={"topic_ids": [TOPIC]}).status_code == 422
    assert client.post("/calls/compare", json={"topic_ids": [TOPIC, TOPIC]}).status_code == 400
    missing = client.post("/calls/compare", json={"topic_ids": [TOPIC, "HORIZON-X"]})
    assert missing.status_code == 404 and "Unknown topic in catalog: HORIZON-X" in missing.json()["detail"]


def test_catalog_routes_report_a_missing_catalog_without_creating_it(tmp_path):
    absent = tmp_path / "absent.db"
    client = TestClient(api.create_app(absent))
    assert client.get("/calls").status_code == 503
    assert client.post("/ask", json={"question": "Which topics?"}).status_code == 503
    assert not absent.exists()


def test_ask_returns_answer_tools_sources_and_warnings(db_path):
    runner = scripted_runner(
        db_path,
        AIMessage(content="", tool_calls=[{"name": "get_funding_call", "args": {"topic_id": TOPIC}, "id": "1"}]),
        AIMessage(content=f"The total indicative budget is EUR 15.75 million ({TOPIC}, p. 191)."),
    )
    body = TestClient(api.create_app(db_path, runner)).post("/ask", json={"question": "Budget?"}).json()
    assert body["answer"].endswith(f"({TOPIC}, p. 191).")
    assert body["tool_calls"] == [{"tool": "get_funding_call", "arguments": {"topic_id": TOPIC}, "error": None,
                                   "summary": f"Topic {TOPIC}: 6 evidence quote(s)."}]
    assert {"topic_id": TOPIC, "document": "cluster5.pdf", "pages": [191], "field": "indicative_budget",
            "quote": "indicative_budget quote 15.75"} in body["sources"]
    assert body["warnings"] == {"unverified_topic_ids": [], "missing_page_citation": False, "invalid_citations": [],
                                "stopped": None, "unsourced_specifics": False,
                                "citation_problems": []}


def test_ask_flags_answers_without_pages_and_invented_ids(db_path):
    runner = scripted_runner(
        db_path,
        AIMessage(content="", tool_calls=[{"name": "search_funding_calls", "args": {"keyword": "smart"}, "id": "1"}]),
        AIMessage(content="See HORIZON-CL5-2099-01-D9-99 for details."),
    )
    body = TestClient(api.create_app(db_path, runner)).post("/ask", json={"question": "Topics?"}).json()
    assert body["warnings"] == {"unverified_topic_ids": ["HORIZON-CL5-2099-01-D9-99"], "missing_page_citation": True,
                                "invalid_citations": [], "stopped": None, "unsourced_specifics": False,
                                "citation_problems": []}


def test_ask_validation_and_missing_groq_key(db_path, monkeypatch):
    client = TestClient(api.create_app(db_path))  # default runner: Groq + MCP subprocess
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "   "}).status_code == 422
    monkeypatch.setenv("GROQ_API_KEY", "")  # no Groq call can happen
    response = client.post("/ask", json={"question": "Which topics close before 2027?"})
    assert response.status_code == 503 and "GROQ_API_KEY" in response.json()["detail"]


def test_model_configuration_is_not_echoed(db_path):
    async def fail(question):
        raise ValueError("private configuration detail")
    response = TestClient(api.create_app(db_path, agent_runner=fail)).post("/ask", json={"question": "test"})
    assert response.status_code == 503 and "private configuration detail" not in response.text


def test_ask_upstream_failure_is_reported_without_details(db_path):
    async def failing(question):
        raise OSError("secret upstream detail")
    response = TestClient(api.create_app(db_path, failing)).post("/ask", json={"question": "q?"})
    assert response.status_code == 502 and response.json()["detail"] == "Agent failed (OSError)."


REAL_DB = api.DEFAULT_DB


@pytest.mark.skipif(not REAL_DB.is_file(), reason="run: python -m grantpilot catalog import")
def test_real_catalog_pages_through_the_api():
    client = TestClient(api.create_app(REAL_DB))
    (topic,) = client.get("/calls", params={"keyword": "HORIZON-CL5-2027-02"}).json()["results"]
    assert topic["opening_date"] == "2026-12-03" and topic["field_pages"]["opening_date"] == [39]
    record = client.get("/calls/HORIZON-CL5-2026-09-D4-01").json()
    assert record["field_pages"]["indicative_budget"] == [191]


# --- CORS (production preparation) ---------------------------------------------------------

def test_cors_allows_configured_origins_only(db_path, monkeypatch):
    client = TestClient(api.create_app(db_path, cors_origins=["http://localhost:5173"]))
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers
    preflight = client.options("/ask", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                                                "Access-Control-Request-Headers": "content-type"})
    assert preflight.status_code == 200

    monkeypatch.setenv("GRANTPILOT_CORS_ORIGINS", "https://grantpilot.example, https://other.example")
    assert api.cors_origins_from_env() == ["https://grantpilot.example", "https://other.example"]
    monkeypatch.setenv("GRANTPILOT_CORS_ORIGINS", "")
    assert api.cors_origins_from_env() == []  # explicitly disabled
    monkeypatch.delenv("GRANTPILOT_CORS_ORIGINS")
    assert api.cors_origins_from_env() == list(api.DEV_ORIGINS)


def test_ask_exposes_steps_citations_and_rule_based_confidence(db_path):
    runner = scripted_runner(
        db_path,
        AIMessage(content="", tool_calls=[{"name": "get_funding_call", "args": {"topic_id": TOPIC}, "id": "1"}]),
        AIMessage(content=f"Budget EUR 15.75 million ({TOPIC}, p. 191); opening ({TOPIC}, p. 999)."),
    )
    body = TestClient(api.create_app(db_path, runner)).post("/ask", json={"question": "Budget?"}).json()
    assert body["citations"] == [{"ref": TOPIC, "page": 191, "valid": True}, {"ref": TOPIC, "page": 999, "valid": False}]
    assert body["warnings"]["invalid_citations"] == [f"{TOPIC} p.999"]
    assert body["confidence"]["level"] == "partial" and "not a probability" in body["confidence"]["note"]
    assert [s["kind"] for s in body["steps"]] == ["question", "model", "tool", "model", "check"]
    assert body["model_calls"] == 2


@pytest.mark.parametrize("error", [
    ExceptionGroup("task group", [RuntimeError("MCP subprocess exited")]),
    MCPError(code=-32603, message="session closed"),
])
def test_ask_maps_mcp_failures_to_502(db_path, error):
    async def failing(question):
        raise error
    response = TestClient(api.create_app(db_path, failing)).post("/ask", json={"question": "q?"})
    assert response.status_code == 502 and response.json()["detail"] == f"Agent failed ({type(error).__name__})."


def test_ask_turns_an_invalid_tool_call_into_a_controlled_answer_not_a_502(db_path):
    class BadRequestError(Exception):
        pass

    class Failing(ScriptedModel):
        async def ainvoke(self, messages):
            raise BadRequestError("Error code: 400 - {'code': 'tool_use_failed'}")

    async def runner(question):
        async with Client(mcp_server.create_server(db_path)) as client:
            return await run_agent(client, Failing(), question)
    response = TestClient(api.create_app(db_path, runner)).post("/ask", json={"question": "Success rate 2025?"})
    body = response.json()
    assert response.status_code == 200 and body["answer"].startswith("The information was not found")
    assert "tool schema" in body["warnings"]["stopped"] and body["confidence"]["level"] == "insufficient"


def test_offline_blocks_even_a_configured_runner(db_path, monkeypatch):
    monkeypatch.setenv("GRANTPILOT_MODE", "offline")

    async def forbidden(question):
        pytest.fail("Offline requests must never reach the model")

    client = TestClient(api.create_app(db_path, forbidden))
    assert client.get("/health").json()["generation"] == "offline"
    assert client.get("/calls").json()["count"] == 2
    result = client.post("/ask", json={"question": "Budget?"})
    assert result.status_code == 503 and "disabled" in result.json()["detail"]


def test_live_preflight_and_mcp_isolation(db_path, monkeypatch):
    from grantpilot.mcp_client import server_parameters

    monkeypatch.setenv("GRANTPILOT_MODE", "live")
    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "dummy")
    model = ScriptedModel()
    monkeypatch.setattr(api, "default_model", lambda: model)
    client = TestClient(api.create_app(db_path))
    assert client.get("/health").json()["generation"] == "live"
    env = server_parameters(db_path).env
    assert env["PYTHON_DOTENV_DISABLED"] == "1" and "GROQ_API_KEY" not in env


def test_invalid_live_configuration_is_redacted(db_path, monkeypatch):
    monkeypatch.setenv("GRANTPILOT_MODE", "live")

    def invalid():
        raise ValueError("private detail")

    monkeypatch.setattr(api, "default_model", invalid)
    with pytest.raises(RuntimeError, match="Live configuration") as exc:
        api.create_app(db_path)
    assert "private detail" not in str(exc.value)
