"""LangGraph agent tests with a scripted chat model: no Groq key, temporary catalog."""

import asyncio
import json
from contextlib import closing

import pytest
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from mcp import Client

from grantpilot import agent, catalog, mcp_client, mcp_server
from grantpilot.catalog import CallRecord, Evidence

TOPIC = "HORIZON-CL5-2026-09-D4-01"
QUOTE = "Activities are expected to achieve TRL 4-5 by the end of the project."


@pytest.fixture
def db_path(tmp_path):
    values = {"title": "Smart buildings", "deadline": "2026-09-15", "indicative_budget": 15.75}
    evidence = [Evidence(field=f, page=191, quote=str(v)) for f, v in values.items()]
    evidence.append(Evidence(field="requirements", page=191, quote=QUOTE))
    path = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(path)) as db:
        catalog.save_call(db, CallRecord(
            topic_id=TOPIC, source_document="cluster5.pdf", requirements=[QUOTE],
            source_pages=[191], evidence_quotes=evidence, **values,
        ))
    return path


class ScriptedModel:
    """Chat model double: returns scripted replies and records every prompt it receives."""

    def __init__(self, *replies: AIMessage):
        self.replies, self.prompts, self.tools = list(replies), [], None

    def bind_tools(self, tools):
        self.tools = tools
        return self

    async def ainvoke(self, messages):
        self.prompts.append(messages)
        return self.replies.pop(0)


def call(name: str, **args) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call-{name}"}])


def run(server, model, question="question"):
    async def go():
        async with Client(server) as client:
            return await agent.run_agent(client, model, question)
    return asyncio.run(go())


def test_direct_answer_without_tools(db_path):
    model = ScriptedModel(AIMessage(content="TRL measures technology maturity."))
    result = run(mcp_server.create_server(db_path), model, "What is a TRL?")
    assert result.answer == "TRL measures technology maturity."
    assert result.tool_calls == [] and result.sources == []
    assert len(model.prompts) == 1 and isinstance(model.prompts[0][0], SystemMessage)
    assert [t["function"]["name"] for t in model.tools] == [
        "search_funding_calls", "get_funding_call", "compare_funding_calls", "check_eligibility",
        "list_required_documents", "search_documents",
    ]


def test_tool_result_is_returned_to_the_model_before_the_final_answer(db_path):
    model = ScriptedModel(call("get_funding_call", topic_id=TOPIC), AIMessage(content=f"{TOPIC}: TRL 4-5 (p.191)."))
    result = run(mcp_server.create_server(db_path), model)
    assert result.tool_calls == [{"tool": "get_funding_call", "arguments": {"topic_id": TOPIC}, "error": None,
                                  "summary": f"Topic {TOPIC}: 4 evidence quote(s)."}]
    tool_message = model.prompts[1][-1]  # second model turn sees the real MCP result
    assert isinstance(tool_message, ToolMessage) and tool_message.status == "success"
    returned = json.loads(tool_message.content)
    assert returned["topic_id"] == TOPIC and returned["requirements"] == [QUOTE]
    assert result.answer == f"{TOPIC}: TRL 4-5 (p.191)."
    assert result.unverified_ids == []


def test_citations_and_pages_are_kept_from_tool_results(db_path):
    model = ScriptedModel(
        AIMessage(content="", tool_calls=[
            {"name": "search_funding_calls", "args": {"keyword": "smart"}, "id": "a"},
            {"name": "get_funding_call", "args": {"topic_id": TOPIC}, "id": "b"},
        ]),
        AIMessage(content="Done."),
    )
    result = run(mcp_server.create_server(db_path), model)
    assert [c["tool"] for c in result.tool_calls] == ["search_funding_calls", "get_funding_call"]
    assert {"topic_id": TOPIC, "document": "cluster5.pdf", "pages": [191]} in result.sources
    assert {"topic_id": TOPIC, "document": "cluster5.pdf", "pages": [191],
            "field": "requirements", "quote": QUOTE} in result.sources
    rendered = agent.render("q", result)
    assert f'{TOPIC} | cluster5.pdf p.191 | requirements: "{QUOTE}"' in rendered


def test_mcp_error_is_reported_to_the_model_and_the_user(db_path):
    model = ScriptedModel(call("get_funding_call", topic_id="HORIZON-UNKNOWN"),
                          AIMessage(content="This topic is not in the catalog."))
    result = run(mcp_server.create_server(db_path), model)
    tool_message = model.prompts[1][-1]
    assert tool_message.status == "error" and "Unknown topic in catalog" in tool_message.content
    assert "Unknown topic in catalog" in result.tool_calls[0]["error"]
    assert result.sources == []
    assert "ERROR: " in agent.render("q", result)


def test_invented_topic_ids_are_flagged_and_unicode_hyphens_normalised(db_path):
    invented = "HORIZON-CL5-2099-01-D9-99"
    model = ScriptedModel(
        call("search_funding_calls", keyword="hydrogen"),
        AIMessage(content=f"See {invented} and HORIZON‑CL5‑2026‑09‑D4‑01."),
    )
    result = run(mcp_server.create_server(db_path), model)
    assert json.loads(model.prompts[1][-1].content) == []  # the model was told: no match
    assert TOPIC in result.answer  # U+2011 restored to "-"
    assert result.unverified_ids == sorted([invented, TOPIC])  # neither was returned by a tool
    assert f"WARNING: topic IDs not returned by any tool: {TOPIC}, {invented}" in agent.render("q", result)


