"""PDF extraction and page-local, token-budgeted LangChain chunking."""

import hashlib
import warnings
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pymupdf
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def extract_pdf(path: Path, *, source: str | None = None) -> list[Document]:
    """Return nonempty pages; page is the physical PDF page number, starting at 1."""
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF: {path.name}")
    pages = []
    with pymupdf.open(path) as pdf:
        if pdf.needs_pass:
            raise ValueError(f"Encrypted PDF requires a password: {path.name}")
        for page_number, page in enumerate(pdf, start=1):
            text = page.get_text("text", sort=True).strip()
            if not text:
                warnings.warn(
                    f"{path.name}, PDF page {page_number}: no text; OCR is not enabled.",
                    stacklevel=2,
                )
                continue
            pages.append(Document(page_content=text, metadata={
                "source": source or path.name,
                "filename": path.name,
                "page": page_number,
            }))
    if not pages:
        raise ValueError(f"No extractable text in {path.name}; an OCR step may be needed.")
    return pages


def chunk_pages(
    pages: list[Document], tokenizer, *, chunk_size: int = 220, chunk_overlap: int = 32
) -> list[Document]:
    """Keep paragraphs where possible, never merge pages or silently truncate tokens."""
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("Require 0 <= chunk_overlap < chunk_size.")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=lambda text: len(tokenizer.encode(text, add_special_tokens=False)),
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = []
    for page in pages:
        previous_start = -1
        for index, text in enumerate(splitter.split_text(page.page_content)):
            # LangChain's built-in offset calculation assumes character overlap;
            # our overlap is in tokens. Resolve exact character offsets ourselves.
            start = page.page_content.find(text, previous_start + 1)
            if start < 0:
                raise ValueError("Chunk could not be located in its original PDF page.")
            chunk = Document(page_content=text, metadata={**page.metadata, "start_index": start})
            previous_start = start
            digest = hashlib.sha256(chunk.page_content.encode("utf-8")).hexdigest()
            identity = f"{page.metadata['source']}:{page.metadata['page']}:{index}:{digest}"
            chunk.metadata.update(chunk_index=index, chunk_id=str(uuid5(NAMESPACE_URL, identity)))
            chunks.append(chunk)
    return chunks
