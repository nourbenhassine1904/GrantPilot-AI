"""Hybrid retrieval (BM25 + vectors, RRF) and the search_documents tool, without Groq."""

from contextlib import closing
from types import SimpleNamespace

import pytest
from qdrant_client import QdrantClient

from grantpilot import hybrid, mcp_server
from grantpilot.hybrid import BM25, HybridIndex, hybrid_search, section_ids, tokenize
from grantpilot.index import ingest_directory

TOPIC_A, TOPIC_B = "HORIZON-CL5-2099-01-D9-01", "HORIZON-CL5-2099-01-D9-02"


def test_tokenize_keeps_ids_whole_and_split_and_drops_stopwords():
    tokens = tokenize("What is the budget of HORIZON-CL5-2026-09-D4-01?")
    assert "horizon-cl5-2026-09-d4-01" in tokens and {"cl5", "2026", "d4"} <= set(tokens)
    assert "the" not in tokens and "budget" in tokens


def test_bm25_prefers_rare_matching_terms():
    bm25 = BM25([tokenize("lump sum funding rules"), tokenize("budget of the topic"), tokenize("budget lump sum")])
    scores = bm25.scores(tokenize("lump sum"))
    assert scores[1] == 0 and scores[0] > 0 and scores[2] > 0
    assert BM25([]).scores(["x"]) == []


def payload(page, text, start=0, source="wp.pdf"):
    return {"source": source, "filename": source, "page": page, "start_index": start, "chunk_id": f"{source}-{page}-{start}",
            "text": text}


def test_section_ids_follow_topic_and_call_headers_in_document_order():
    chunks = [
        payload(3, "Contents HORIZON-CL5-2099-01-D9-01: Topic A ........ 7"),  # table of contents: no header
        payload(5, "HORIZON-CL5-2099-01 Overview of this call Opening: 05 May 2099"),
        payload(7, f"{TOPIC_A}: Topic A title Call: TEST CALL Specific conditions"),
        payload(8, "The total indicative budget for the topic is EUR 9.00 million."),
        payload(9, f"End of topic A. {TOPIC_B}: Topic B title Call: TEST CALL"),
        payload(10, "The total indicative budget for the topic is EUR 9.00 million."),
        payload(1, "Unrelated document page", source="other.pdf"),
    ]
    assert section_ids(chunks) == [
        [], ["HORIZON-CL5-2099-01"], ["HORIZON-CL5-2099-01", TOPIC_A], [TOPIC_A], [TOPIC_A, TOPIC_B], [TOPIC_B], [],
    ]


def test_lexical_ranking_finds_boilerplate_chunk_by_its_topic_id():
    index = HybridIndex.from_payloads([
        payload(7, f"{TOPIC_A}: Topic A title Call: TEST CALL"),
        payload(8, "The total indicative budget for the topic is EUR 9.00 million."),
        payload(9, f"{TOPIC_B}: Topic B title Call: TEST CALL"),
        payload(10, "The total indicative budget for the topic is EUR 9.00 million."),
    ])
    ranked = [index.payloads[i]["page"] for i, _ in index.lexical(f"total indicative budget {TOPIC_B}", 4)]
    assert ranked[0] in (9, 10) and ranked.index(10) < ranked.index(8)


def test_hybrid_search_on_a_real_in_memory_index(tmp_path, make_pdf, embedder):
    make_pdf(tmp_path / "wp.pdf", [
        f"{TOPIC_A}: Research topic Call: TEST CALL",
        "The total indicative budget for the topic is EUR 9.00 million.",
        f"{TOPIC_B}: Second topic Call: TEST CALL",
        "The total indicative budget for the topic is EUR 9.00 million.",
    ])
    with closing(QdrantClient(":memory:")) as client:
        ingest_directory(client, "docs", embedder, tmp_path)
        # Plain RRF: topic B's budget chunk outranks topic A's identical one thanks to its section context.
        rrf = [h.document.metadata["page"] for h in hybrid_search(
            client, "docs", embedder, f"budget of {TOPIC_B}", top_k=4, entity_filter=False)]
        assert rrf.index(4) < rrf.index(2)
        # Entity filter: only topic B's section remains; unknown IDs have no supporting section.
        hits = hybrid_search(client, "docs", embedder, f"budget of {TOPIC_B}", top_k=4)
        assert sorted(h.document.metadata["page"] for h in hits) == [3, 4]
        unknown = hybrid_search(client, "docs", embedder, "budget of HORIZON-CL5-2099-09-D9-77", top_k=4)
        assert unknown == []
        assert all("vector_score" in h.document.metadata for h in hits)
        assert all(h.document.page_content for h in hits)
        with pytest.raises(ValueError, match="top_k"):
            hybrid_search(client, "docs", embedder, "budget", top_k=0)