def test_system_prompt_forbids_invention_and_eligibility_claims():
    assert "Never invent topic IDs, criteria, dates or budgets" in agent.SYSTEM
    assert "say so explicitly" in agent.SYSTEM
    assert "Never state that a user or organisation is eligible" in agent.SYSTEM


def test_integration_graph_with_real_stdio_mcp_server(db_path):
    model = ScriptedModel(call("search_funding_calls", deadline_to="2026-12-31"),
                          AIMessage(content=f"{TOPIC} closes on 2026-09-15."))
    result = run(mcp_client.server_parameters(db_path), model)  # real subprocess over stdio
    assert result.sources == [{"topic_id": TOPIC, "document": "cluster5.pdf", "pages": [191]}]
    assert result.unverified_ids == []


def test_cli_rejects_missing_catalog_and_empty_question(tmp_path, capsys):
    assert agent.main(["Which topics?", "--db", str(tmp_path / "absent.db")]) == 1
    assert agent.main(["  "]) == 1
    err = capsys.readouterr().err
    assert "catalog not found" in err and "must not be empty" in err


# --- regressions from the agent benchmark (dat-02, dat-04, dat-06) -----------------------

CALL = "HORIZON-CL5-2026-09"


@pytest.fixture
def call_db(tmp_path):
    """One topic of call HORIZON-CL5-2026-09, with cited call ID, opening date and budget."""
    values = {"call_id": CALL, "opening_date": "2026-05-05", "indicative_budget": 15.75}
    quotes = {"call_id": f"{CALL} Overview of this call", "opening_date": "Opening: 05 May 2026",
              "indicative_budget": "The total indicative budget for the topic is EUR 15.75 million."}
    pages = {"call_id": 31, "opening_date": 31, "indicative_budget": 191}
    path = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(path)) as db:
        catalog.save_call(db, CallRecord(
            topic_id=TOPIC, source_document="cluster5.pdf", source_pages=[31, 191],
            evidence_quotes=[Evidence(field=f, page=pages[f], quote=quotes[f]) for f in values], **values,
        ))
    return path


def test_call_id_passed_to_get_funding_call_now_points_to_the_right_tool(call_db):
    """dat-02/dat-04: the model sent a call ID to get_funding_call and gave up on 'Unknown topic'."""
    model = ScriptedModel(
        call("get_funding_call", topic_id=CALL),  # the observed mistake
        call("search_funding_calls", keyword=CALL),  # recovery the error message now suggests
        AIMessage(content=f"Call {CALL} opens on 05 May 2026 ({TOPIC}, p. 31)."),
    )
    result = run(mcp_server.create_server(call_db), model, f"When does call {CALL} open?")
    hint = model.prompts[1][-1]
    assert hint.status == "error"
    assert f"{CALL} is a call ID, not a topic ID. Topics of this call: {TOPIC}." in hint.content
    assert f"search_funding_calls(keyword='{CALL}')" in hint.content
    assert json.loads(model.prompts[2][-1].content)[0]["opening_date"] == "2026-05-05"
    assert [c["tool"] for c in result.tool_calls] == ["get_funding_call", "search_funding_calls"]
    assert result.tool_calls[1]["error"] is None and not result.missing_page_citation


def test_prompt_and_tool_descriptions_separate_call_and_topic_ids(call_db):
    assert "get_funding_call accepts topic IDs only" in agent.SYSTEM
    assert "use search_funding_calls with the call ID" in agent.SYSTEM
    model = ScriptedModel(AIMessage(content="ok"))
    run(mcp_server.create_server(call_db), model)
    specs = {t["function"]["name"]: t["function"] for t in model.tools}
    assert "not a call ID" in specs["get_funding_call"]["parameters"]["properties"]["topic_id"]["description"]
    assert "call ID" in specs["search_funding_calls"]["parameters"]["properties"]["keyword"]["description"]


def test_answer_citing_json_keys_instead_of_pages_is_flagged(call_db):
    """dat-06: correct budget, but cited as JSON keys with no PDF page (verbatim observed answer)."""
    observed = (f"The total indicative budget for topic **{TOPIC}** is **EUR 15.75 million**"
                f"【{TOPIC}:indicative_budget】【{TOPIC}:evidence_quotes:3】.")
    result = run(mcp_server.create_server(call_db),
                 ScriptedModel(call("get_funding_call", topic_id=TOPIC), AIMessage(content=observed)))
    assert result.missing_page_citation
    assert "WARNING: the answer cites no PDF page" in agent.render("q", result)
    assert "Never cite JSON field names" in agent.SYSTEM and "(topic_id, p. N)" in agent.SYSTEM

    cited = run(mcp_server.create_server(call_db), ScriptedModel(
        call("get_funding_call", topic_id=TOPIC), AIMessage(content=f"EUR 15.75 million ({TOPIC}, p. 191).")))
    assert not cited.missing_page_citation
    assert "cites no PDF page" not in agent.render("q", cited)


