"""MCP server and client tests: temporary catalog, no PDF, no Qdrant, no Groq key."""

import asyncio
from contextlib import closing

import pytest
from langchain_core.messages import AIMessage
from mcp import Client

from grantpilot import catalog, mcp_client, mcp_server
from grantpilot.catalog import CallRecord, Evidence
from grantpilot.config import Settings

TOPIC = "HORIZON-CL5-2026-09-D4-01"
OTHER = "HORIZON-CL5-2027-05-D4-06"


def stored(topic_id: str, title: str, deadline: str, budget: float) -> CallRecord:
    values = {"title": title, "deadline": deadline, "indicative_budget": budget}
    evidence = [Evidence(field=f, page=7, quote=str(v)) for f, v in values.items()]
    evidence.append(Evidence(field="requirements", page=8, quote="TRL 4-5 by the end of the project."))
    return CallRecord(
        topic_id=topic_id, source_document="cluster5.pdf", requirements=[evidence[-1].quote],
        source_pages=[7, 8], evidence_quotes=evidence, **values,
    )


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(path)) as db:
        catalog.save_call(db, stored(TOPIC, "Smart buildings", "2026-09-15", 15.75))
        catalog.save_call(db, stored(OTHER, "Waste heat of IT rooms", "2027-09-15", 15.75))
    return path


def with_client(server, action):
    async def run():
        async with Client(server) as client:
            return await action(client)
    return asyncio.run(run())


def test_server_starts_over_stdio_and_serves_real_calls(db_path):
    async def action(client):
        names = [tool.name for tool in (await client.list_tools()).tools]
        found = mcp_client.tool_output(await client.call_tool("search_funding_calls", {"keyword": "smart"}))
        return names, found
    names, found = with_client(mcp_client.server_parameters(db_path), action)
    assert names == ["search_funding_calls", "get_funding_call", "compare_funding_calls", "check_eligibility",
        "list_required_documents", "search_documents"]
    assert [call["topic_id"] for call in found] == [TOPIC]
    assert found[0]["source_pages"] == [7, 8] and "evidence_quotes" not in found[0]


def test_server_and_client_refuse_a_missing_catalog(tmp_path, capsys):
    missing = str(tmp_path / "absent.db")
    assert mcp_server.main(["--db", missing]) == 1
    assert mcp_client.main(["--db", missing]) == 1
    assert capsys.readouterr().err.count("catalog not found") == 2
    assert not (tmp_path / "absent.db").exists()


def test_tool_schemas_and_parameters(db_path):
    tools = with_client(mcp_server.create_server(db_path), lambda c: c.list_tools()).tools
    schemas = {tool.name: tool.input_schema for tool in tools}
    assert all(tool.description for tool in tools)
    search = schemas["search_funding_calls"]
    assert set(search["properties"]) == {
        "keyword", "programme", "domain", "action_type", "deadline_from", "deadline_to",
    }
    assert not search.get("required")
    assert schemas["get_funding_call"]["required"] == ["topic_id"]
    compare = schemas["compare_funding_calls"]
    assert compare["required"] == ["topic_ids"]
    assert compare["properties"]["topic_ids"]["minItems"] == 2


def test_existing_topic_unknown_topic_empty_search_and_comparison(db_path):
    async def action(client):
        call = lambda name, args: client.call_tool(name, args)
        return [mcp_client.tool_output(r) for r in [
            await call("get_funding_call", {"topic_id": TOPIC}),
            await call("get_funding_call", {"topic_id": "HORIZON-UNKNOWN"}),
            await call("search_funding_calls", {"keyword": "no such keyword"}),
            await call("search_funding_calls", {"deadline_to": "2026-12-31"}),
            await call("compare_funding_calls", {"topic_ids": [TOPIC, OTHER]}),
            await call("compare_funding_calls", {"topic_ids": [TOPIC]}),
        ]]
    record, unknown, empty, dated, compared, too_few = with_client(mcp_server.create_server(db_path), action)
    assert record["topic_id"] == TOPIC and record["indicative_budget"] == 15.75
    assert record["requirements"] == ["TRL 4-5 by the end of the project."]
    assert {"field": "requirements", "page": 8, "quote": record["requirements"][0]} in record["evidence_quotes"]
    assert unknown == {"error": "Error executing tool get_funding_call: Unknown topic in catalog: HORIZON-UNKNOWN"}
    assert empty == []
    assert [call["topic_id"] for call in dated] == [TOPIC]
    assert compared["deadline"] == {TOPIC: "2026-09-15", OTHER: "2027-09-15"}
    assert "at least 2" in too_few["error"]


