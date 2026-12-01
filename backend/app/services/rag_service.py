"""End-to-end grounded RAG orchestration: authorize, retrieve, select, prompt, validate, persist."""

import asyncio
import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import bad_request_error
from app.models.membership import Membership
from app.models.message import AnswerStatus
from app.schemas.conversation import AskQuestionResponse
from app.services.citation_service import (
    ABSTENTION_NO_RELEVANT_MESSAGE,
    validate_citations,
)
from app.services.context_selection_service import select_context_evidence
from app.services.conversation_service import (
    get_owned_conversation,
    get_recent_messages_for_context,
    persist_exchange,
)
from app.services.embedding_service import EmbeddingGenerationError, EmbeddingService
from app.services.llm_provider import (
    LLMProvider,
    LLMProviderError,
    get_llm_provider,
)
from app.services.prompt_builder_service import build_rag_prompt
from app.services.retrieval_service import (
    RetrievalValidationError,
    embed_query_text,
    retrieve_authorized_chunks,
    validate_question,
)

logger = logging.getLogger(__name__)


async def answer_conversation_question(
    *,
    db: Session,
    settings: Settings,
    membership: Membership,
    conversation_id: uuid.UUID,
    question: str,
    embedding_service: EmbeddingService,
    llm_provider: LLMProvider | None = None,
) -> AskQuestionResponse:
    """Execute the full authorized RAG pipeline and persist the Q&A exchange."""
    try:
        cleaned_question = validate_question(
            question, max_chars=settings.rag_max_question_chars
        )
    except RetrievalValidationError as exc:
        raise bad_request_error(str(exc)) from exc

    # Verify ownership before performing query embedding, retrieval, or LLM calls.
    get_owned_conversation(db=db, conversation_id=conversation_id, membership=membership)

    recent_history = get_recent_messages_for_context(
        db=db,
        conversation_id=conversation_id,
        membership=membership,
        limit=settings.rag_max_history_messages,
    )

    try:
        query_vector = await asyncio.to_thread(
            embed_query_text,
            cleaned_question,
            embedding_service,
            settings.embedding_dimension,
        )
    except EmbeddingGenerationError as exc:
        logger.warning("Query embedding failed during RAG execution: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Query embedding service is temporarily unavailable.",
        ) from exc

    candidates = retrieve_authorized_chunks(
        db=db,
        membership=membership,
        query_vector=query_vector,
        settings=settings,
    )
    selection = select_context_evidence(candidates=candidates, settings=settings)

    if not selection.evidence_items:
        conversation_summary, user_msg, assistant_msg = persist_exchange(
            db=db,
            conversation_id=conversation_id,
            membership=membership,
            question=cleaned_question,
            answer=ABSTENTION_NO_RELEVANT_MESSAGE,
            answer_status=AnswerStatus.NO_RELEVANT_DOCUMENTS,
            citations=[],
            model_name=None,
        )
        logger.info(
            "RAG abstained (no relevant documents) conversation=%s user=%s org=%s candidates=%d",
            conversation_id,
            membership.user_id,
            membership.organization_id,
            selection.candidate_count,
        )
        return AskQuestionResponse(
            conversation=conversation_summary,
            user_message=user_msg,
            assistant_message=assistant_msg,
            citations=[],
            answer_status=AnswerStatus.NO_RELEVANT_DOCUMENTS,
            abstained=True,
        )

    try:
        provider = llm_provider or get_llm_provider(settings)
        built_prompt = build_rag_prompt(
            question=cleaned_question,
            evidence_items=selection.evidence_items,
            conversation_history=recent_history,
            settings=settings,
        )
        llm_response = await provider.generate(built_prompt.request)
    except LLMProviderError as exc:
        logger.warning(
            "LLM provider failed during RAG execution status=%d error_type=%s",
            exc.status_code,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.safe_message,
        ) from exc

    validation = validate_citations(
        llm_output=llm_response.output,
        evidence_items=selection.evidence_items,
    )

    conversation_summary, user_msg, assistant_msg = persist_exchange(
        db=db,
        conversation_id=conversation_id,
        membership=membership,
        question=cleaned_question,
        answer=validation.answer,
        answer_status=validation.answer_status,
        citations=validation.citations,
        model_name=llm_response.model_name,
    )

    logger.info(
        "RAG exchange persisted conversation=%s user=%s org=%s status=%s citations=%d rejected=%d",
        conversation_id,
        membership.user_id,
        membership.organization_id,
        validation.answer_status.value,
        len(validation.citations),
        len(validation.rejected_citation_ids),
    )

    return AskQuestionResponse(
        conversation=conversation_summary,
        user_message=user_msg,
        assistant_message=assistant_msg,
        citations=validation.citations,
        answer_status=validation.answer_status,
        abstained=validation.abstained,
    )
