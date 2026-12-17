import uuid
from typing import Any

from fastapi import APIRouter, Query

from app import conversations
from app.api.deps import (
    CurrentEmployee,
    EmbeddingProviderDep,
    LLMProviderDep,
    SessionDep,
)
from app.models import (
    ConversationCreate,
    ConversationPublic,
    ConversationsPublic,
    FollowUpCreate,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("/", response_model=ConversationPublic)
def start_conversation(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    embedder: EmbeddingProviderDep,
    llm: LLMProviderDep,
    conversation_in: ConversationCreate,
) -> Any:
    """
    Start a Conversation with a question, answered only from the Documents
    the current Employee can read, each Document used cited. When none of
    them supports the question, the answer says so. If the answer cannot be
    made, nothing is kept.
    """
    return conversations.start_conversation(
        session,
        employee=current_employee,
        question=conversation_in.question,
        embedder=embedder,
        llm=llm,
    )


@router.get("/", response_model=ConversationsPublic)
def read_conversations(
    session: SessionDep,
    current_employee: CurrentEmployee,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the current Employee's own Conversations, newest first.
    """
    return conversations.list_conversations(
        session, owner=current_employee, skip=skip, limit=limit
    )


@router.get("/{conversation_id}", response_model=ConversationPublic)
def read_conversation(
    session: SessionDep, current_employee: CurrentEmployee, conversation_id: uuid.UUID
) -> Any:
    """
    Get one of the current Employee's own Conversations; anyone else's is
    not found.
    """
    return conversations.read_conversation(
        session, owner=current_employee, conversation_id=conversation_id
    )


@router.post("/{conversation_id}/questions", response_model=ConversationPublic)
def ask_follow_up(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    embedder: EmbeddingProviderDep,
    llm: LLMProviderDep,
    conversation_id: uuid.UUID,
    follow_up_in: FollowUpCreate,
) -> Any:
    """
    Ask another question in one of the current Employee's own Conversations,
    answered in the light of its earlier turns, except those citing a
    Document they can no longer read. Anyone else's is not found. If the
    answer cannot be made, nothing is kept.
    """
    return conversations.ask_follow_up(
        session,
        owner=current_employee,
        conversation_id=conversation_id,
        question=follow_up_in.question,
        embedder=embedder,
        llm=llm,
    )
