"""Small environment-based configuration, with no required cloud credentials."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
VECTOR_SIZE = 384


@dataclass(frozen=True)
class Settings:
    qdrant_url: str = "http://127.0.0.1:6333"  # IPv4: compose binds 127.0.0.1 (localhost may try ::1 first)
    collection: str = "grantpilot_minilm_final_v1"
    qdrant_api_key: str | None = None
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"  # model of the reported agent benchmark

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(dotenv_path=".env", override=False)
        return cls(
            qdrant_url=os.getenv("QDRANT_URL", cls.qdrant_url),
            collection=os.getenv("QDRANT_COLLECTION", cls.collection),
            qdrant_api_key=os.getenv("QDRANT_API_KEY") or None,
            groq_api_key=os.getenv("GROQ_API_KEY") or None,
            groq_model=os.getenv("GROQ_MODEL", cls.groq_model),
        )
