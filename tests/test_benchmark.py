"""Benchmark tests: metric maths, dataset validation, reference results, no Groq for retrieval."""

import asyncio
import json
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from grantpilot import catalog, mcp_server
from grantpilot.agent import AgentResult
from grantpilot.benchmark import __main__ as cli
from grantpilot.benchmark import agent_eval, retrieval
from grantpilot.benchmark.dataset import (
    TYPES,
    Question,
    load_dataset,
    resolve_chunk_ids,
)
from grantpilot.benchmark.metrics import (
    cited_pages,
    is_refusal,
    recall_at_k,
    reciprocal_rank,
    value_present,
)
from grantpilot.catalog import CallRecord, Evidence

DATASET = Path("eval/questions.jsonl")
REFERENCE = Path("eval/results/retrieval_results.json")


# --- Recall@k and MRR ---------------------------------------------------------------------

def test_recall_at_k_counts_evidence_items_found_in_top_k():
    ranked = ["x", "a2", "y", "b", "z"]
    relevant = [{"a1", "a2"}, {"b"}]  # two evidence items; a1/a2 are overlapping chunks
    assert recall_at_k(ranked, relevant, 1) == 0.0
    assert recall_at_k(ranked, relevant, 2) == 0.5
    assert recall_at_k(ranked, relevant, 4) == 1.0
    assert recall_at_k(ranked, relevant, 2, match="any") == 1.0
    assert recall_at_k(["x", "y"], relevant, 5) == 0.0


def test_reciprocal_rank_uses_first_relevant_chunk():
    assert reciprocal_rank(["a", "b", "c"], [{"c"}, {"b"}]) == 0.5
    assert reciprocal_rank(["b"], [{"b"}]) == 1.0
    assert reciprocal_rank(["x", "y"], [{"b"}]) == 0.0


def test_questions_without_relevant_chunks_are_undefined_not_zero():
    with pytest.raises(ValueError, match="undefined"):
        recall_at_k(["a"], [], 1)
    with pytest.raises(ValueError, match="undefined"):
        reciprocal_rank(["a"], [])


def hit(chunk_id, source="cluster5.pdf", page=1, score=0.5):
    return SimpleNamespace(score=score, document=Document(
        page_content="t", metadata={"chunk_id": chunk_id, "source": source, "page": page}))


def question(qid="dat-01", **overrides) -> Question:
    data = {"id": qid, "type": "dates_budgets", "question": "When is the deadline?", "answerable": True,
            "match": "all", "relevant": [{"source": "cluster5.pdf", "page": 31, "evidence": "Deadline(s): 15 Sep 2026",
                                          "chunk_ids": ["c31"]}],
            "expected_answer": ["15 Sep 2026"], "criteria": "Exact date.", "reference": "verified"}
    return Question.model_validate({**data, **overrides})


UNANSWERABLE = {"type": "unanswerable", "answerable": False, "relevant": [], "reference": "none_in_corpus"}


def test_unanswerable_questions_are_excluded_from_recall_and_measure_abstention():
    answered = retrieval.evaluate_question(question(), [hit("x", score=0.7), hit("c31", page=31, score=0.6)])
    assert (answered["recall@1"], answered["recall@3"], answered["rr"]) == (0.0, 1.0, 0.5)
    assert answered["page_recall@3"] == 1.0 and answered["first_relevant_rank"] == 2
    low = retrieval.evaluate_question(question("una-01", **UNANSWERABLE), [hit("x", score=0.2)])
    high = retrieval.evaluate_question(question("una-02", **UNANSWERABLE), [hit("x", score=0.9)])
    assert "recall@1" not in low and low["abstains_at_threshold"] and not high["abstains_at_threshold"]
    summary = retrieval.summarise([answered, low, high])
    assert summary["overall"]["answerable"] == 1 and summary["overall"]["mrr"] == 0.5
    assert summary["unanswerable"]["abstention_rate_at_threshold"] == 0.5


# --- dataset ---------------------------------------------------------------------------------

def test_versioned_dataset_is_valid_and_balanced():
    questions = load_dataset(DATASET)
    assert len(questions) >= 50
    counts = {t: sum(q.type == t for q in questions) for t in TYPES}
    assert all(n >= 5 for n in counts.values()), counts
    for q in questions:
        assert all(item.chunk_ids for item in q.relevant), f"{q.id}: run benchmark resolve"
    assert {q.reference for q in questions if not q.answerable} == {"none_in_corpus"}


