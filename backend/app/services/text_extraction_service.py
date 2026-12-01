"""Text extraction services for PDF (PyMuPDF) and plain-text (UTF-8) documents."""

from dataclasses import dataclass

import pymupdf


class TextExtractionError(Exception):
    """Domain error with a safe error code and user-facing message."""

    def __init__(self, code: str, safe_message: str) -> None:
        super().__init__(safe_message)
        self.code = code
        self.safe_message = safe_message


@dataclass(frozen=True)
class ExtractedPage:
    """Extracted text for a single page (or unpaged text document)."""

    page_number: int | None
    text: str


@dataclass(frozen=True)
class ExtractionResult:
    """Complete extracted content and page count metadata."""

    pages: list[ExtractedPage]
    page_count: int | None


def extract_pdf_bytes(data: bytes, max_pages: int = 500) -> ExtractionResult:
    """Extract text page by page from a PDF using PyMuPDF."""
    if not data[:16].lstrip().startswith(b"%PDF-"):
        raise TextExtractionError(
            "INVALID_PDF_SIGNATURE",
            "File content is not a valid PDF document.",
        )

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise TextExtractionError(
            "CORRUPT_PDF",
            "PDF file is corrupted or cannot be parsed.",
        ) from exc

    with doc:
        if doc.is_encrypted or doc.needs_pass:
            raise TextExtractionError(
                "ENCRYPTED_PDF",
                "Encrypted or password-protected PDFs are not supported.",
            )

        total_pages = doc.page_count
        if total_pages <= 0:
            raise TextExtractionError(
                "EMPTY_PDF",
                "PDF document contains no pages.",
            )
        if total_pages > max_pages:
            raise TextExtractionError(
                "PAGE_LIMIT_EXCEEDED",
                f"PDF exceeds the maximum supported limit of {max_pages} pages.",
            )

        pages: list[ExtractedPage] = []
        has_text = False
        for idx in range(total_pages):
            try:
                raw_text = doc.load_page(idx).get_text("text") or ""
            except Exception as exc:
                raise TextExtractionError(
                    "PDF_PAGE_EXTRACTION_FAILED",
                    "Failed to extract text from one or more PDF pages.",
                ) from exc
            if raw_text.strip():
                has_text = True
            pages.append(ExtractedPage(page_number=idx + 1, text=raw_text))

        if not has_text:
            raise TextExtractionError(
                "NO_EXTRACTABLE_TEXT",
                "PDF contains no extractable text. Scanned PDFs requiring OCR are not supported.",
            )

        return ExtractionResult(pages=pages, page_count=total_pages)


def extract_txt_bytes(data: bytes) -> ExtractionResult:
    """Decode a UTF-8 / UTF-8-BOM plain-text file explicitly without silent corruption."""
    if b"\x00" in data:
        raise TextExtractionError(
            "INVALID_TEXT_CONTENT",
            "Plain-text files cannot contain binary null bytes.",
        )

    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise TextExtractionError(
            "INVALID_TEXT_ENCODING",
            "Plain-text file must be valid UTF-8 encoded.",
        ) from exc

    if not decoded.strip():
        raise TextExtractionError(
            "NO_EXTRACTABLE_TEXT",
            "Plain-text file contains no readable text.",
        )

    return ExtractionResult(
        pages=[ExtractedPage(page_number=None, text=decoded)],
        page_count=None,
    )


def extract_text_from_bytes(
    data: bytes,
    file_extension: str,
    max_pdf_pages: int = 500,
) -> ExtractionResult:
    """Dispatch text extraction based on validated file extension."""
    ext = file_extension.lower().lstrip(".")
    if ext == "pdf":
        return extract_pdf_bytes(data=data, max_pages=max_pdf_pages)
    if ext == "txt":
        return extract_txt_bytes(data=data)
    raise TextExtractionError(
        "UNSUPPORTED_FILE_TYPE",
        "Unsupported file type for extraction.",
    )
