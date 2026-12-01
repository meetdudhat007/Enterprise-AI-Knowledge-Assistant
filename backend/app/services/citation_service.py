"""Citation validation, verified metadata mapping, and honest abstention logic."""

import logging
import re
from dataclasses import dataclass

from app.models.message import AnswerStatus
from app.schemas.conversation import CitationResponse
from app.services.context_selection_service import SelectedEvidence
from app.services.llm_provider import LLMStructuredOutput

logger = logging.getLogger(__name__)

ABSTENTION_NO_RELEVANT_MESSAGE = (
    "I couldn't find enough relevant information in your accessible documents "
    "to answer that question reliably."
)
ABSTENTION_INSUFFICIENT_EVIDENCE_MESSAGE = (
    "I found related excerpts in your documents, but there isn't enough clear "
    "evidence to answer that question reliably."
)

_CITATION_ID_RE = re.compile(r"^S\d+$")
_INLINE_CITATION_RE = re.compile(r"\[(S\d+)\]")


@dataclass(frozen=True)
class CitationValidationResult:
    """Validated answer, status, and backend-mapped source citations."""

    answer: str
    answer_status: AnswerStatus
    abstained: bool
    citations: list[CitationResponse]
    rejected_citation_ids: list[str]


def _strip_unverified_inline_citations(
    answer: str,
    valid_ids: set[str],
) -> str:
    """Remove inline bracket citations that do not map to supplied evidence."""

    def _replace(match: re.Match[str]) -> str:
        cid = match.group(1)
        return match.group(0) if cid in valid_ids else ""

    cleaned = _INLINE_CITATION_RE.sub(_replace, answer)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned


def validate_citations(
    *,
    llm_output: LLMStructuredOutput,
    evidence_items: list[SelectedEvidence],
) -> CitationValidationResult:
    """Verify every model citation against supplied evidence; abstain if ungrounded."""
    evidence_map: dict[str, SelectedEvidence] = {
        item.citation_id: item for item in evidence_items
    }

    if llm_output.insufficient_evidence:
        answer_text = llm_output.answer.strip() or ABSTENTION_INSUFFICIENT_EVIDENCE_MESSAGE
        return CitationValidationResult(
            answer=answer_text,
            answer_status=AnswerStatus.INSUFFICIENT_EVIDENCE,
            abstained=True,
            citations=[],
            rejected_citation_ids=[],
        )

    valid_citations: list[CitationResponse] = []
    seen_valid: set[str] = set()
    rejected_ids: list[str] = []

    for raw_id in llm_output.cited_source_ids:
        normalized_id = raw_id.strip().upper()
        if not _CITATION_ID_RE.match(normalized_id) or normalized_id not in evidence_map:
            rejected_ids.append(raw_id)
            continue
        if normalized_id in seen_valid:
            continue
        seen_valid.add(normalized_id)
        source = evidence_map[normalized_id]
        # Construct all citation metadata strictly from backend-verified source records.
        valid_citations.append(
            CitationResponse(
                citation_id=source.citation_id,
                document_id=source.document_id,
                document_name=source.document_name,
                chunk_id=source.chunk_id,
                page_number=source.page_start,
                page_end=source.page_end,
                excerpt=source.excerpt,
                similarity_score=source.similarity_score,
            )
        )

    # Also detect inline markers referencing unknown source IDs.
    for inline_id in _INLINE_CITATION_RE.findall(llm_output.answer):
        if inline_id not in evidence_map and inline_id not in rejected_ids:
            rejected_ids.append(inline_id)

    if rejected_ids:
        logger.warning(
            "Filtered %d unverified citation identifier(s) from model output",
            len(rejected_ids),
        )

    cleaned_answer = _strip_unverified_inline_citations(
        llm_output.answer,
        valid_ids=set(evidence_map.keys()),
    )

    if not cleaned_answer or not valid_citations:
        return CitationValidationResult(
            answer=ABSTENTION_INSUFFICIENT_EVIDENCE_MESSAGE,
            answer_status=AnswerStatus.INSUFFICIENT_EVIDENCE,
            abstained=True,
            citations=[],
            rejected_citation_ids=rejected_ids,
        )

    return CitationValidationResult(
        answer=cleaned_answer,
        answer_status=AnswerStatus.ANSWERED,
        abstained=False,
        citations=valid_citations,
        rejected_citation_ids=rejected_ids,
    )
