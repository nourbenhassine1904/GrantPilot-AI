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


def test_unrelated_evidence_cannot_validate_a_contact(db_path):
    model = ScriptedModel(call("get_funding_call", topic_id=TOPIC),
                          AIMessage(content=f"Contact invented@example.org ({TOPIC}, p. 191)."))
    result = run(mcp_server.create_server(db_path), model)
    assert result.sources and result.confidence == "insufficient"
    assert "@" not in result.answer and agent.NOT_FOUND in result.answer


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


# --- P1 stabilisation: MCP arguments, loops, controlled stops (benchmark 2026-11-24) -----------------

def counting_server(db_path):
    """Document search double that records each top_k it receives and returns one off-topic passage."""
    seen = []

    def search(query, top_k):
        seen.append(top_k)
        return [PASSAGE]
    return mcp_server.create_server(db_path, document_search=search), seen


def tool_call(name, call_id, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def test_top_k_above_the_cap_is_accepted_and_reduced_instead_of_rejected(db_path):
    """una-04/oot-0x: the model asked top_k=10 while the schema said le=8, and Groq rejected the whole call."""
    server, seen = counting_server(db_path)
    model = ScriptedModel(tool_call("search_documents", "1", query="evaluators", top_k=10),
                          AIMessage(content="Not found in the documents consulted."))
    result = run(server, model)
    assert seen == [8] and result.tool_calls[0]["error"] is None
    schema = next(t for t in model.tools if t["function"]["name"] == "search_documents")["function"]["parameters"]
    assert schema["properties"]["top_k"]["maximum"] == 50


def test_large_search_results_keep_whole_new_evidence_only(db_path):
    hits = [dict(PASSAGE, page=i, chunk_id=f"id-{i}", text=f"page {i} " + "word " * 240) for i in range(1, 9)]
    server = mcp_server.create_server(db_path, document_search=lambda query, k: hits if query == "first" else
                                      [hits[0], hits[-1]])
    model = ScriptedModel(tool_call("search_documents", "a", query="first", top_k=8),
                          tool_call("search_documents", "b", query="second"),
                          AIMessage(content="Claim (general_annexes.pdf, pp. 1-8)."))
    result = run(server, model)
    first, second = [json.loads(m.content) for m in model.prompts[-1] if isinstance(m, ToolMessage)]
    assert 0 < len(first) < 7 and first == hits[:len(first)]
    assert second == [hits[-1]]
    assert [s["quote"] for s in result.sources] == [h["text"] for h in first + second]
    assert not result.citations[-2]["valid"] and result.confidence == "partial"


def test_repeated_hits_do_not_erase_previous_evidence(db_path):
    server, seen = counting_server(db_path)
    model = ScriptedModel(tool_call("search_documents", "1", query="one"),
                          tool_call("search_documents", "2", query="two"), AIMessage(content="No answer."))
    result = run(server, model)
    assert len(seen) == 2 and len(result.sources) == 1
    assert PASSAGE["chunk_id"] not in model.prompts[-1][-1].content
    assert result.tool_calls[1].get("executed", True)


def test_identical_tool_call_is_not_run_twice(db_path):
    server, seen = counting_server(db_path)
    model = ScriptedModel(tool_call("search_documents", "1", query="page limit"),
                          tool_call("search_documents", "2", query="page limit"),
                          AIMessage(content="Not found."))
    result = run(server, model)
    assert len(seen) == 1
    assert result.tool_calls[1]["summary"] == agent.DUPLICATE_NOTE and result.tool_calls[1]["error"] is None


def test_searches_beyond_the_limit_are_not_run(db_path):
    server, seen = counting_server(db_path)
    model = ScriptedModel(*[tool_call("search_documents", str(i), query=f"query {i}") for i in range(4)],
                          AIMessage(content="Not found."))
    result = run(server, model)
    assert len(seen) == agent.MAX_SEARCHES == 3
    assert result.tool_calls[3]["summary"] == agent.SEARCH_LIMIT_NOTE


class LoopingModel(ScriptedModel):
    """Never stops calling tools (amb-03 pattern)."""

    async def ainvoke(self, messages):
        self.prompts.append(messages)
        return tool_call("get_funding_call", f"c{len(self.prompts)}", topic_id=TOPIC + "x" * len(self.prompts))


def test_step_limit_gives_a_controlled_not_found_answer_and_keeps_the_trace(db_path):
    result = asyncio.run(_run_with(mcp_server.create_server(db_path), LoopingModel(), max_steps=6))
    assert result.answer == agent.NOT_FOUND and result.stopped == "step limit of 6 reached"
    assert result.confidence == "insufficient" and "stopped before answering" in result.confidence_reasons[0]
    assert result.tool_calls and result.steps[-2]["label"] == "Run stopped"


async def _run_with(server, model, **kwargs):
    async with Client(server) as client:
        return await agent.run_agent(client, model, "question", **kwargs)


class BadRequestError(Exception):  # same class name as groq.BadRequestError (matched by name, like the API's)
    pass


class FailingModel(ScriptedModel):
    def __init__(self, error, *replies):
        super().__init__(*replies)
        self.error = error

    async def ainvoke(self, messages):
        if self.replies:
            return await super().ainvoke(messages)
        raise self.error


def test_invalid_tool_call_rejected_by_groq_gives_a_controlled_answer(db_path):
    error = BadRequestError("Error code: 400 - {'code': 'tool_use_failed', 'failed_generation': '...top_k: 10'}")
    server, _ = counting_server(db_path)
    result = run(server, FailingModel(error, tool_call("search_documents", "1", query="success rate")))
    assert result.answer == agent.NOT_FOUND and "tool schema" in result.stopped
    assert [c["tool"] for c in result.tool_calls] == ["search_documents"] and result.confidence == "insufficient"


def test_other_model_errors_still_propagate(db_path):
    with pytest.raises(Exception) as info:  # the MCP client's task group may wrap it in an ExceptionGroup
        run(mcp_server.create_server(db_path), FailingModel(BadRequestError("Error code: 400 - context too long")))
    error = info.value
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    assert isinstance(error, BadRequestError)


def test_specific_details_without_any_tool_are_marked_unverified(db_path):
    """oot-04: an invented e-mail address, answered from memory without a tool."""
    result = run(mcp_server.create_server(db_path),
                 ScriptedModel(AIMessage(content="The NCP e-mail is contact.tunisia@ec.europa.eu")))
    assert result.unsourced_specifics and result.answer.startswith("Unverified:")
    assert "@" not in result.answer and agent.NOT_FOUND in result.answer
    assert result.confidence == "insufficient" and any("unverified" in r for r in result.confidence_reasons)
    plain = run(mcp_server.create_server(db_path), ScriptedModel(AIMessage(content="TRL measures maturity.")))
    assert not plain.unsourced_specifics and plain.answer == "TRL measures maturity."


# --- P1 stabilisation: no invented profile facts in check_eligibility ------------------------------------
# Question texts are the benchmark's own (eval/agent_questions_v2.jsonl); arguments are what Groq sent on 2026-11-24.
ELP01 = "We are an SME established in Russia. Please pre-check whether we can take part in HORIZON-CL5-2026-09-D4-01."
ELP04 = ("We are a public university in Spain and we have no gender equality plan. Run the eligibility pre-check "
         "for HORIZON-CL5-2027-05-D4-06.")
ELP06 = ("We are a French public university with a gender equality plan, in a consortium with partners in Germany and "
         "Spain. We do not use satellite data and we are not controlled by China. Pre-check our eligibility for "
         "HORIZON-CL5-2027-02-D3-24.")


def test_invented_consortium_and_unstated_facts_are_dropped():
    kept, removed = agent.guard_profile({"topic_id": TOPIC, "country": "Russia", "organisation_type": "other",
                                         "consortium_countries": ["Russia"], "has_gender_equality_plan": None}, ELP01)
    assert removed == {"consortium_countries": ["Russia"]}
    assert kept == {"topic_id": TOPIC, "country": "Russia", "organisation_type": "other",
                    "has_gender_equality_plan": None}
    _, removed = agent.guard_profile({"topic_id": TOPIC, "country": "Spain", "organisation_type": "higher_education",
                                      "has_gender_equality_plan": False, "consortium_countries": ["Spain"]}, ELP04)
    assert removed == {"consortium_countries": ["Spain"]}  # elp-04: the invented consortium made a false NOT_SATISFIED


def test_stated_facts_are_kept_including_country_adjectives():
    args = {"topic_id": TOPIC, "country": "France", "organisation_type": "public_body",
            "has_gender_equality_plan": True, "controlled_by_china": False, "uses_satellite_data": False,
            "consortium_countries": ["France", "Germany", "Spain"]}
    assert agent.guard_profile(args, ELP06) == (args, {})
    assert agent.guard_profile({"organisation_type": "private_for_profit"},
                               "We are a private SME. Do we need a gender equality plan?")[1] == {}


def test_facts_absent_from_the_question_are_never_sent():
    _, removed = agent.guard_profile({"country": "France", "organisation_type": "higher_education",
                                      "uses_satellite_data": False, "controlled_by_china": False,
                                      "consortium_countries": ["France", "Italy", "Spain"]},
                                     f"Am I eligible for {TOPIC}?")
    assert set(removed) == {"country", "organisation_type", "uses_satellite_data", "controlled_by_china",
                            "consortium_countries"}
    # a partner list with one unstated country is dropped whole
    _, removed = agent.guard_profile({"consortium_countries": ["Germany", "Austria", "Poland"]},
                                     "Our partners are in Germany and Austria.")
    assert removed == {"consortium_countries": ["Germany", "Austria", "Poland"]}


def test_guard_is_applied_through_mcp_and_reported_to_model_and_trace(db_path):
    model = ScriptedModel(tool_call("check_eligibility", "1", topic_id=TOPIC, country="Spain",
                                    consortium_countries=["Spain"]),
                          AIMessage(content="Pre-check done."))
    result = run(mcp_server.create_server(db_path), model, ELP04)
    assert "Ignored (not stated in the question): consortium_countries" in result.tool_calls[0]["summary"]
    sent = json.loads(model.prompts[1][-1].content)
    assert sent["profile_guard"]["ignored"] == {"consortium_countries": ["Spain"]}
    consortium = next(c for c in sent["criteria"] if c["id"] == "consortium")
    assert consortium["status"] == "INDETERMINATE"  # unknown, not the invented NOT_SATISFIED


# --- P1 stabilisation: citations — unknown documents, altered quotes, figures absent from the page --------------

PAGES = {
    ("general_annexes.pdf", 27): "For lump sum grant proposals, the estimated budget must be described in a detailed "
                                 "budget table.",
    ("cluster5.pdf", 201): "Activities are expected to achieve TRL 6–7 by the end of the project – see General Annex B.",
    ("cluster5.pdf", 109): "Legal entities established in China are not eligible to participate.",
    ("cluster5.pdf", 172): "Activities are expected to achieve TRL 7-8 by the end of the project.",
    ("cluster5.pdf", 31): "Deadline(s): 15 Sep 2026",
}


@pytest.fixture
def fake_pages(monkeypatch):
    monkeypatch.setattr(agent.compliance, "page_text", lambda pdf_dir, doc, page: PAGES.get((doc, page)))


def test_range_requires_each_page_and_a_document():
    sources = [{"topic_id": None, "document": "a.pdf", "pages": [1, 3, 6]}]
    checked = agent.check_citations("(a.pdf, pp. 1–3, 6)", sources)
    assert [(c["page"], c["valid"]) for c in checked] == [(1, True), (2, False), (3, True), (6, True)]
    for spec in ("27-4", "1-1000000", "1-2-3", "0"):
        assert agent.citation_problems(f"(a.pdf, pp. {spec})", sources)[0].startswith("Invalid page range")


def test_bare_page_is_not_verified(db_path):
    model = ScriptedModel(call("get_funding_call", topic_id=TOPIC), AIMessage(content="Claim (p. 191)."))
    result = run(mcp_server.create_server(db_path), model)
    assert result.missing_page_citation and result.confidence == "partial"


def test_boolean_questions_or_contradictions_are_not_declarations():
    for key, value, question in [
        ("has_gender_equality_plan", True, "Do we need a GEP?"),
        ("has_gender_equality_plan", True, ELP04),
        ("controlled_by_china", False, "Are Chinese entities eligible?"),
        ("controlled_by_china", True, ELP06),
        ("uses_satellite_data", False, "What if we use satellite data?"),
    ]:
        assert agent.guard_profile({key: value}, question) == ({}, {key: value})


def test_country_substrings_do_not_establish_a_profile():
    for c, phrase in [("Mali", "formalities"), ("India", "indicative"), ("Australia", "Austrian"),
                      ("Poland", "polished"), ("Oman", "woman")]:
        assert not agent.country_stated(c, phrase)


def test_unknown_document_in_a_citation_is_flagged(fake_pages):
    """elp-03 cited '(General Annex 13, p. 13)', a document that does not exist."""
    # The title reads as general_annexes.pdf, but no evidence was returned for p. 13: still flagged, never accepted.
    problems = agent.citation_problems("At least three entities (General Annex 13, p. 13).", [])
    assert len(problems) == 1 and problems[0].startswith("Citation (General Annex 13, p. 13) names general_annexes.pdf")
    assert agent.citation_problems("At least three entities (Annex Thirteen, p. 13).", []) == [
        "Unknown or ambiguous document or topic in citation: (Annex Thirteen, p. 13)"]


D324 = "HORIZON-CL5-2027-02-D3-24"
# Evidence get_funding_call returns for D3-24 (requirements field): p. 172 is the topic page, p. 109 the destination.
D324_SOURCES = [
    {"topic_id": D324, "document": "cluster5.pdf", "pages": [172], "field": "requirements", "quote": "TRL 7-8"},
    {"topic_id": D324, "document": "cluster5.pdf", "pages": [109], "field": "requirements", "quote": "China"},
]
CORPUS = {"cluster5.pdf", "general_annexes.pdf", "general_intro.pdf"}


def test_canonical_citations_are_valid(fake_pages):
    answer = f"TRL 7-8 ({D324}, p. 172). China entities are not eligible (cluster5.pdf, p. 109)."
    checked = agent.check_citations(answer, D324_SOURCES)
    assert [(c["ref"], c["page"], c["valid"]) for c in checked] == [(D324, 172, True), ("cluster5.pdf", 109, True)]
    assert not any("cited_as" in c for c in checked)
    assert agent.citation_problems(answer, D324_SOURCES) == []


def test_alias_resolves_only_to_a_single_document():
    assert agent.resolve_ref("Cluster 5", CORPUS) == ("cluster5.pdf", True)
    assert agent.resolve_ref("General Annex B", CORPUS) == ("general_annexes.pdf", True)
    assert agent.resolve_ref("General Introduction", CORPUS) == ("general_intro.pdf", True)
    assert agent.resolve_ref("General", CORPUS) == (None, False)  # annexes or introduction: ambiguous
    assert agent.resolve_ref("Cluster 6", CORPUS) == (None, False)  # unknown document
    assert agent.resolve_ref(f"topic {D324}", CORPUS) == (D324, False)


def test_ambiguous_and_unknown_documents_are_flagged(fake_pages):
    for ref in ("General", "Cluster 6", "Work Programme"):
        assert agent.citation_problems(f"Claim ({ref}, p. 109).", D324_SOURCES) == [
            f"Unknown or ambiguous document or topic in citation: ({ref}, p. 109)"]
        assert agent.check_citations(f"Claim ({ref}, p. 109).", D324_SOURCES) == []


def test_wrong_page_is_invalid_even_for_a_known_topic():
    checked = agent.check_citations(f"Budget ({D324}, p. 40).", D324_SOURCES)
    assert checked == [{"ref": D324, "page": 40, "valid": False}]


def test_answer_without_evidence_has_no_valid_citation():
    assert agent.check_citations("Entities from China are not eligible.", D324_SOURCES) == []
    assert agent.check_citations(f"Claim ({D324}, p. 172).", []) == [{"ref": D324, "page": 172, "valid": False}]


def test_observed_d3_24_citations(fake_pages):
    """Groq Live answer to 'What are the requirements of HORIZON-CL5-2027-02-D3-24?' (browser test by Nour).

    '(Cluster 5, p. 109)' is an informal name for a correct page; '(General Annex B, p. 172)' attributes the topic's
    own page (cluster5.pdf p. 172, which only refers to Annex B) to the 44-page General Annexes.
    """
    answer = ("- Entities controlled by China are not eligible (General Annex B, p. 172).\n"
              "- Legal entities established in China are not eligible (Cluster 5, p. 109).")
    checked = agent.check_citations(answer, D324_SOURCES)
    assert checked == [
        {"ref": "general_annexes.pdf", "page": 172, "valid": False, "cited_as": "General Annex B"},
        {"ref": "cluster5.pdf", "page": 109, "valid": True, "cited_as": "Cluster 5"},
    ]
    assert agent.citation_problems(answer, D324_SOURCES) == [
        "Citation (General Annex B, p. 172) names general_annexes.pdf, but p. 172 is not in its returned evidence "
        "(that page is evidence from cluster5.pdf); not corrected automatically"]
    # The page check still runs on the accepted alias: a figure absent from p. 109 is reported.
    assert agent.citation_problems("TRL 7-8 (Cluster 5, p. 109)", D324_SOURCES) == [
        "Figure(s) 7-8 not found on Cluster 5 p. 109"]


def test_altered_quote_is_flagged_but_typographic_variants_are_not(fake_pages):
    """doc-06 wrote 'lump-sum' for 'lump sum'; tec-04's only change was a dash rewritten by the agent itself."""
    altered = agent.citation_problems("“for lump-sum grant proposals, the estimated budget must be described in a "
                                      "detailed budget table” (general_annexes.pdf, p. 27).", [])
    assert len(altered) == 1 and altered[0].startswith("Quoted text not found verbatim on general_annexes.pdf p. 27")
    dash = agent.citation_problems("“Activities are expected to achieve TRL 6-7 by the end of the project - see "
                                   "General Annex B.” (cluster5.pdf, p. 201)", [])
    assert dash == []


def test_figure_absent_from_the_cited_page_is_flagged(fake_pages):
    """mul-02 gave D3-24's TRL 7-8 with p. 109 (the China page) instead of p. 172."""
    wrong = "| **HORIZON-CL5-2027-02-D3-24** | TRL 7-8 | (cluster5.pdf, p. 109) |"
    assert agent.citation_problems(wrong, []) == ["Figure(s) 7-8 not found on cluster5.pdf p. 109"]
    assert agent.citation_problems(wrong.replace("p. 109", "p. 172"), []) == []
    topic = [{"topic_id": TOPIC, "document": "cluster5.pdf", "pages": [31]}]
    assert agent.citation_problems(f"Deadline: 15 Sep 2026 ({TOPIC}, p. 31).", topic) == []  # ID digits ignored


def test_unavailable_page_is_explicitly_unverified(monkeypatch):
    monkeypatch.setattr(agent.compliance, "page_text", lambda *a: None)
    assert agent.citation_problems("TRL 7-8 (cluster5.pdf, p. 109)", []) == [
        "Page unavailable for verification: cluster5.pdf p. 109"]


def test_empty_search_cannot_validate_specifics(db_path):
    model = ScriptedModel(call("search_documents", query="no evidence"), AIMessage(content="Budget EUR 123."))
    result = run(documents_server(db_path, passages=()), model)
    assert result.unsourced_specifics and result.confidence == "insufficient"


def test_bad_calendar_date_is_flagged(fake_pages):
    assert "Invalid date: 2026-02-31" in agent.citation_problems("2026-02-31 (cluster5.pdf, p. 31)", [])


def test_citation_problems_lower_confidence_through_the_agent(db_path, fake_pages):
    PAGES[("cluster5.pdf", 191)] = "The total indicative budget for the topic is EUR 15.75 million. Deadline 15 Sep 2026"
    try:
        result = run(mcp_server.create_server(db_path), ScriptedModel(
            call("get_funding_call", topic_id=TOPIC), AIMessage(content=f"Deadline 15 Sep 2027 ({TOPIC}, p. 191).")))
    finally:
        PAGES.pop(("cluster5.pdf", 191))
    assert result.citation_problems == [f"Figure(s) 2027 not found on {TOPIC} p. 191"]
    assert result.confidence == "partial" and any(r.startswith("Citation problems") for r in result.confidence_reasons)


def test_iso_dates_and_consecutive_citations_are_not_false_alarms(fake_pages):
    """Found by replaying the saved answers: dat-02 wrote '2026-05-05', doc-02 '(…, p. 27)(…, p. 4)'."""
    PAGES[("general_annexes.pdf", 4)] = "For topics using lump sum funding, the limit ... is 45 pages"
    PAGES[("cluster5.pdf", 30)] = "Opening: 05 May 2026"
    try:
        assert agent.citation_problems("Opens on 5 May 2026 (opening_date: 2026-05-05) (cluster5.pdf, p. 30).", []) == []
        assert agent.citation_problems("Opens 2026-06-01 (cluster5.pdf, p. 30).", []) == [
            "Figure(s) 2026-06-01 not found on cluster5.pdf p. 30"]
        assert agent.citation_problems("**45 pages** (lump sum)(general_annexes.pdf, p. 27)(general_annexes.pdf, p. 4).",
                                       []) == []
    finally:
        PAGES.pop(("general_annexes.pdf", 4))
        PAGES.pop(("cluster5.pdf", 30))


def test_date_question_recovers_from_a_filter_written_as_keyword(db_path):
    """Ollama run of 'Which topics close before 2027?': keyword='deadline_to:2027' silently matched nothing."""
    misplaced = AIMessage(content="", tool_calls=[{"name": "search_funding_calls", "id": "c1",
                                                    "args": {"keyword": "deadline_to:2027"}}])
    fixed = AIMessage(content="", tool_calls=[{"name": "search_funding_calls", "id": "c2",
                                                "args": {"deadline_to": "2026-12-31"}}])
    answer = AIMessage(content=f"{TOPIC} closes on 15 Sep 2026 ({TOPIC}, p. 31).")
    model = ScriptedModel(misplaced, fixed, answer)
    result = run(mcp_server.create_server(db_path), model, "Which topics close before 2027?")
    first, second = result.tool_calls
    assert first["error"] and "deadline_to" in first["error"] and "is a parameter, not a keyword" in first["error"]
    assert not second["error"] and TOPIC in second["summary"]
    assert any(s["topic_id"] == TOPIC for s in result.sources)
    assert "deadline_to='2026-12-31'" in agent.SYSTEM  # the prompt states the date mapping, not the answer


def test_plain_keywords_with_colons_are_still_searched(db_path):
    """Only a known filter name followed by ':' or '=' is rejected; normal text is searched as before."""
    model = ScriptedModel(call("search_funding_calls", keyword="Smart buildings: energy"), AIMessage(content="None."))
    result = run(mcp_server.create_server(db_path), model)
    assert not result.tool_calls[0]["error"]