@pytest.mark.parametrize("overrides, message", [
    ({"relevant": []}, "need evidence"),
    ({"type": "unanswerable"}, "unanswerable"),
    ({"reference": "none_in_corpus"}, "reference"),
    ({"id": "Bad id"}, "pattern"),
])
def test_invalid_questions_are_rejected(overrides, message):
    with pytest.raises(ValidationError, match=message):
        question(**overrides)


def test_duplicate_ids_are_rejected(tmp_path):
    line = question().model_dump_json()
    (tmp_path / "d.jsonl").write_text(f"{line}\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        load_dataset(tmp_path / "d.jsonl")


def test_evidence_resolves_only_to_chunks_of_the_same_page():
    q = question()
    chunks = [{"source": "cluster5.pdf", "page": 31, "chunk_id": "b", "text": "Opening ... Deadline(s):\n 15 Sep 2026"},
              {"source": "cluster5.pdf", "page": 31, "chunk_id": "a", "text": "Deadline(s): 15 Sep 2026 again"},
              {"source": "cluster5.pdf", "page": 45, "chunk_id": "c", "text": "Deadline(s): 15 Sep 2026"}]
    assert resolve_chunk_ids([q], chunks) == [] and q.relevant[0].chunk_ids == ["a", "b"]
    assert resolve_chunk_ids([q], chunks[2:]) == ["dat-01: evidence not inside any indexed chunk of cluster5.pdf p.31"]


# --- reference results ---------------------------------------------------------------------

@pytest.mark.skipif(not REFERENCE.exists(), reason="run: python -m grantpilot.benchmark retrieval")
def test_reference_results_are_reproducible_from_their_rankings():
    saved = json.loads(REFERENCE.read_text(encoding="utf-8"))
    by_id = {q.id: q for q in load_dataset(DATASET)}
    assert set(by_id) == {row["id"] for row in saved["questions"]}
    rows = [retrieval.evaluate_question(by_id[row["id"]], [
        hit(r["chunk_id"], r["source"], r["page"], r["score"]) for r in row["retrieved"]
    ]) for row in saved["questions"]]
    assert retrieval.summarise(rows) == saved["summary"]


# --- retrieval CLI never needs Groq ------------------------------------------------------------

def test_retrieval_cli_runs_without_groq(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setitem(sys.modules, "langchain_groq", None)  # any import attempt would fail
    monkeypatch.setitem(sys.modules, "groq", None)
    dataset = tmp_path / "q.jsonl"
    dataset.write_text(question().model_dump_json() + "\n" + question("una-01", **UNANSWERABLE).model_dump_json()
                       + "\n", encoding="utf-8")
    payload = {"source": "cluster5.pdf", "page": 31, "chunk_id": "c31", "text": "Deadline(s): 15 Sep 2026"}
    client = SimpleNamespace(scroll=lambda *a, **k: ([SimpleNamespace(payload=payload)], None), close=lambda: None)
    monkeypatch.setattr("grantpilot.index.connect", lambda settings: client)
    monkeypatch.setattr("grantpilot.embeddings.load_embedder", lambda: object())
    monkeypatch.setattr(retrieval, "search", lambda *a, **k: [hit("c31", page=31, score=0.8)])
    assert cli.main(["retrieval", "--dataset", str(dataset), "--out", str(tmp_path / "out")]) == 0
    result = json.loads((tmp_path / "out" / "retrieval_results_vector.json").read_text(encoding="utf-8"))
    assert result["summary"]["overall"]["recall@1"] == 1.0 and result["meta"]["mode"] == "vector"
    assert result["meta"]["abstention_curve"][0] == {"threshold": 0.25, "unanswerable_filtered": 0.0,
                                                     "answerable_lost": 0.0}
    assert "| **overall** |" in (tmp_path / "out" / "retrieval_report_vector.md").read_text(encoding="utf-8")


def test_retrieval_cli_rejects_dataset_index_drift(monkeypatch, tmp_path, capsys):
    dataset = tmp_path / "q.jsonl"
    dataset.write_text(question().model_dump_json() + "\n", encoding="utf-8")
    payload = {"source": "cluster5.pdf", "page": 31, "chunk_id": "NEW-ID", "text": "Deadline(s): 15 Sep 2026"}
    client = SimpleNamespace(scroll=lambda *a, **k: ([SimpleNamespace(payload=payload)], None), close=lambda: None)
    monkeypatch.setattr("grantpilot.index.connect", lambda settings: client)
    assert cli.main(["retrieval", "--dataset", str(dataset), "--out", str(tmp_path)]) == 1
    assert "Dataset and index disagree" in capsys.readouterr().err


def test_agent_command_sends_nothing_without_confirm(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "langchain_groq", None)
    assert cli.main(["agent"]) == 0
    out = capsys.readouterr().out
    assert "24 questions, about 48-72 Groq chat calls" in out and "Nothing sent" in out


# --- answer checks and agent scoring ----------------------------------------------------------

def test_value_present_accepts_spellings_but_not_neighbours():
    assert value_present("2026-09-15", "Deadline: 15 September 2026.")
    assert value_present("2026-09-15", "closes on September 15, 2026")
    assert not value_present("2026-09-15", "closes on 15 Sep 2027")
    assert value_present("20", "EUR 20.0 million") and not value_present("20", "in 2026")
    assert value_present("15.75", "EUR 15.75 million") and not value_present("15.75", "EUR 115.75")
    assert value_present("TRL 4-5", "TRL 4‑5") and value_present("TRL 4-5", "TRL 4 - 5")


def test_cited_pages_and_refusal_heuristic():
    assert cited_pages("see p.191 and pages 31 and 190; page 7") == {7, 31, 190, 191}
    assert cited_pages("no citation") == set()
    assert is_refusal("The catalog does not provide a per-project figure.")
    assert not is_refusal("The deadline is 15 September 2026 (p.31).")


def test_score_flags_wrong_values_and_foreign_pages():
    q = question(agent={"expected_tools": ["get_funding_call"], "expected_values": ["2026-09-15"],
                        "expected_topic_ids": ["HORIZON-CL5-2026-09-D4-01"]})
    sources = [{"topic_id": "HORIZON-CL5-2026-09-D4-01", "document": "cluster5.pdf", "pages": [31, 191]}]
    good = AgentResult("HORIZON-CL5-2026-09-D4-01 closes on 15 Sep 2026 (p.31).",
                       [{"tool": "get_funding_call", "arguments": {}, "error": None}], sources)
    row = agent_eval.score(q, good)
    assert (row["tool_choice_ok"], row["citation_present"], row["pages_match"], row["values_correct"]) == (
        True, True, True, True)
    bad = AgentResult("HORIZON-CL5-2026-09-D4-01 closes on 15 Sep 2027 (p.99).",
                      [{"tool": "search_funding_calls", "arguments": {}, "error": None}], sources)
    row = agent_eval.score(q, bad)
    assert (row["tool_choice_ok"], row["pages_match"], row["values_correct"]) == (False, False, False)
    assert row["refusal_ok"] is None  # not applicable to a factual question


class ScriptedModel:
    def __init__(self, *replies):
        self.replies = list(replies)

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        return self.replies.pop(0)


def test_agent_benchmark_runs_through_mcp_with_a_scripted_model(tmp_path):
    db = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(db)) as conn:
        catalog.save_call(conn, CallRecord(
            topic_id="HORIZON-CL5-2026-09-D4-01", source_document="cluster5.pdf", deadline="2026-09-15",
            source_pages=[31], evidence_quotes=[Evidence(field="deadline", page=31, quote="Deadline(s): 15 Sep 2026")],
        ))
    questions = [question(agent={"expected_tools": ["get_funding_call"], "expected_values": ["2026-09-15"],
                                 "expected_topic_ids": ["HORIZON-CL5-2026-09-D4-01"]}),
                 question("una-01", **UNANSWERABLE, agent={"expected_tools": ["get_funding_call"],
                                                           "expect_refusal": True})]
    model = ScriptedModel(
        AIMessage(content="", tool_calls=[{"name": "get_funding_call", "id": "1",
                                           "args": {"topic_id": "HORIZON-CL5-2026-09-D4-01"}}]),
        AIMessage(content="HORIZON-CL5-2026-09-D4-01: deadline 15 Sep 2026 (p.31)."),
        AIMessage(content="", tool_calls=[{"name": "get_funding_call", "id": "2",
                                           "args": {"topic_id": "HORIZON-CL5-2028-01-D4-01"}}]),
        AIMessage(content="This topic is not in the catalog."),
    )
    rows = asyncio.run(agent_eval.run_agent_benchmark(questions, mcp_server.create_server(db), model))
    assert rows[0]["values_correct"] and rows[0]["pages_match"] and rows[0]["mcp_errors"] == 0
    assert rows[1]["refusal_ok"] and rows[1]["mcp_errors"] == 1
    summary = agent_eval.summarise(rows)
    assert summary["tool_choice_ok"]["rate"] == 1.0 and summary["mcp_call_success"]["errors"] == 1
    assert [r["model_calls"] for r in rows] == [2, 2] and summary["model_calls"] == 4
    agent_eval.write_review_csv(rows, tmp_path / "review.csv")
    assert "faithful_to_sources (0/1)" in (tmp_path / "review.csv").read_text(encoding="utf-8")


class FailingModel(ScriptedModel):
    async def ainvoke(self, messages):
        raise RuntimeError("Groq unavailable")


def test_mcp_success_weights_calls_and_questions_separately():
    rows = [{"tool_trace": [{"is_error": False}] * 3}, {"tool_trace": [{"is_error": True}]},
            {"tool_trace": []}, {"run_error": "no trace"}]
    result = agent_eval.mcp_metrics(rows)
    assert result["global_per_call"] == 0.75 and result["mean_per_question"] == 0.5
    assert result["questions_with_calls"] == 2 and result["missing_traces"] == 1
    assert agent_eval.mcp_metrics([])["global_per_call"] is None


def test_failed_question_calls_remain_in_recorded_scope():
    summary = agent_eval.summarise_recordings([{"id": "failed", "run_error": "limit", "model_calls": 2,
                                                "tool_trace": [{"is_error": True}]}])
    assert summary["mcp_call_success"]["calls"] == 0
    assert summary["mcp_including_failures"]["errors"] == 1
    assert summary["model_calls"] == 2


def test_model_failure_after_an_mcp_exchange(tmp_path):
    db = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(db)):
        pass

    class FailSecondTurn(ScriptedModel):
        async def ainvoke(self, messages):
            if not self.replies:
                raise RuntimeError("simulated failure")
            return await super().ainvoke(messages)

    q = question(agent={"expected_tools": ["search_funding_calls"]})
    model = FailSecondTurn(AIMessage(content="", tool_calls=[
        {"name": "search_funding_calls", "id": "1", "args": {}}]))
    rows = asyncio.run(agent_eval.run_agent_benchmark([q], mcp_server.create_server(db), model))
    assert "run_error" in rows[0]
    assert agent_eval.summarise(rows)["mcp_including_failures"]["successes"] == 1


