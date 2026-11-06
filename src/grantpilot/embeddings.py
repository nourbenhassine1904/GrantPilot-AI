"""Lazy CPU-only local embeddings: no Groq dependency or credential needed."""

from grantpilot.config import EMBEDDING_MODEL


def load_embedder():
    # Import only on commands that need embeddings, after .env has been loaded.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL, device="cpu", trust_remote_code=False)


def embed_texts(model, texts: list[str]) -> list[list[float]]:
    return model.encode(
        texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False,
    ).tolist()
