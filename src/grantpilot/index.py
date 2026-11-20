"""Qdrant indexing and retrieval with deterministic IDs and source metadata."""

from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from qdrant_client import QdrantClient, models

from grantpilot.config import EMBEDDING_MODEL, VECTOR_SIZE, Settings
from grantpilot.documents import chunk_pages, extract_pdf
from grantpilot.embeddings import embed_texts


@dataclass(frozen=True)
class SearchHit:
    document: Document
    score: float


def connect(settings: Settings) -> QdrantClient:
    return QdrantClient(
        url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=30,
    )


def ensure_collection(client: QdrantClient, collection: str) -> None:
    if not client.collection_exists(collection):
        client.create_collection(
            collection_name=collection,
            vectors_config=models.VectorParams(size=VECTOR_SIZE, distance=models.Distance.COSINE),
        )
    vectors = client.get_collection(collection).config.params.vectors
    if not isinstance(vectors, models.VectorParams) or (
        vectors.size != VECTOR_SIZE or vectors.distance != models.Distance.COSINE
    ):
        raise ValueError("Incompatible Qdrant collection; use a new QDRANT_COLLECTION.")


def ingest_directory(client: QdrantClient, collection: str, model, directory: Path) -> int:
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f"PDF directory does not exist: {directory}")
    paths = sorted(p for p in directory.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    if not paths:
        raise ValueError(f"No PDF files in {directory}")
    ensure_collection(client, collection)
    total = 0
    for path in paths:
        source = path.relative_to(directory).as_posix()
        pages = extract_pdf(path, source=source)
        # Reserve the actual tokenizer's special-token budget (MiniLM limit: 256).
        budget = min(220, model.max_seq_length - model.tokenizer.num_special_tokens_to_add())
        chunks = chunk_pages(pages, model.tokenizer, chunk_size=budget, chunk_overlap=min(32, budget - 1))
        ids = [chunk.metadata["chunk_id"] for chunk in chunks]
        for start in range(0, len(chunks), 32):
            batch = chunks[start:start + 32]
            vectors = embed_texts(model, [chunk.page_content for chunk in batch])
            points = [models.PointStruct(
                id=chunk.metadata["chunk_id"], vector=vector,
                payload={"text": chunk.page_content, **chunk.metadata, "embedding_model": EMBEDDING_MODEL},
            ) for chunk, vector in zip(batch, vectors, strict=True)]
            client.upsert(collection_name=collection, points=points, wait=True)
        # Prune obsolete chunks only AFTER successful replacement uploads.
        client.delete(
            collection_name=collection,
            points_selector=models.FilterSelector(filter=models.Filter(
                must=[models.FieldCondition(key="source", match=models.MatchValue(value=source))],
                must_not=[models.HasIdCondition(has_id=ids)],
            )),
            wait=True,
        )
        total += len(chunks)
    return total


def search(
    client: QdrantClient, collection: str, model, question: str, *,
    top_k: int = 5, score_threshold: float = 0.25,
) -> list[SearchHit]:
    if not question.strip():
        raise ValueError("Question must not be empty.")
    if top_k < 1 or not -1 <= score_threshold <= 1:
        raise ValueError("Require top_k >= 1 and a cosine threshold between -1 and 1.")
    if not client.collection_exists(collection):
        return []
    response = client.query_points(
        collection_name=collection,
        query=embed_texts(model, [question])[0],
        query_filter=models.Filter(must=[models.FieldCondition(
            key="embedding_model", match=models.MatchValue(value=EMBEDDING_MODEL),
        )]),
        limit=top_k, score_threshold=score_threshold, with_payload=True,
    )
    return [hit_from_payload(point.payload, float(point.score)) for point in response.points]


def hit_from_payload(payload: dict | None, score: float) -> SearchHit:
    """Validated SearchHit from an indexed payload (text + citation metadata)."""
    payload = dict(payload or {})
    text = payload.pop("text", None)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Invalid indexed text; re-ingest the source PDFs.")
    if (
        not isinstance(payload.get("filename"), str)
        or not isinstance(payload.get("source"), str)
        or type(payload.get("page")) is not int
        or payload["page"] < 1
    ):
        raise ValueError("Invalid citation metadata; re-ingest the source PDFs.")
    return SearchHit(Document(page_content=text, metadata=payload), score)
