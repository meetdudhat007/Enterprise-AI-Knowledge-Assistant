"""Tests for PDF/TXT extraction, non-destructive cleaning, and chunking."""

import pymupdf
import pytest

from app.services.chunking_service import chunk_extracted_pages
from app.services.text_cleaning_service import clean_text
from app.services.text_extraction_service import (
    ExtractedPage,
    TextExtractionError,
    extract_pdf_bytes,
    extract_txt_bytes,
)


def _build_pdf_bytes(page_texts: list[str], encrypt_password: str | None = None) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    if encrypt_password:
        data = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw=encrypt_password,
            owner_pw="owner-secret",
        )
    else:
        data = doc.tobytes()
    doc.close()
    return data


def test_pdf_extraction_multipage_empty_and_encrypted() -> None:
    """Extract multi-page PDF preserving pages, and reject empty or encrypted PDFs."""
    pdf_bytes = _build_pdf_bytes(["First page content.", "", "Third page content."])
    result = extract_pdf_bytes(pdf_bytes)

    assert result.page_count == 3
    assert len(result.pages) == 3
    assert result.pages[0].page_number == 1
    assert "First page content." in result.pages[0].text
    assert result.pages[1].page_number == 2
    assert result.pages[2].page_number == 3
    assert "Third page content." in result.pages[2].text

    empty_pdf = _build_pdf_bytes(["", "   "])
    with pytest.raises(TextExtractionError) as exc_empty:
        extract_pdf_bytes(empty_pdf)
    assert exc_empty.value.code == "NO_EXTRACTABLE_TEXT"

    encrypted_pdf = _build_pdf_bytes(["Secret page"], encrypt_password="user-pw")
    with pytest.raises(TextExtractionError) as exc_enc:
        extract_pdf_bytes(encrypted_pdf)
    assert exc_enc.value.code == "ENCRYPTED_PDF"


def test_txt_extraction_utf8_bom_unicode_and_errors() -> None:
    """Extract UTF-8 and UTF-8-BOM text while rejecting invalid byte sequences."""
    sample = "Café résumé — αβγ 日本語\n\nSecond paragraph."
    utf8_result = extract_txt_bytes(sample.encode("utf-8"))
    assert utf8_result.page_count is None
    assert utf8_result.pages[0].page_number is None
    assert utf8_result.pages[0].text == sample

    bom_bytes = b"\xef\xbb\xbf" + sample.encode("utf-8")
    bom_result = extract_txt_bytes(bom_bytes)
    assert not bom_result.pages[0].text.startswith("\ufeff")
    assert bom_result.pages[0].text == sample

    with pytest.raises(TextExtractionError) as exc_bad:
        extract_txt_bytes(b"\xff\xfe\xfd\x80")
    assert exc_bad.value.code == "INVALID_TEXT_ENCODING"

    with pytest.raises(TextExtractionError) as exc_nul:
        extract_txt_bytes(b"hello\x00world")
    assert exc_nul.value.code == "INVALID_TEXT_CONTENT"


def test_text_cleaning_preserves_meaning_and_strips_control_chars() -> None:
    """Normalize line endings and whitespace without destroying Unicode or punctuation."""
    raw = "Line one!\r\nLine\x00   two.\r\n\r\n\r\n\r\nParagraph 2: €100, 50% — Café?"
    cleaned = clean_text(raw)

    assert "\r" not in cleaned
    assert "\x00" not in cleaned
    assert "Line one!\nLine two.\n\nParagraph 2: €100, 50% — Café?" == cleaned


def test_chunking_paragraph_aware_overlap_long_paragraphs_and_pages() -> None:
    """Chunking produces non-empty sequential chunks with overlap and accurate pages."""
    short = chunk_extracted_pages(
        [ExtractedPage(page_number=None, text="Short note.")],
        chunk_size=100,
        chunk_overlap=20,
    )
    assert len(short) == 1
    assert short[0].chunk_index == 0
    assert short[0].page_start is None
    assert short[0].page_end is None

    # Empty text produces zero chunks
    assert chunk_extracted_pages([ExtractedPage(page_number=1, text="   \n\n  ")]) == []

    # Long paragraph & multi-page PDF
    long_para = " ".join(f"word{i}" for i in range(180))
    pages = [
        ExtractedPage(page_number=1, text=f"Intro paragraph.\n\n{long_para}"),
        ExtractedPage(page_number=2, text="Page 2 café unicode 🚀.\n\nAnother paragraph."),
    ]
    chunks = chunk_extracted_pages(pages, chunk_size=250, chunk_overlap=50)

    assert len(chunks) > 3
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.character_count == len(c.content) and c.character_count > 0 for c in chunks)
    assert all(len(c.content) <= 250 for c in chunks)
    assert any(c.page_start == 1 and c.page_end == 1 for c in chunks)
    assert any(c.page_start == 2 and c.page_end == 2 and "🚀" in c.content for c in chunks)
    # Verify overlap exists between adjacent split pieces of the long paragraph
    assert any(
        chunks[i].content[-20:] in chunks[i + 1].content or
        any(w in chunks[i + 1].content for w in chunks[i].content.split()[-5:])
        for i in range(len(chunks) - 1)
    )
