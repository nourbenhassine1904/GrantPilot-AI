import re

import numpy as np
import pymupdf
import pytest


@pytest.fixture
def make_pdf():
    def create(path, pages):
        path.parent.mkdir(parents=True, exist_ok=True)
        with pymupdf.open() as pdf:
            for text in pages:
                page = pdf.new_page()
                if text:
                    page.insert_textbox((50, 50, 550, 750), text, fontsize=11)
            pdf.save(path)
        return path
    return create


class TestTokenizer:
    """Offline test double; integration tests use the actual MiniLM tokenizer."""
    __test__ = False

    def encode(self, text, *, add_special_tokens=False):
        return re.findall(r"\w+|[^\w\s]", text)

    def num_special_tokens_to_add(self):
        return 2


class TestEmbedder:
    __test__ = False
    tokenizer = TestTokenizer()
    max_seq_length = 256

    def encode(self, texts, **kwargs):
        vectors = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            vectors[i, 0 if "research" in text.lower() else 1] = 1
        return vectors


@pytest.fixture
def tokenizer():
    return TestTokenizer()


@pytest.fixture
def embedder():
    return TestEmbedder()