def test_deadline_of_next_call_is_not_returned_for_previous_call():
    first, second = "HORIZON-CL5-2026-09", "HORIZON-CL5-2026-10"
    index = HybridIndex.from_payloads([
        payload(31, f"{first} Overview of this call Deadline 15 Sep"),
        payload(33, f"General Annex G. {second} Overview of this call Deadline 08 Oct"),
    ])
    assert index.section_chunks({first}) == {"wp.pdf-31-0"}
    assert index.section_chunks({second}) == {"wp.pdf-33-0"}


def test_two_stage_call_across_a_page_break():
    parent = "HORIZON-CL5-2026-08-Two-Stage"
    topic = parent + "-D1-06"
    index = HybridIndex.from_payloads([
        payload(29, f"Call - CLIMATE {parent} Part 8 - Page 29 of 348"),
        payload(30, "Overview of this call46 Proposals"),
        payload(55, f"{topic}: Climate action Call: CLIMATE"),
    ])
    assert index.has_sections(topic.lower())
    assert hybrid.mentioned_sections(topic) == {parent.upper(), topic.upper()}
    assert index.contexts[1] == [parent.upper()]


def test_unknown_section_cannot_borrow_a_known_call_or_another_topic():
    parent = "HORIZON-CL5-2099-01"
    index = HybridIndex.from_payloads([
        payload(1, f"{parent} Overview of this call"),
        payload(2, f"{TOPIC_A}: Topic A title Call: TEST CALL"),
    ])
    for query in [TOPIC_B.lower(), f"{TOPIC_A} versus {TOPIC_B}", "HORIZON-CL5-2099-09", TOPIC_A + "-EXTRA"]:
        assert hybrid_search(None, "docs", None, query, index=index) == []


# --- search_documents MCP tool ------------------------------------------------------------

def fake_hit(page, cosine, text="Innovation action: 70%"):
    return SimpleNamespace(score=0.03, document=SimpleNamespace(
        page_content=text, metadata={"source": "general_annexes.pdf", "page": page, "chunk_id": f"c{page}",
                                     "vector_score": cosine}))


@pytest.fixture
def patched_search(monkeypatch):
    """Replace Qdrant, MiniLM and the index so the real tool code runs without services."""
    calls = {"index": 0}
    monkeypatch.setattr("grantpilot.index.connect", lambda settings: object())
    monkeypatch.setattr("grantpilot.embeddings.load_embedder", lambda: object())

    def from_collection(client, collection):
        calls["index"] += 1
        return object()
    monkeypatch.setattr(hybrid.HybridIndex, "from_collection", staticmethod(from_collection))
    return calls


def test_document_search_returns_passages_and_builds_the_index_once(monkeypatch, patched_search):
    monkeypatch.setattr(hybrid, "hybrid_search", lambda *a, **k: [fake_hit(31, 0.71), fake_hit(4, None)])
    search = mcp_server.qdrant_document_search()
    first = search("maximum funding rate innovation action", 2)
    assert first == [
        {"document": "general_annexes.pdf", "page": 31, "chunk_id": "c31", "text": "Innovation action: 70%"},
        {"document": "general_annexes.pdf", "page": 4, "chunk_id": "c4", "text": "Innovation action: 70%"},
    ]
    search("page limit", 1)
    assert patched_search["index"] == 1  # lazy, built on first call only


def test_document_search_returns_nothing_below_the_cosine_gate(monkeypatch, patched_search):
    monkeypatch.setattr(hybrid, "hybrid_search", lambda *a, **k: [fake_hit(9, 0.12), fake_hit(10, None)])
    assert mcp_server.qdrant_document_search()("Erasmus budget for students", 5) == []


def test_document_search_reports_qdrant_unavailable(monkeypatch, patched_search):
    def down(*a, **k):
        raise ConnectionRefusedError("refused")
    monkeypatch.setattr(hybrid, "hybrid_search", down)
    with pytest.raises(ValueError, match="Document search unavailable"):
        mcp_server.qdrant_document_search()("funding rate", 3)