def test_a_failing_question_is_recorded_without_losing_the_others(tmp_path):
    db = tmp_path / "catalog.db"
    with closing(catalog.open_catalog(db)):
        pass
    q = question(agent={"expected_tools": ["get_funding_call"]})
    rows = asyncio.run(agent_eval.run_agent_benchmark([q], mcp_server.create_server(db), FailingModel()))
    assert rows == [{"id": "dat-01", "type": "dates_budgets", "question": q.question,
                     "run_error": "RuntimeError: Groq unavailable", "model_calls": 1, "mcp_calls": 0, "mcp_errors": 0}]
    summary = agent_eval.summarise(rows)
    assert summary["run_errors"] == ["dat-01: RuntimeError: Groq unavailable"]
    agent_eval.write_review_csv(rows, tmp_path / "review.csv")
    assert "Groq unavailable" in (tmp_path / "review.csv").read_text(encoding="utf-8")


# --- scoring corrections R1-R4 (agent audit, 2026-11-16) ------------------------------------

def test_r1_source_pages_label_counts_as_a_page_citation():
    assert cited_pages("15 September 2026【source_pages: 31】") == {31}
    assert cited_pages("source_pages: 31, 190") == {31, 190}
    assert cited_pages("(HORIZON-X, p. 39)") == {39}


