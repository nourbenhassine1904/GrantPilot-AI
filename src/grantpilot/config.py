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

    provider: str = "disabled"
    ollama_model: str = "qwen3:4b-instruct"
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_context: int = 8192
    ollama_timeout: int = 180
    ollama_predict: int = 768

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(dotenv_path=".env", override=False)
        provider = os.getenv("GRANTPILOT_PROVIDER", "disabled").lower()
        if os.getenv("GRANTPILOT_MODE") == "offline":
            provider = "disabled"
        elif os.getenv("GRANTPILOT_MODE") == "live" and provider not in ("groq", "ollama"):
            provider = "ollama"  # live without an explicit provider stays local; Groq must be chosen by name
        return cls(
            provider=provider,
            ollama_model=os.getenv("OLLAMA_MODEL", cls.ollama_model),
            ollama_url=os.getenv("OLLAMA_BASE_URL", cls.ollama_url).rstrip("/"),
            ollama_context=int(os.getenv("OLLAMA_NUM_CTX", cls.ollama_context)),
            ollama_timeout=int(os.getenv("OLLAMA_TIMEOUT", cls.ollama_timeout)),
            ollama_predict=int(os.getenv("OLLAMA_NUM_PREDICT", cls.ollama_predict)),
            qdrant_url=os.getenv("QDRANT_URL", cls.qdrant_url),
            collection=os.getenv("QDRANT_COLLECTION", cls.collection),
            qdrant_api_key=os.getenv("QDRANT_API_KEY") or None,
            groq_api_key=os.getenv("GROQ_API_KEY") or None,
            groq_model=os.getenv("GROQ_MODEL", cls.groq_model),
        )
