"""Pydantic request and response schemas for private conversations and grounded RAG Q&A."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.message import AnswerStatus, MessageRole


class CreateConversationRequest(BaseModel):
    """Optional custom title when creating a private conversation."""

    title: str | None = Field(default=None, max_length=255)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Conversation title must not be blank.")
        return cleaned


class AskQuestionRequest(BaseModel):
    """Question payload submitted to a private conversation."""

    question: str = Field(min_length=1, max_length=10000)

    @field_validator("question")
    @classmethod
    def validate_question_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question must not be empty.")
        return cleaned


class CitationResponse(BaseModel):
    """Backend-verified citation pointing to an authorized retrieved chunk."""

    citation_id: str
    document_id: uuid.UUID
    document_name: str
    chunk_id: uuid.UUID
    page_number: int | None = None
    page_end: int | None = None
    excerpt: str
    similarity_score: float


class ConversationSummaryResponse(BaseModel):
    """Safe conversation metadata scoped strictly to owner and active organization."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """Paginated list of the authenticated user's conversations."""

    items: list[ConversationSummaryResponse]
    total: int
    limit: int
    offset: int


class MessageItemResponse(BaseModel):
    """Persisted user or assistant message with validated citations."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: MessageRole
    content: str
    answer_status: AnswerStatus | None = None
    citations: list[CitationResponse] = Field(default_factory=list)
    model_name: str | None = None
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    """Conversation metadata paired with ordered message history."""

    conversation: ConversationSummaryResponse
    messages: list[MessageItemResponse]


class AskQuestionResponse(BaseModel):
    """Grounded RAG answer (or explicit abstention) persisted into the conversation."""

    conversation: ConversationSummaryResponse
    user_message: MessageItemResponse
    assistant_message: MessageItemResponse
    citations: list[CitationResponse] = Field(default_factory=list)
    answer_status: AnswerStatus
    abstained: bool