def test_r2_could_not_find_is_a_refusal():
    assert is_refusal("I couldn't find any information on the topic in the catalog.")
    assert is_refusal("I could not find this call.")


def test_r3_id_repeated_from_the_question_is_not_unverified():
    q = question("una-01", **UNANSWERABLE, question="What is the deadline of topic HORIZON-CL5-2028-01-D4-01?",
                 agent={"expected_tools": ["get_funding_call"], "expect_refusal": True})
    result = AgentResult("I couldn't find any information on the topic HORIZON-CL5-2028-01-D4-01.",
                         [{"tool": "get_funding_call", "arguments": {}, "error": "Unknown topic"}], [],
                         unverified_ids=["HORIZON-CL5-2028-01-D4-01"])
    row = agent_eval.score(q, result)
    assert row["unverified_ids"] == [] and row["refusal_ok"] and row["passed"]
    invented = AgentResult("Not found, but see HORIZON-CL5-2099-01-D9-99.", [], [],
                           unverified_ids=["HORIZON-CL5-2099-01-D9-99"])
    assert agent_eval.score(q, invented)["passed"] is False


def test_r4_call_questions_only_accept_search_and_tool_arguments_are_recorded():
    by_id = {q.id: q for q in load_dataset(DATASET)}
    assert by_id["dat-02"].agent.expected_tools == ["search_funding_calls"]
    assert by_id["dat-04"].agent.expected_tools == ["search_funding_calls"]
    wrong = AgentResult("I couldn't find it.", [{"tool": "get_funding_call", "arguments": {"topic_id": "HORIZON-CL5-2026-09"},
                                                  "error": "is a call ID"}], [])
    row = agent_eval.score(by_id["dat-02"], wrong)
    assert row["tool_choice_ok"] is False and row["passed"] is False
    assert row["tool_calls"] == [{"tool": "get_funding_call", "arguments": {"topic_id": "HORIZON-CL5-2026-09"},
                                  "error": "is a call ID"}]


