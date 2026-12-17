"""
Conversations: an Employee asks a question and is answered from the Documents
they can read at that moment, each Document used cited by its title.

A Conversation is its owner's alone: nobody else, an Administrator included,
can list or open it, and one they cannot open is reported exactly as one
that does not exist. Which Documents an answer cited is part of the
Conversation, so it is kept from everyone else the same way.

Retrieval keeps to what the asker can read (see `app.retrieval`), before
anything reaches the model. When no chunk is alike the question enough
(`ANSWER_MIN_SIMILARITY`), or the model cites none of the sources, the answer
is `REFUSAL` with no citations, and nothing from outside the Documents is
added. An answer cites only Documents that were retrieved for it.

Both providers are network calls, so they are called with no transaction
open, and the Conversation is stored only once there is an answer: when a
provider fails, nothing is stored.

Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import logging
import uuid

from sqlalchemy import select as sa_select
from sqlmodel import Session, col, func, select

from app import retrieval
from app.core.config import settings
from app.embeddings import EmbeddingFailed, EmbeddingProvider
from app.embeddings import configured_provider as configured_embedder
from app.llm import LLMFailed, LLMProvider, Source
from app.llm import configured_provider as configured_llm
from app.models import (
    CitationPublic,
    Conversation,
    ConversationMessage,
    ConversationMessagePublic,
    ConversationPublic,
    ConversationsPublic,
    ConversationSummary,
    Employee,
)

logger = logging.getLogger(__name__)

# The answer when no readable Document supports the question
REFUSAL = (
    "None of the Documents you can read answer this question, so there is "
    "no answer to give."
)

# How long a Conversation's title, taken from its first question, can be
_TITLE_LENGTH = 255


class ConversationRefused(Exception):
    """Something about Conversations that the rules do not allow."""


class ConversationNotFound(ConversationRefused):
    """No such Conversation, or it is someone else's: the two look the same."""


class AnsweringFailed(ConversationRefused):
    """
    A provider failed, so the question has no answer and nothing was stored;
    asking again later may work.
    """


def start_conversation(
    session: Session,
    *,
    employee: Employee,
    question: str,
    embedder: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
) -> ConversationPublic:
    """
    An Employee starts a Conversation with a question, and it is stored with
    its answer. If a provider fails, nothing is stored.
    """
    embedder = embedder or configured_embedder()
    # No transaction is left open while a provider is called
    session.rollback()
    try:
        question_embedding = retrieval.embed_question(question, embedder=embedder)
    except EmbeddingFailed:
        logger.exception("Could not embed a question")
        raise AnsweringFailed
    retrieved = retrieval.retrieve(
        session,
        reader=employee,
        question_embedding=question_embedding,
        embedder=embedder,
        min_similarity=settings.ANSWER_MIN_SIMILARITY,
        max_chunks=settings.ANSWER_MAX_CHUNKS,
    )
    session.rollback()
    content, citations = _answer(question, retrieved, llm or configured_llm())

    conversation = Conversation(employee_id=employee.id, title=_title(question))
    session.add(conversation)
    session.flush()
    session.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                position=0,
                role="question",
                content=question,
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                position=1,
                role="answer",
                content=content,
                citations=[citation.model_dump(mode="json") for citation in citations],
            ),
        ]
    )
    session.commit()
    return read_conversation(session, owner=employee, conversation_id=conversation.id)


def list_conversations(
    session: Session, *, owner: Employee, skip: int = 0, limit: int = 100
) -> ConversationsPublic:
    """The owner's Conversations, newest first, without their messages."""
    owned = col(Conversation.employee_id) == owner.id
    count = session.exec(
        select(func.count()).select_from(Conversation).where(owned)
    ).one()
    rows = (
        session.connection()
        .execute(
            sa_select(
                col(Conversation.id),
                col(Conversation.title),
                col(Conversation.created_at),
            )
            .where(owned)
            .order_by(col(Conversation.created_at).desc(), col(Conversation.id))
            .offset(skip)
            .limit(limit)
        )
        .all()
    )
    return ConversationsPublic(
        data=[ConversationSummary.model_validate(row._mapping) for row in rows],
        count=count,
    )


def read_conversation(
    session: Session, *, owner: Employee, conversation_id: uuid.UUID
) -> ConversationPublic:
    """One of the owner's Conversations, every question and answer in order."""
    conversation = session.exec(
        select(Conversation).where(
            col(Conversation.id) == conversation_id,
            col(Conversation.employee_id) == owner.id,
        )
    ).first()
    if conversation is None:
        raise ConversationNotFound
    messages = session.exec(
        select(ConversationMessage)
        .where(col(ConversationMessage.conversation_id) == conversation.id)
        .order_by(col(ConversationMessage.position))
    ).all()
    return ConversationPublic(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        messages=[
            ConversationMessagePublic.model_validate(message, from_attributes=True)
            for message in messages
        ],
    )


def _answer(
    question: str, retrieved: list[retrieval.RetrievedDocument], llm: LLMProvider
) -> tuple[str, list[CitationPublic]]:
    """
    The answer and the Documents it cites, or the refusal when nothing was
    retrieved or the model used none of it. The model is not asked at all
    when nothing was retrieved, so it has nothing to make an answer up from.
    """
    if not retrieved:
        return REFUSAL, []
    sources = [
        Source(title=found.title, passages=found.passages) for found in retrieved
    ]
    try:
        answer = llm.answer(question, sources)
    except LLMFailed:
        logger.exception("Could not answer a question")
        raise AnsweringFailed
    # Only the sources it was given, each once, in the order it cited them
    cited = [
        retrieved[index]
        for index in dict.fromkeys(answer.cited)
        if 0 <= index < len(retrieved)
    ]
    if not cited or not answer.text.strip():
        return REFUSAL, []
    return answer.text, [
        CitationPublic(document_id=found.document_id, title=found.title)
        for found in cited
    ]


def _title(question: str) -> str:
    if len(question) <= _TITLE_LENGTH:
        return question
    return question[: _TITLE_LENGTH - 1].rstrip() + "…"
