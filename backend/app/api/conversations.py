"""Private conversation management and grounded RAG Q&A endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.documents import get_embedding_service_dep
from app.core.config import Settings, get_settings
from app.database.connection import get_db
from app.dependencies.auth import verify_csrf_token
from app.dependencies.permissions import get_current_membership
from app.models.membership import Membership
from app.models.user_session import UserSession
from app.schemas.auth import MessageResponse
from app.schemas.conversation import (
    AskQuestionRequest,
    AskQuestionResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    CreateConversationRequest,
)
from app.services import conversation_service, rag_service
from app.services.embedding_service import EmbeddingService
from app.services.llm_provider import (
    LLMConfigurationError,
    LLMProvider,
    get_llm_provider,
)

router = APIRouter(prefix="/conversations", tags=["Conversations"])


def get_llm_provider_dep(
    settings: Settings = Depends(get_settings),
) -> LLMProvider | None:
    """Resolve configured LLMProvider, deferring missing-config errors until generation."""
    try:
        return get_llm_provider(settings)
    except LLMConfigurationError:
        return None


@router.post(
    "",
    response_model=ConversationSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a private conversation",
    description=(
        "Creates a new private conversation owned by the authenticated user within the "
        "active organization. Requires session cookie, active membership, and `X-CSRF-Token`."
    ),
)
def create_conversation(
    payload: CreateConversationRequest | None = None,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> ConversationSummaryResponse:
    """Create a private conversation scoped strictly to the caller and active org."""
    title = payload.title if payload is not None else None
    return conversation_service.create_conversation(
        db=db,
        membership=membership,
        title=title,
    )


@router.get(
    "",
    response_model=ConversationListResponse,
    summary="List own conversations in the active organization",
    description="Returns paginated conversations belonging exclusively to the authenticated user.",
)
def list_conversations(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> ConversationListResponse:
    """List only the current user's conversations in the active organization."""
    return conversation_service.list_conversations(
        db=db,
        membership=membership,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get a private conversation and its messages",
    description="Owner-only access within the active organization. Organization admins cannot view other users' chats.",
)
def get_conversation(
    conversation_id: uuid.UUID,
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    """Retrieve one owned conversation and its ordered message history."""
    return conversation_service.get_conversation_with_messages(
        db=db,
        conversation_id=conversation_id,
        membership=membership,
    )


@router.delete(
    "/{conversation_id}",
    response_model=MessageResponse,
    summary="Delete a private conversation",
    description="Deletes an owned conversation and its messages. Requires `X-CSRF-Token`.",
)
def delete_conversation(
    conversation_id: uuid.UUID,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete an owned conversation and all of its messages."""
    conversation_service.delete_conversation(
        db=db,
        conversation_id=conversation_id,
        membership=membership,
    )
    return MessageResponse(message="Conversation deleted successfully.")


@router.post(
    "/{conversation_id}/messages",
    response_model=AskQuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ask a grounded question inside a private conversation",
    description=(
        "Retrieves authorized document chunks via pgvector, constructs an evidence-grounded "
        "prompt, calls the configured LLM provider, validates citations, and persists the Q&A turn."
    ),
)
async def ask_conversation_question(
    conversation_id: uuid.UUID,
    payload: AskQuestionRequest,
    _csrf_session: UserSession = Depends(verify_csrf_token),
    membership: Membership = Depends(get_current_membership),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    embedding_service: EmbeddingService = Depends(get_embedding_service_dep),
    llm_provider: LLMProvider | None = Depends(get_llm_provider_dep),
) -> AskQuestionResponse:
    """Submit a question and return a grounded answer or honest abstention."""
    return await rag_service.answer_conversation_question(
        db=db,
        settings=settings,
        membership=membership,
        conversation_id=conversation_id,
        question=payload.question,
        embedding_service=embedding_service,
        llm_provider=llm_provider,
    )
