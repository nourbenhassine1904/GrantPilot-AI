from contextlib import closing

import pytest
from qdrant_client import QdrantClient, models

from grantpilot.index import ensure_collection, ingest_directory, search


def test_pdf_to_qdrant_search_without_groq_and_idempotent_ingestion(tmp_path, make_pdf, embedder, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    make_pdf(tmp_path / "research.pdf", ["Research grants support laboratories."])
    make_pdf(tmp_path / "schools.pdf", ["School equipment for classrooms."])
    with closing(QdrantClient(":memory:")) as client:
        count = ingest_directory(client, "test", embedder, tmp_path)
        assert count == 2
        assert ingest_directory(client, "test", embedder, tmp_path) == count
        assert client.count("test", exact=True).count == count
        hits = search(client, "test", embedder, "research", top_k=1)
        assert len(hits) == 1
        assert hits[0].document.metadata["source"] == "research.pdf"
        assert hits[0].document.metadata["filename"] == "research.pdf"
        assert hits[0].document.metadata["page"] == 1
        assert "laboratories" in hits[0].document.page_content
        assert len(search(client, "test", embedder, "research", top_k=5, score_threshold=0.5)) == 1


def test_reingestion_replaces_old_chunks_and_keeps_same_named_sources_distinct(tmp_path, make_pdf, embedder):
    first = tmp_path / "a" / "call.pdf"
    make_pdf(first, ["Research grants for laboratories.", "Research equipment."])
    make_pdf(tmp_path / "b" / "call.pdf", ["School funding."])
    with closing(QdrantClient(":memory:")) as client:
        ingest_directory(client, "test", embedder, tmp_path)
        assert client.count("test").count == 3
        make_pdf(first, ["Research updated terms."])
        ingest_directory(client, "test", embedder, tmp_path)
        assert client.count("test").count == 2
        points, _ = client.scroll("test", with_payload=True)
        assert {p.payload["source"] for p in points} == {"a/call.pdf", "b/call.pdf"}
        assert all("equipment" not in p.payload["text"] for p in points)


def test_missing_collection_returns_no_evidence(embedder):
    with closing(QdrantClient(":memory:")) as client:
        assert search(client, "missing", embedder, "research") == []


def test_incompatible_collection_is_not_overwritten():
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection("wrong", vectors_config=models.VectorParams(size=3, distance=models.Distance.COSINE))
        with pytest.raises(ValueError, match="Incompatible"):
            ensure_collection(client, "wrong")
        assert client.get_collection("wrong").config.params.vectors.size == 3


def test_no_pdfs_is_an_actionable_error(tmp_path, embedder):
    with closing(QdrantClient(":memory:")) as client, pytest.raises(ValueError, match="No PDF"):
        ingest_directory(client, "test", embedder, tmp_path)
