"""Read-only verification of the final Qdrant collection against all three local PDFs."""
import hashlib
import json
import platform
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pymupdf

from grantpilot.config import EMBEDDING_MODEL, VECTOR_SIZE, Settings
from grantpilot.documents import chunk_pages, extract_pdf
from grantpilot.embeddings import load_embedder
from grantpilot.hybrid import section_ids
from grantpilot.index import connect


def verify(client, name, model):
    root = Path("data/raw")
    paths = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    expected = ["cluster5.pdf", "general_annexes.pdf", "general_intro.pdf"]
    if [p.relative_to(root).as_posix() for p in paths] != expected:
        raise ValueError("Expected exactly the three reference PDFs in data/raw")
    info = client.get_collection(name)
    vectors = info.config.params.vectors
    if vectors.size != VECTOR_SIZE or vectors.distance.value != "Cosine" or info.status.value != "green":
        raise ValueError("Unexpected collection configuration or health")
    points, offset = {}, None
    while True:
        batch, offset = client.scroll(name, limit=256, offset=offset, with_payload=True, with_vectors=True)
        for point in batch:
            v = np.asarray(point.vector)
            if point.id in points or v.shape != (VECTOR_SIZE,) or not np.isclose(np.linalg.norm(v), 1, atol=1e-4):
                raise ValueError(f"Duplicate ID or invalid vector: {point.id}")
            points[point.id] = point.payload
        if offset is None:
            break
    count = client.count(name, exact=True).count
    if len(points) != count:
        raise ValueError("Inconsistent count")
    sections = sorted({s for ctx in section_ids(list(points.values())) for s in ctx})
    docs = {}
    for path in paths:
        with pymupdf.open(path) as pdf:
            total = len(pdf)
        pages = extract_pdf(path)
        texts = {p.metadata["page"]: p.page_content for p in pages}
        chunks = chunk_pages(pages, model.tokenizer)
        lengths, covered = [], set()
        for chunk in chunks:
            meta, text = chunk.metadata, chunk.page_content
            page = meta["page"]
            covered.add(page)
            lengths.append(len(model.tokenizer.encode(text, add_special_tokens=True)))
            if not texts[page].startswith(text, meta["start_index"]) or points.pop(meta["chunk_id"], None) != {
                **meta, "text": text, "embedding_model": EMBEDDING_MODEL
            }:
                raise ValueError(f"Missing or different chunk: {meta}")
        if covered != set(texts) or max(lengths) > model.max_seq_length:
            raise ValueError(f"Missing page or truncated chunk: {path.name}")
        docs[path.name] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), pages=total,
                               represented=len(covered), blank=sorted(set(range(1, total + 1)) - covered),
                               chunks=len(chunks), max_tokens_with_specials=max(lengths))
    if points:
        raise ValueError(f"{len(points)} extra points")
    return dict(collection=name, points=count, dimension=vectors.size, distance=vectors.distance.value,
                model=EMBEDDING_MODEL, max_length=model.max_seq_length, python=platform.python_version(),
                versions={p: version(p) for p in ("PyMuPDF", "langchain-text-splitters", "sentence-transformers",
                                                  "transformers", "torch", "qdrant-client", "langchain-core", "langgraph", "mcp")},
                documents=docs, derived_sections=sections)


if __name__ == "__main__":
    settings = Settings.from_env()
    with closing(connect(settings)) as client:
        print(json.dumps(verify(client, settings.collection, load_embedder()), indent=2))