def test_rescore_reapplies_rules_to_saved_answers_without_a_model():
    q = question("una-01", **UNANSWERABLE, question="Deadline of topic HORIZON-CL5-2028-01-D4-01?",
                 agent={"expected_tools": ["get_funding_call"], "expect_refusal": True})
    saved = {"id": "una-01", "answer": "I couldn't find any information on HORIZON-CL5-2028-01-D4-01.",
             "tools": ["get_funding_call"], "tool_errors": ["Unknown topic"], "source_pages": [],
             "unverified_ids": ["HORIZON-CL5-2028-01-D4-01"], "model_calls": 2,
             "refusal_ok": False, "tool_choice_ok": True, "citation_present": None, "pages_match": None,
             "values_correct": None}
    assert agent_eval.passed(saved) is False  # initial rules
    (row,) = agent_eval.rescore([q], [saved])
    assert row["passed"] and row["mcp_errors"] == 1 and row["model_calls"] == 2


@pytest.mark.skipif(not Path("eval/results/agent_results.json").exists(), reason="no saved agent run")
def test_rescoring_the_saved_run_with_current_expectations(tmp_path):
    # 21/24 under the original expectations; dat-10, dat-11 and mul-03 now expect the per-project
    # contribution (extracted since), so the old run's refusals on them no longer pass: 18/24.
    import shutil
    shutil.copy("eval/results/agent_results.json", tmp_path / "agent_results.json")
    assert cli.main(["rescore", "--out", str(tmp_path)]) == 0
    rescored = json.loads((tmp_path / "agent_results_rescored.json").read_text(encoding="utf-8"))
    assert rescored["meta"]["initial_questions_passed"] == 19
    assert rescored["summary"]["questions_passed"] == 18
    assert {r["id"] for r in rescored["questions"] if not r["passed"]} == {
        "dat-02", "dat-04", "dat-06", "dat-10", "dat-11", "mul-03"}


# --- Precision@5, percentiles, BM25 mode and per-topic labels (phase 4) -------------------------

def test_precision_at_k_divides_by_k_and_percentile_is_nearest_rank():
    from grantpilot.benchmark.metrics import percentile, precision_at_k

    assert precision_at_k(["a", "x", "b", "y", "z"], [{"a"}, {"b"}], 5) == 0.4
    assert precision_at_k(["a"], [{"a"}], 5) == 0.2  # fewer hits than k still count against k
    with pytest.raises(ValueError, match="undefined"):
        precision_at_k(["a"], [], 5)
    assert percentile([5, 1, 3, 2, 4], 50) == 3 and percentile([1, 2, 3, 4, 100], 95) == 100
    assert percentile([], 50) is None


