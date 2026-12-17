"""Opt-in real Docker + MiniLM + CLI test, using only an isolated collection."""

import json
import os
import subprocess
import sys
from contextlib import closing
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient, models

from grantpilot.config import Settings


@pytest.mark.skipif(os.getenv("GRANTPILOT_SERVER_TEST") != "1", reason="Set GRANTPILOT_SERVER_TEST=1 for Docker + MiniLM + CLI integration")
def test_real_cli_with_docker_qdrant_without_groq(tmp_path, make_pdf):
    settings = Settings.from_env()
    collection = f"grantpilot_test_{uuid4().hex}"
    environment = {
        **os.environ, "QDRANT_COLLECTION": collection, "GROQ_API_KEY": "",
    }
    make_pdf(tmp_path / "science.pdf", ["Research grants fund scientific laboratory equipment."])
    with closing(QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)) as client:
        assert not client.collection_exists(collection)
        created = client.create_collection(collection, vectors_config=models.VectorParams(
            size=384, distance=models.Distance.COSINE))
        assert created
        try:
            def run(*args):
                return subprocess.run(
                    [sys.executable, "-m", "grantpilot", *args],
                    check=False,
                    env=environment, capture_output=True, text=True, encoding="utf-8",
                    timeout=180,
                )

            ingested = run("ingest", "--data-dir", str(tmp_path))
            assert ingested.returncode == 0, ingested.stderr
            found = run("search", "Funding for scientific laboratory equipment", "-k", "1")
            assert found.returncode == 0, found.stderr
            evidence = json.loads(found.stdout)
            assert evidence[0]["source"] == "science.pdf"
            assert evidence[0]["page"] == 1
            assert evidence[0]["filename"] == "science.pdf"
            missing_key = run("ask", "Funding for scientific laboratory equipment", "-k", "1")
            assert missing_key.returncode == 1
            assert "GROQ_API_KEY" in missing_key.stderr
        finally:
            if created and collection.startswith('grantpilot_test_') and client.collection_exists(collection):
                client.delete_collection(collection)
                assert not client.collection_exists(collection)
