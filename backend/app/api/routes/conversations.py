import uuid
from typing import Any

from fastapi import APIRouter, Query

from app import conversations
from app.api.deps import (
    CurrentUser,
    EmbeddingProviderDep,
    LLMProviderDep,
    SessionDep,
)
from app.models import (
    ConversationCreate,
    ConversationPublic,
    ConversationsPublic,
    CurrentConversationPublic,
    CurrentConversationUpdate,
    FollowUpCreate,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("/", response_model=ConversationPublic)
def start_conversation(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    embedder: EmbeddingProviderDep,
    llm: LLMProviderDep,
    conversation_in: ConversationCreate,
) -> Any:
    """
    Start a Conversation with a question, answered only from the Documents
    the current User can read, each Document used cited. When none of
    them supports the question, the answer says so. If the answer cannot be
    made, nothing is kept.
    """
    return conversations.start_conversation(
        session,
        user=current_user,
        question=conversation_in.question,
        embedder=embedder,
        llm=llm,
    )


@router.get("/", response_model=ConversationsPublic)
def read_conversations(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the current User's own Conversations, newest first.
    """
    return conversations.list_conversations(
        session, owner=current_user, skip=skip, limit=limit
    )


# Before "/{conversation_id}", which would take "current" for an id
@router.get("/current", response_model=CurrentConversationPublic)
def read_current_conversation(session: SessionDep, current_user: CurrentUser) -> Any:
    """
    Get which of their own Conversations the current User is in, if any.
    """
    return CurrentConversationPublic(
        conversation_id=conversations.read_current_conversation(
            session, owner=current_user
        )
    )


@router.put("/current", response_model=CurrentConversationPublic)
def save_current_conversation(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    current_in: CurrentConversationUpdate,
) -> Any:
    """
    Save which of their own Conversations the current User is in, or that
    they are in none. Anyone else's is not found. The last save wins.
    """
    conversations.save_current_conversation(
        session, owner=current_user, conversation_id=current_in.conversation_id
    )
    return CurrentConversationPublic(conversation_id=current_in.conversation_id)


@router.get("/{conversation_id}", response_model=ConversationPublic)
def read_conversation(
    session: SessionDep, current_user: CurrentUser, conversation_id: uuid.UUID
) -> Any:
    """
    Get one of the current User's own Conversations; anyone else's is
    not found.
    """
    return conversations.read_conversation(
        session, owner=current_user, conversation_id=conversation_id
    )


@router.post("/{conversation_id}/questions", response_model=ConversationPublic)
def ask_follow_up(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    embedder: EmbeddingProviderDep,
    llm: LLMProviderDep,
    conversation_id: uuid.UUID,
    follow_up_in: FollowUpCreate,
) -> Any:
    """
    Ask another question in one of the current User's own Conversations,
    answered in the light of its earlier turns, except those citing a
    Document they can no longer read. Anyone else's is not found. If the
    answer cannot be made, nothing is kept.
    """
    return conversations.ask_follow_up(
        session,
        owner=current_user,
        conversation_id=conversation_id,
        question=follow_up_in.question,
        embedder=embedder,
        llm=llm,
    )
