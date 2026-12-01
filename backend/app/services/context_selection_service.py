"""Evidence ranking, diversity filtering, deduplication, and context-budget selection."""

import re
import uuid
from dataclasses import dataclass

from app.core.config import Settings
from app.services.retrieval_service import RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_WHITESPACE_RE = re.compile(r"\s+")
_MAX_EXCERPT_CHARS = 280


@dataclass(frozen=True)
class SelectedEvidence:
    """Validated evidence item assigned a temporary citation identifier (S1, S2, ...)."""

    citation_id: str
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    chunk_index: int
    page_start: int | None
    page_end: int | None
    content: str
    excerpt: str
    similarity_score: float


@dataclass(frozen=True)
class ContextSelectionResult:
    """Structured selection outcome preserving traceability and budget metrics."""

    evidence_items: list[SelectedEvidence]
    candidate_count: int
    above_threshold_count: int
    total_chars: int
    dropped_duplicates: int
    dropped_per_doc_cap: int
    dropped_budget: int


def _normalize_for_dedup(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text.strip().lower())


def _token_set(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _jaccard_similarity(tokens_a: set[str], tokens_b: set[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return intersection / union if union > 0 else 0.0


def _build_excerpt(text: str, max_chars: int = _MAX_EXCERPT_CHARS) -> str:
    cleaned = _WHITESPACE_RE.sub(" ", text).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    clipped = cleaned[: max_chars - 3].rsplit(" ", 1)[0].strip()
    if not clipped:
        clipped = cleaned[: max_chars - 3].strip()
    return f"{clipped}..."


def select_context_evidence(
    candidates: list[RetrievedChunk],
    settings: Settings,
    *,
    min_similarity: float | None = None,
    max_context_chunks: int | None = None,
    max_chunks_per_document: int | None = None,
    max_context_chars: int | None = None,
    duplicate_similarity_threshold: float | None = None,
) -> ContextSelectionResult:
    """Rank candidates, filter by relevance threshold, deduplicate, and enforce context budget."""
    threshold = (
        settings.retrieval_min_similarity if min_similarity is None else min_similarity
    )
    chunk_limit = (
        settings.retrieval_max_context_chunks
        if max_context_chunks is None
        else max_context_chunks
    )
    per_doc_limit = (
        settings.retrieval_max_chunks_per_document
        if max_chunks_per_document is None
        else max_chunks_per_document
    )
    char_budget = (
        settings.rag_max_context_chars
        if max_context_chars is None
        else max_context_chars
    )
    dup_threshold = (
        settings.rag_duplicate_similarity_threshold
        if duplicate_similarity_threshold is None
        else duplicate_similarity_threshold
    )

    above_threshold = [
        item for item in candidates if item.similarity_score >= threshold
    ]
    ranked = sorted(
        above_threshold,
        key=lambda item: (-item.similarity_score, str(item.document_id), item.chunk_index),
    )

    selected_raw: list[RetrievedChunk] = []
    seen_normalized: set[str] = set()
    selected_token_sets: list[set[str]] = []
    per_doc_counts: dict[uuid.UUID, int] = {}

    total_chars = 0
    dropped_duplicates = 0
    dropped_per_doc_cap = 0
    dropped_budget = 0

    for candidate in ranked:
        if len(selected_raw) >= chunk_limit:
            dropped_budget += 1
            continue

        norm_text = _normalize_for_dedup(candidate.content)
        cand_tokens = _token_set(norm_text)
        if norm_text in seen_normalized or any(
            _jaccard_similarity(cand_tokens, existing_tokens) >= dup_threshold
            for existing_tokens in selected_token_sets
        ):
            dropped_duplicates += 1
            continue

        current_doc_count = per_doc_counts.get(candidate.document_id, 0)
        if current_doc_count >= per_doc_limit:
            dropped_per_doc_cap += 1
            continue

        # Never truncate chunk text mid-evidence; skip if it does not fit the remaining budget.
        chunk_len = len(candidate.content)
        if total_chars + chunk_len > char_budget:
            dropped_budget += 1
            continue

        selected_raw.append(candidate)
        seen_normalized.add(norm_text)
        selected_token_sets.append(cand_tokens)
        per_doc_counts[candidate.document_id] = current_doc_count + 1
        total_chars += chunk_len

    evidence_items: list[SelectedEvidence] = []
    for index, item in enumerate(selected_raw, start=1):
        evidence_items.append(
            SelectedEvidence(
                citation_id=f"S{index}",
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                document_name=item.document_name,
                chunk_index=item.chunk_index,
                page_start=item.page_start,
                page_end=item.page_end,
                content=item.content,
                excerpt=_build_excerpt(item.content),
                similarity_score=item.similarity_score,
            )
        )

    return ContextSelectionResult(
        evidence_items=evidence_items,
        candidate_count=len(candidates),
        above_threshold_count=len(above_threshold),
        total_chars=total_chars,
        dropped_duplicates=dropped_duplicates,
        dropped_per_doc_cap=dropped_per_doc_cap,
        dropped_budget=dropped_budget,
    )
