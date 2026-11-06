import pymupdf
import pytest

from grantpilot.documents import chunk_pages, extract_pdf


def test_extract_preserves_filename_and_physical_page_after_blank(tmp_path, make_pdf):
    path = make_pdf(tmp_path / "appel.pdf", ["First page.", "", "Third page."])
    with pytest.warns(UserWarning, match="PDF page 2"):
        pages = extract_pdf(path, source="nested/appel.pdf")
    assert [p.metadata["page"] for p in pages] == [1, 3]
    assert all(p.metadata["filename"] == "appel.pdf" for p in pages)
    assert all(p.metadata["source"] == "nested/appel.pdf" for p in pages)
    assert "Third page." in pages[1].page_content


def test_scanned_or_empty_pdf_is_not_silently_indexed(tmp_path, make_pdf):
    path = make_pdf(tmp_path / "empty.pdf", [""])
    with pytest.warns(UserWarning), pytest.raises(ValueError, match="No extractable text"):
        extract_pdf(path)


def test_encrypted_pdf_is_rejected(tmp_path, make_pdf):
    path = make_pdf(tmp_path / "original.pdf", ["Protected evidence."])
    encrypted = tmp_path / "locked.pdf"
    with pymupdf.open(path) as pdf:
        pdf.save(encrypted, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    with pytest.raises(ValueError, match="Encrypted"):
        extract_pdf(encrypted)


def test_chunk_budget_page_boundaries_offsets_and_stable_ids(tmp_path, make_pdf, tokenizer):
    text = "Research grants support laboratories.\n\n" * 18
    path = make_pdf(tmp_path / "pages.pdf", [text, "A different page about education."])
    pages = extract_pdf(path)
    chunks = chunk_pages(pages, tokenizer, chunk_size=30, chunk_overlap=5)
    assert len(chunks) > 2
    for chunk in chunks:
        assert len(tokenizer.encode(chunk.page_content)) <= 30
        original = pages[chunk.metadata["page"] - 1]
        start = chunk.metadata["start_index"]
        assert start >= 0
        assert original.page_content[start:start + len(chunk.page_content)] == chunk.page_content
        assert chunk.metadata["source"] == "pages.pdf"
        assert chunk.metadata["filename"] == "pages.pdf"
    assert len({c.metadata["chunk_id"] for c in chunks}) == len(chunks)
    again = chunk_pages(pages, tokenizer, chunk_size=30, chunk_overlap=5)
    assert [c.metadata for c in chunks] == [c.metadata for c in again]


@pytest.mark.parametrize("size,overlap", [(0, 0), (10, -1), (10, 10)])
def test_invalid_chunk_configuration(tokenizer, size, overlap):
    with pytest.raises(ValueError):
        chunk_pages([], tokenizer, chunk_size=size, chunk_overlap=overlap)
