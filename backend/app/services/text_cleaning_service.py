"""Non-destructive text cleaning and normalization for untrusted document content."""

import re

# Match C0 control chars except \t (0x09), \n (0x0A), \r (0x0D) and DEL (0x7F)
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_HORIZONTAL_SPACE_RE = re.compile(r"[^\S\n]+")
_EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")


def clean_text(raw_text: str) -> str:
    """Normalize line endings and whitespace while preserving paragraphs, Unicode, and punctuation."""
    if not raw_text:
        return ""

    # Normalize CRLF and lone CR to LF
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    # Strip NUL and invalid control characters without touching Unicode or punctuation
    text = _CONTROL_CHARS_RE.sub("", text)

    # Collapse horizontal whitespace per line while preserving paragraph line breaks
    cleaned_lines = [
        _HORIZONTAL_SPACE_RE.sub(" ", line).strip()
        for line in text.split("\n")
    ]
    text = "\n".join(cleaned_lines)

    # Collapse 3+ consecutive newlines to double newline (paragraph boundary)
    text = _EXCESS_NEWLINES_RE.sub("\n\n", text)

    return text.strip()
