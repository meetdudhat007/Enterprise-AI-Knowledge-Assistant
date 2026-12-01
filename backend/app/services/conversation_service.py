"""Private conversation and message persistence scoped strictly to owner and org."""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import forbidden_error, not_found_error
from app.core.security import utcnow
from app.models.conversation import Conversation
from app.models.membership import Membership
from app.models.message import AnswerStatus, Message, MessageRole
from app.schemas.conversation import (
    CitationResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    MessageItemResponse,
)

DEFAULT_CONVERSATION_TITLE = "New conversation"
_MAX_AUTO_TITLE_CHARS = 80


def _assert_active_membership(membership: Membership) -> None:
    if not membership.is_active:
        raise forbidden_error("Active organization membership is required.")


def _derive_conversation_title(question: str) -> str:
    collapsed = " ".join(question.strip().split())
    if not collapsed:
        return DEFAULT_CONVERSATION_TITLE
    if len(collapsed) <= _MAX_AUTO_TITLE_CHARS:
        return collapsed
    clipped = collapsed[: _MAX_AUTO_TITLE_CHARS - 3].rsplit(" ", 1)[0].strip()
    return f"{clipped}..." if clipped else f"{collapsed[: _MAX_AUTO_TITLE_CHARS - 3]}..."


def _to_message_response(message: Message) -> MessageItemResponse:
    citations = [
        CitationResponse.model_validate(item)
        for item in (message.citations_json or [])
    ]
    return MessageItemResponse(
        id=message.id,
        conversation_id=message.conversation_id,
        role=MessageRole(message.role),
        content=message.content,
        answer_status=AnswerStatus(message.answer_status)
        if message.answer_status is not None
        else None,
        citations=citations,
        model_name=message.model_name,
        created_at=message.created_at,
    )


def get_owned_conversation(
    db: Session,
    conversation_id: uuid.UUID,
    membership: Membership,
    *,
    for_update: bool = False,
) -> Conversation:
    """Fetch a private conversation strictly matching active organization and owner user."""
    _assert_active_membership(membership)
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.organization_id == membership.organization_id,
        Conversation.owner_id == membership.user_id,
    )
    if for_update:
        stmt = stmt.with_for_update()

    conversation = db.scalars(stmt).first()
    if conversation is None:
        raise not_found_error("Conversation not found.")
    return conversation


def create_conversation(
    db: Session,
    membership: Membership,
    title: str | None = None,
) -> ConversationSummaryResponse:
    """Create a new private conversation owned by the caller in the active org."""
    _assert_active_membership(membership)
    now = utcnow()
    conversation = Conversation(
        organization_id=membership.organization_id,
        owner_id=membership.user_id,
        title=title.strip() if title and title.strip() else DEFAULT_CONVERSATION_TITLE,
        created_at=now,
        updated_at=now,
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return ConversationSummaryResponse.model_validate(conversation)


def list_conversations(
    db: Session,
    membership: Membership,
    *,
    limit: int = 50,
    offset: int = 0,
) -> ConversationListResponse:
    """Return paginated conversations belonging exclusively to the current user and org."""
    _assert_active_membership(membership)
    base_filter = (
        Conversation.organization_id == membership.organization_id,
        Conversation.owner_id == membership.user_id,
    )
    total = db.scalar(select(func.count(Conversation.id)).where(*base_filter)) or 0
    rows = db.scalars(
        select(Conversation)
        .where(*base_filter)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return ConversationListResponse(
        items=[ConversationSummaryResponse.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_conversation_with_messages(
    db: Session,
    conversation_id: uuid.UUID,
    membership: Membership,
) -> ConversationDetailResponse:
    """Return an owned conversation along with its chronological messages."""
    conversation = get_owned_conversation(
        db=db, conversation_id=conversation_id, membership=membership
    )
    messages = db.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.organization_id == membership.organization_id,
            Message.owner_id == membership.user_id,
        )
        .order_by(Message.created_at.asc(), Message.id.asc())
    ).all()
    return ConversationDetailResponse(
        conversation=ConversationSummaryResponse.model_validate(conversation),
        messages=[_to_message_response(msg) for msg in messages],
    )


def get_recent_messages_for_context(
    db: Session,
    conversation_id: uuid.UUID,
    membership: Membership,
    *,
    limit: int,
) -> list[Message]:
    """Load bounded recent messages from the caller's owned conversation."""
    _assert_active_membership(membership)
    if limit <= 0:
        return []
    rows = db.scalars(
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.organization_id == membership.organization_id,
            Message.owner_id == membership.user_id,
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    ).all()
    rows.reverse()
    return rows


def delete_conversation(
    db: Session,
    conversation_id: uuid.UUID,
    membership: Membership,
) -> None:
    """Delete an owned conversation and cascade its private messages."""
    conversation = get_owned_conversation(
        db=db,
        conversation_id=conversation_id,
        membership=membership,
        for_update=True,
    )
    db.delete(conversation)
    db.commit()


def persist_exchange(
    db: Session,
    *,
    conversation_id: uuid.UUID,
    membership: Membership,
    question: str,
    answer: str,
    answer_status: AnswerStatus,
    citations: list[CitationResponse],
    model_name: str | None,
) -> tuple[ConversationSummaryResponse, MessageItemResponse, MessageItemResponse]:
    """Atomically persist both user question and grounded/abstained assistant message."""
    conversation = get_owned_conversation(
        db=db,
        conversation_id=conversation_id,
        membership=membership,
        for_update=True,
    )
    now = utcnow()
    user_msg = Message(
        conversation_id=conversation.id,
        organization_id=membership.organization_id,
        owner_id=membership.user_id,
        role=MessageRole.USER.value,
        content=question,
        answer_status=None,
        citations_json=[],
        model_name=None,
        created_at=now,
    )
    assistant_msg = Message(
        conversation_id=conversation.id,
        organization_id=membership.organization_id,
        owner_id=membership.user_id,
        role=MessageRole.ASSISTANT.value,
        content=answer,
        answer_status=answer_status.value,
        citations_json=[item.model_dump(mode="json") for item in citations],
        model_name=model_name,
        created_at=now + timedelta(microseconds=1),
    )

    if conversation.title == DEFAULT_CONVERSATION_TITLE:
        conversation.title = _derive_conversation_title(question)
    conversation.updated_at = assistant_msg.created_at

    db.add(user_msg)
    db.add(assistant_msg)
    db.commit()
    db.refresh(conversation)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return (
        ConversationSummaryResponse.model_validate(conversation),
        _to_message_response(user_msg),
        _to_message_response(assistant_msg),
    )