class FakeToolModel:
    """Stands in for ChatGroq: records the offered tools and picks one."""

    def __init__(self, tool_calls):
        self.tool_calls, self.offered = tool_calls, None

    def bind_tools(self, tools):
        self.offered = tools
        return self

    async def ainvoke(self, messages):
        return AIMessage(content="", tool_calls=self.tool_calls)


def test_llm_choice_is_executed_through_mcp(db_path):
    model = FakeToolModel([{"name": "get_funding_call", "args": {"topic_id": OTHER}, "id": "1"}])
    _text, calls = with_client(
        mcp_server.create_server(db_path),
        lambda client: mcp_client.ask_with_tools(client, "Tell me about waste heat", model),
    )
    assert [tool["function"]["name"] for tool in model.offered] == [
        "search_funding_calls", "get_funding_call", "compare_funding_calls", "check_eligibility",
        "list_required_documents", "search_documents",
    ]
    assert model.offered[1]["function"]["parameters"]["required"] == ["topic_id"]
    assert calls[0]["tool"] == "get_funding_call"
    assert calls[0]["result"]["title"] == "Waste heat of IT rooms"


def test_llm_without_tool_choice_runs_nothing(db_path):
    _text, calls = with_client(
        mcp_server.create_server(db_path),
        lambda client: mcp_client.ask_with_tools(client, "Hello", FakeToolModel([])),
    )
    assert calls == []


def test_ask_requires_a_groq_key_but_demo_does_not():
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        mcp_client.groq_model(Settings(groq_api_key=None))


# --- field_pages: page of each field's evidence (Mission 09, dat-04 cited p.38 for p.39) ----

REAL_DB = mcp_server.DEFAULT_DB
real_catalog = pytest.mark.skipif(not REAL_DB.is_file(), reason="run: python -m grantpilot catalog import")


def test_field_pages_come_only_from_recorded_evidence():
    record = CallRecord(
        topic_id="T", source_document="wp.pdf", call_id="C", opening_date="2026-12-03",
        requirements=["Rule A.", "Rule B."], source_pages=[38, 39, 109, 172],
        evidence_quotes=[
            Evidence(field="call_id", page=38, quote="C Overview of this call"),
            Evidence(field="opening_date", page=39, quote="Opening: 03 Dec 2026"),
            Evidence(field="requirements", page=172, quote="Rule A."),
            Evidence(field="requirements", page=109, quote="Rule B."),
        ],
    )
    assert mcp_server.field_pages(record) == {"call_id": [38], "opening_date": [39], "requirements": [109, 172]}
    assert "deadline" not in mcp_server.field_pages(record)  # no evidence, no invented page


def test_search_and_compare_expose_field_pages(db_path):
    async def action(client):
        found = mcp_client.tool_output(await client.call_tool("search_funding_calls", {"keyword": "smart"}))
        compared = mcp_client.tool_output(await client.call_tool("compare_funding_calls", {"topic_ids": [TOPIC, OTHER]}))
        return found, compared
    found, compared = with_client(mcp_server.create_server(db_path), action)
    assert found[0]["field_pages"] == {"title": [7], "deadline": [7], "indicative_budget": [7], "requirements": [8]}
    assert found[0]["source_pages"] == [7, 8] and "evidence_quotes" not in found[0]
    assert compared["field_pages"][OTHER]["deadline"] == [7]
    assert set(compared["field_pages"]) == {TOPIC, OTHER}


def search_real(keyword: str) -> list[dict]:
    return with_client(mcp_server.create_server(REAL_DB), lambda c: c.call_tool(
        "search_funding_calls", {"keyword": keyword})).structured_content["result"]


@real_catalog
def test_dat04_opening_date_is_proved_on_page_39_not_38():
    (topic,) = search_real("HORIZON-CL5-2027-02")
    assert topic["opening_date"] == "2026-12-03"
    assert topic["field_pages"]["opening_date"] == [39]
    # p.38 is listed in source_pages, but it only proves the call ID.
    assert 38 in topic["source_pages"] and 38 not in topic["field_pages"]["opening_date"]
    assert topic["field_pages"]["call_id"] == [38]


@real_catalog
def test_dat06_budget_page_191_and_dat02_opening_page_31_are_kept():
    by_id = {t["topic_id"]: t for t in search_real("HORIZON-CL5-2026-09")}
    assert by_id["HORIZON-CL5-2026-09-D4-01"]["field_pages"]["indicative_budget"] == [191]
    assert {t["field_pages"]["opening_date"][0] for t in by_id.values()} == {31}


def test_agent_prompt_no_longer_allows_any_source_page():
    from grantpilot import agent
    assert "or of source_pages" not in agent.SYSTEM
    assert "field_pages" in agent.SYSTEM and "Never cite a page only" in agent.SYSTEM
    assert "(topic_id, p. N)" in agent.SYSTEM