def test_cautious_answers_without_evidence_are_not_flagged(call_db):
    unknown = run(mcp_server.create_server(call_db), ScriptedModel(
        call("get_funding_call", topic_id="HORIZON-CL5-2028-01-D4-01"),
        AIMessage(content="This topic is not in the catalog.")))
    assert unknown.sources == [] and not unknown.missing_page_citation
    assert "Unknown topic in catalog: HORIZON-CL5-2028-01-D4-01" in unknown.tool_calls[0]["error"]
    direct = run(mcp_server.create_server(call_db), ScriptedModel(AIMessage(content="TRL measures maturity.")))
    assert not direct.missing_page_citation


def test_native_bracket_citations_are_rewritten_to_the_required_format(call_db):
    """Mission 09 dat-04: the model wrote 【topic, p. 39】 although (topic_id, p. N) is required."""
    observed = f"The call opens on **3 December 2026** (opening_date: 2026-12-03)【{TOPIC}, p. 31】."
    result = run(mcp_server.create_server(call_db), ScriptedModel(
        call("search_funding_calls", keyword=CALL), AIMessage(content=observed)))
    assert f"({TOPIC}, p. 31)" in result.answer and "【" not in result.answer
    # Brackets without a page citation are left as they are (nothing is invented).
    other = run(mcp_server.create_server(call_db), ScriptedModel(AIMessage(content="See 【note】.")))
    assert other.answer == "See 【note】."


# --- documents tool, page verification, steps and confidence (quality mission) -------------

PASSAGE = {"document": "general_annexes.pdf", "page": 31, "chunk_id": "c31",
           "text": "Innovation action: 70% (except for non-profit legal entities, where a rate of up to 100% applies)"}


def documents_server(db_path, passages=(PASSAGE,)):
    return mcp_server.create_server(db_path, document_search=lambda query, top_k: list(passages)[:top_k])


def test_document_passages_become_cited_sources(db_path):
    model = ScriptedModel(call("search_documents", query="funding rate innovation action"),
                          AIMessage(content="The maximum rate is 70% (general_annexes.pdf, p. 31)."))
    result = run(documents_server(db_path), model, "What is the maximum funding rate for an IA?")
    assert result.sources == [{"topic_id": None, "document": "general_annexes.pdf", "pages": [31],
                               "field": "passage", "quote": PASSAGE["text"]}]
    assert result.citations == [{"ref": "general_annexes.pdf", "page": 31, "valid": True}]
    assert result.confidence == "high" and result.invalid_citations == []
    assert result.tool_calls[0]["summary"] == "1 passage(s): general_annexes.pdf p.31"


def test_cited_page_outside_the_evidence_is_flagged(db_path):
    """Mission 08 dat-04 pattern: a page that exists for the topic/document but not in the evidence used."""
    model = ScriptedModel(call("get_funding_call", topic_id=TOPIC),
                          AIMessage(content=f"TRL 4-5 ({TOPIC}, p. 191). Budget ({TOPIC}, p. 38)."))
    result = run(mcp_server.create_server(db_path), model)
    assert result.citations == [{"ref": TOPIC, "page": 191, "valid": True}, {"ref": TOPIC, "page": 38, "valid": False}]
    assert result.invalid_citations == [f"{TOPIC} p.38"]
    assert result.confidence == "partial"
    assert any("p.38" in reason for reason in result.confidence_reasons)
    assert f"cited pages not in the returned evidence: {TOPIC} p.38" in agent.render("q", result)


def test_confidence_is_insufficient_without_sources_and_steps_never_contain_reasoning(db_path):
    model = ScriptedModel(call("search_documents", query="Erasmus budget"),
                          AIMessage(content="This is not in the documents."))
    result = run(documents_server(db_path, passages=()), model, "Erasmus+ budget?")
    assert result.confidence == "insufficient" and result.sources == []
    assert [s["kind"] for s in result.steps] == ["question", "model", "tool", "model", "check"]
    assert result.steps[2] == {"kind": "tool", "label": "search_documents", "detail": "No result.",
                               "arguments": {"query": "Erasmus budget"}, "status": "ok"}
    assert result.model_calls == 2
    assert all(set(step) <= {"kind", "label", "detail", "arguments", "status"} for step in result.steps)


def test_document_search_errors_reach_the_model(db_path):
    def down(query, top_k):
        raise ValueError("Document search unavailable (is Qdrant running?): ConnectError")
    model = ScriptedModel(call("search_documents", query="page limit"), AIMessage(content="Search is unavailable."))
    result = run(mcp_server.create_server(db_path, document_search=down), model)
    assert "Document search unavailable" in model.prompts[1][-1].content
    assert result.steps[2]["status"] == "error" and result.confidence == "insufficient"


def test_prompt_routes_rule_questions_to_documents():
    assert "call search_documents" in agent.SYSTEM and "(document, p. N)" in agent.SYSTEM
    assert "Questions unrelated to the catalog may be answered directly" not in agent.SYSTEM
