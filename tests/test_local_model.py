"""Opt-in integration check: downloads the real model, never calls Groq."""
import os
from contextlib import closing

import pytest
from qdrant_client import QdrantClient

from grantpilot.config import Settings
from grantpilot.embeddings import load_embedder
from grantpilot.index import ingest_directory, search


@pytest.mark.skipif(os.getenv("GRANTPILOT_MODEL_TEST") != "1", reason="Set GRANTPILOT_MODEL_TEST=1 for the real MiniLM integration")
def test_real_minilm_pdf_ingestion_and_retrieval(tmp_path, make_pdf):
    Settings.from_env()
    model = load_embedder()
    make_pdf(tmp_path / "science.pdf", [
        "Research grants fund laboratory equipment for scientific institutions.\n" * 30,
    ])
    make_pdf(tmp_path / "food.pdf", ["The restaurant serves pizza and fresh pasta."])
    with closing(QdrantClient(":memory:")) as client:
        assert ingest_directory(client, "real", model, tmp_path) > 2
        points, _ = client.scroll("real", limit=100, with_payload=True)
        for point in points:
            text = point.payload["text"]
            assert len(model.tokenizer.encode(text, add_special_tokens=False)) <= 220
            assert len(model.tokenizer.encode(text)) <= model.max_seq_length
        hits = search(client, "real", model, "Funding for scientific laboratory equipment", top_k=1)
        assert hits[0].document.metadata["filename"] == "science.pdf"
        assert hits[0].document.metadata["page"] == 1
