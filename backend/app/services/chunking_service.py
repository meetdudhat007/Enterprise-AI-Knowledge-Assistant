"""Paragraph-aware character chunking service preserving page metadata."""

from dataclasses import dataclass

from app.services.text_cleaning_service import clean_text
from app.services.text_extraction_service import ExtractedPage


@dataclass(frozen=True)
class ChunkCandidate:
    """Cleaned text chunk with deterministic index and page metadata."""

    chunk_index: int
    content: str
    page_start: int | None
    page_end: int | None
    character_count: int


def _split_long_paragraph(
    paragraph: str, chunk_size: int, chunk_overlap: int
) -> list[str]:
    """Split an oversized paragraph into overlapping chunks preferring word boundaries."""
    pieces: list[str] = []
    start = 0
    length = len(paragraph)

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            # Prefer breaking on whitespace inside the second half of the window
            boundary = paragraph.rfind(" ", start + max(1, chunk_size // 2), end)
            if boundary > start:
                end = boundary

        segment = paragraph[start:end].strip()
        if segment:
            pieces.append(segment)

        if end >= length:
            break

        next_start = max(start + 1, end - chunk_overlap)
        # Advance past leading whitespace so next chunk starts cleanly
        while next_start < length and paragraph[next_start].isspace():
            next_start += 1
        start = next_start

    return pieces


def _chunk_single_text(
    text: str, chunk_size: int, chunk_overlap: int
) -> list[str]:
    """Split a cleaned block of text into paragraph-aware overlapping chunks."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return []

    raw_chunks: list[str] = []
    current = ""

    def _flush_current() -> None:
        nonlocal current
        if current.strip():
            raw_chunks.append(current.strip())
        current = ""

    for paragraph in paragraphs:
        if len(paragraph) > chunk_size:
            if current:
                _flush_current()
                # Carry overlap tail into the oversized paragraph split if helpful
            for piece in _split_long_paragraph(paragraph, chunk_size, chunk_overlap):
                raw_chunks.append(piece)
            continue

        if not current:
            current = paragraph
            continue

        candidate = f"{current}\n\n{paragraph}"
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            prev_text = current
            _flush_current()
            if chunk_overlap > 0:
                overlap_tail = prev_text[-chunk_overlap:].lstrip()
                # Snap overlap tail to a word boundary if possible
                space_idx = overlap_tail.find(" ")
                if 0 < space_idx < len(overlap_tail) - 1:
                    overlap_tail = overlap_tail[space_idx + 1 :]
                if overlap_tail and len(overlap_tail) + 2 + len(paragraph) <= chunk_size:
                    current = f"{overlap_tail}\n\n{paragraph}"
                    continue
            current = paragraph

    _flush_current()
    return [c for c in raw_chunks if c.strip()]


def chunk_extracted_pages(
    pages: list[ExtractedPage],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[ChunkCandidate]:
    """Clean and chunk extracted pages while preserving accurate page references."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size.")

    results: list[ChunkCandidate] = []
    next_index = 0

    for page in pages:
        cleaned = clean_text(page.text)
        if not cleaned:
            continue

        for chunk_text in _chunk_single_text(cleaned, chunk_size, chunk_overlap):
            results.append(
                ChunkCandidate(
                    chunk_index=next_index,
                    content=chunk_text,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    character_count=len(chunk_text),
                )
            )
            next_index += 1

    return results