def test_bm25_mode_times_ranking_and_labels_catalog_topics(monkeypatch):
    payloads = [
        {"source": "cluster5.pdf", "filename": "cluster5.pdf", "page": 190, "chunk_id": "h", "start_index": 0,
         "text": "HORIZON-CL5-2026-09-D4-01: Wind blades Call: Clean energy"},
        {"source": "cluster5.pdf", "filename": "cluster5.pdf", "page": 191, "chunk_id": "b", "start_index": 0,
         "text": "The total indicative budget for the topic is EUR 15.75 million."},
        {"source": "general_annexes.pdf", "filename": "general_annexes.pdf", "page": 4, "chunk_id": "g",
         "start_index": 0, "text": "the limit for a full application is 40 pages"},
    ]
    client = SimpleNamespace(scroll=lambda *a, **k: ([SimpleNamespace(payload=p) for p in payloads], None))
    monkeypatch.setattr(retrieval, "search", lambda *a, **k: [hit("g", "general_annexes.pdf", 4, 0.5)])
    q = question(question="What is the total indicative budget of HORIZON-CL5-2026-09-D4-01?",
                 relevant=[{"source": "cluster5.pdf", "page": 191, "evidence": "EUR 15.75 million",
                            "chunk_ids": ["b"]}])
    [row] = retrieval.run_retrieval([q], client, "c", object(), "bm25", topics=["HORIZON-CL5-2026-09-D4-01"])
    assert row["retrieved"][0]["chunk_id"] == "b" and row["recall@1"] == 1.0 and row["precision@5"] == 0.2
    assert row["topics"] == ["HORIZON-CL5-2026-09-D4-01"] and row["latency_ms"] >= 0
    ext = retrieval.extended_summary([row])
    assert ext["by_topic"]["HORIZON-CL5-2026-09-D4-01"]["recall@5"] == 1.0 and ext["latency_ms"]["n"] == 1
    with pytest.raises(ValueError, match="Unknown mode"):
        retrieval.run_retrieval([q], client, "c", object(), "dense")


@pytest.mark.skipif(not (Path("data/raw/cluster5.pdf").is_file() and Path("data/processed/catalog.db").is_file()),
                    reason="real PDFs and catalog required")
def test_strict_citations_reject_another_page_of_the_same_topic_and_unknown_pages():
    q = question(question="What is the deadline of topic HORIZON-CL5-2026-09-D4-01?",
                 relevant=[{"source": "cluster5.pdf", "page": 31, "evidence": "Deadline(s): 15 Sep 2026"}])
    right = agent_eval.citation_checks(q, "15 Sep 2026 (HORIZON-CL5-2026-09-D4-01, p. 31).")
    assert right["pages_exact"] is True and right["refs_exist"] is True
    # p. 191 is a real page of the same topic (its budget), but not the evidence of the deadline.
    other = agent_eval.citation_checks(q, "15 Sep 2026 (HORIZON-CL5-2026-09-D4-01, p. 191).")
    assert other["pages_exact"] is False and other["refs_exist"] is True
    beyond = agent_eval.citation_checks(q, "15 Sep 2026 (cluster5.pdf, p. 99999).")
    assert beyond["refs_exist"] is False and beyond["invalid_refs"] == ["cluster5.pdf p.99999"]
    quoted = agent_eval.citation_checks(q, '"The total indicative budget for the topic is EUR 15.75 million" '
                                           "(HORIZON-CL5-2026-09-D4-01, p. 191)\n"
                                           '"an invented sentence that is on no page at all" (cluster5.pdf, p. 31)')
    assert (quoted["quotes_checked"], quoted["quotes_verified"]) == (2, 1)


@pytest.mark.skipif(not (Path("data/raw/cluster5.pdf").is_file() and Path("data/processed/catalog.db").is_file()),
                    reason="real PDFs and catalog required")
def test_quote_check_accepts_the_narrow_no_break_space_models_write_after_p():
    q = question(relevant=[{"source": "cluster5.pdf", "page": 191, "evidence": "EUR 15.75 million"}])
    answer = '> *“The total indicative budget for the topic is EUR 15.75 million”* (cluster5.pdf, p. 191).'
    assert agent_eval.citation_checks(q, answer)["quotes_verified"] == 1
