"""
Conversations: a User asks a question and is answered from the Documents
they can read at that moment, each Document used cited by its title. They can
come back to a Conversation and ask a follow-up, answered in the light of the
earlier turns.

A Conversation is its owner's alone: nobody else, an Administrator included,
can list or open it, and one they cannot open is reported exactly as one
that does not exist. Which Documents an answer cited is part of the
Conversation, so it is kept from everyone else the same way.

Retrieval keeps to what the asker can read (see `app.retrieval`), before
anything reaches the model. When no chunk is alike the question enough
(`ANSWER_MIN_SIMILARITY`), or the model cites none of the sources, the answer
is `REFUSAL` with no citations, and nothing from outside the Documents is
added. An answer cites only Documents that were retrieved for it.

A follow-up is retrieved for, and asked with, the latest earlier turns
(`ANSWER_MAX_TURNS`), except any turn whose answer was given from a Document
its owner cannot read right now, deleted ones included: that answer may quote
the Document, so sending it again would leak it; nor any turn after it, which
was answered with it and may restate it. A Document an answer was given from
is every one retrieved for it, not only those it cites, since the model may
restate one it left uncited. Such a turn still shows when the Conversation is
opened, citations and all, since its owner has seen it.

A User is in at most one Conversation at a time, their current one. It is
theirs alone too: only they can read or change which it is, and it can only be
a Conversation of their own.

Both providers are network calls, so they are called with no transaction
open, and the Conversation is stored only once there is an answer: when a
provider fails, nothing is stored.

Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import logging
import uuid
from collections.abc import Sequence

from sqlalchemy import select as sa_select
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, col, delete, func, select

from app import documents, retrieval
from app.core.config import settings
from app.embeddings import EmbeddingFailed, EmbeddingProvider
from app.embeddings import configured_provider as configured_embedder
from app.llm import LLMFailed, LLMProvider, Source, Turn
from app.llm import configured_provider as configured_llm
from app.models import (
    CONVERSATION_TITLE_LENGTH,
    CitationPublic,
    Conversation,
    ConversationMessage,
    ConversationMessagePublic,
    ConversationPublic,
    ConversationsPublic,
    ConversationSummary,
    CurrentConversation,
    Document,
    User,
)

logger = logging.getLogger(__name__)

# The answer when no readable Document supports the question
REFUSAL = (
    "None of the Documents you can read answer this question, so there is "
    "no answer to give."
)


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
    user: User,
    question: str,
    embedder: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
) -> ConversationPublic:
    """
    A User starts a Conversation with a question, and it is stored with
    its answer. If a provider fails, nothing is stored.
    """
    content, citations, retrieved = _ask(
        session,
        asker=user,
        question=question,
        history=[],
        embedder=embedder or configured_embedder(),
        llm=llm or configured_llm(),
    )
    conversation = Conversation(user_id=user.id, title=_title(question))
    session.add(conversation)
    session.flush()
    _store_turn(
        session,
        conversation,
        position=0,
        question=question,
        content=content,
        citations=citations,
        retrieved=retrieved,
    )
    session.commit()
    return read_conversation(session, owner=user, conversation_id=conversation.id)


def ask_follow_up(
    session: Session,
    *,
    owner: User,
    conversation_id: uuid.UUID,
    question: str,
    embedder: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
) -> ConversationPublic:
    """
    The owner asks another question in one of their Conversations, answered
    in the light of its earlier turns, and it is stored after them with its
    answer. If a provider fails, nothing is stored.
    """
    _owned(session, owner=owner, conversation_id=conversation_id)
    history = _history(session, reader=owner, conversation_id=conversation_id)
    content, citations, retrieved = _ask(
        session,
        asker=owner,
        question=question,
        history=history,
        embedder=embedder or configured_embedder(),
        llm=llm or configured_llm(),
    )
    # Locked, so two follow-ups at once each get a position of their own
    conversation = _owned(
        session, owner=owner, conversation_id=conversation_id, for_update=True
    )
    last = session.exec(
        select(func.max(ConversationMessage.position)).where(
            col(ConversationMessage.conversation_id) == conversation.id
        )
    ).one()
    _store_turn(
        session,
        conversation,
        position=0 if last is None else last + 1,
        question=question,
        content=content,
        citations=citations,
        retrieved=retrieved,
    )
    session.commit()
    return read_conversation(session, owner=owner, conversation_id=conversation.id)


def list_conversations(
    session: Session, *, owner: User, skip: int = 0, limit: int = 100
) -> ConversationsPublic:
    """The owner's Conversations, newest first, without their messages."""
    owned = col(Conversation.user_id) == owner.id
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
    session: Session, *, owner: User, conversation_id: uuid.UUID
) -> ConversationPublic:
    """One of the owner's Conversations, every question and answer in order."""
    conversation = _owned(session, owner=owner, conversation_id=conversation_id)
    messages = _messages(session, conversation.id)
    return ConversationPublic(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        messages=[
            ConversationMessagePublic.model_validate(message, from_attributes=True)
            for message in messages
        ],
    )


def read_current_conversation(session: Session, *, owner: User) -> uuid.UUID | None:
    """The id of the Conversation the owner is in, or None."""
    current = session.get(CurrentConversation, owner.id)
    return current.conversation_id if current else None


def save_current_conversation(
    session: Session, *, owner: User, conversation_id: uuid.UUID | None
) -> None:
    """
    The owner is now in this Conversation of theirs, or in none. The last
    save wins, whatever was saved before it.
    """
    if conversation_id is None:
        session.execute(
            delete(CurrentConversation).where(
                col(CurrentConversation.user_id) == owner.id
            )
        )
    else:
        _owned(session, owner=owner, conversation_id=conversation_id)
        # One statement, so two first saves at once do not collide
        session.execute(
            insert(CurrentConversation)
            .values(user_id=owner.id, conversation_id=conversation_id)
            .on_conflict_do_update(
                index_elements=["user_id"],
                set_={"conversation_id": conversation_id},
            )
        )
    session.commit()


def _owned(
    session: Session,
    *,
    owner: User,
    conversation_id: uuid.UUID,
    for_update: bool = False,
) -> Conversation:
    """The owner's Conversation of this id, or `ConversationNotFound`."""
    query = select(Conversation).where(
        col(Conversation.id) == conversation_id,
        col(Conversation.user_id) == owner.id,
    )
    if for_update:
        query = query.with_for_update()
    conversation = session.exec(query).first()
    if conversation is None:
        raise ConversationNotFound
    return conversation


def _messages(
    session: Session, conversation_id: uuid.UUID
) -> Sequence[ConversationMessage]:
    return session.exec(
        select(ConversationMessage)
        .where(col(ConversationMessage.conversation_id) == conversation_id)
        .order_by(col(ConversationMessage.position))
    ).all()


def _history(
    session: Session, *, reader: User, conversation_id: uuid.UUID
) -> list[Turn]:
    """
    The latest earlier turns a follow-up may be asked with, oldest first:
    only those before the first turn answered from a Document the reader
    cannot read right now. Every turn after it was answered with it in its
    history, so its answer may restate that Document too.
    """
    if settings.ANSWER_MAX_TURNS == 0:
        return []
    messages = _messages(session, conversation_id)
    # A question is always stored right before its answer
    turns = [
        (question, answer, _answered_from(answer))
        for question, answer in zip(messages[::2], messages[1::2], strict=True)
    ]
    used = set().union(*(answered_from for _, _, answered_from in turns))
    readable = (
        set(
            session.exec(
                select(Document.id).where(
                    col(Document.id).in_(used), documents.readable_by(reader)
                )
            ).all()
        )
        if used
        else set()
    )
    usable: list[Turn] = []
    for question, answer, answered_from in turns:
        if not answered_from <= readable:
            break
        usable.append(Turn(question=question.content, answer=answer.content))
    return usable[-settings.ANSWER_MAX_TURNS :]


def _answered_from(answer: ConversationMessage) -> set[uuid.UUID]:
    """
    Every Document an answer was given from: those retrieved for it, which
    the model saw, and those it cites (all of them, for an answer stored
    before what was retrieved was kept).
    """
    return {
        uuid.UUID(document_id)
        for document_id in [
            *answer.retrieved_document_ids,
            *(citation["document_id"] for citation in answer.citations),
        ]
    }


def _ask(
    session: Session,
    *,
    asker: User,
    question: str,
    history: Sequence[Turn],
    embedder: EmbeddingProvider,
    llm: LLMProvider,
) -> tuple[str, list[CitationPublic], list[uuid.UUID]]:
    """
    The answer to a question, the Documents it cites and every Document that
    was retrieved for it, retrieved for the question together with the earlier
    questions of the history, so that a follow-up such as "and for
    part-timers?" finds what it refers to.
    """
    # No transaction is left open while a provider is called
    session.rollback()
    retrieved_for = "\n".join([*(turn.question for turn in history), question])
    try:
        question_embedding = retrieval.embed_question(retrieved_for, embedder=embedder)
    except EmbeddingFailed:
        logger.exception("Could not embed a question")
        raise AnsweringFailed
    retrieved = retrieval.retrieve(
        session,
        reader=asker,
        question_embedding=question_embedding,
        embedder=embedder,
        min_similarity=settings.ANSWER_MIN_SIMILARITY,
        max_chunks=settings.ANSWER_MAX_CHUNKS,
    )
    session.rollback()
    return _answer(question, retrieved, history, llm)


def _store_turn(
    session: Session,
    conversation: Conversation,
    *,
    position: int,
    question: str,
    content: str,
    citations: list[CitationPublic],
    retrieved: list[uuid.UUID],
) -> None:
    session.add_all(
        [
            ConversationMessage(
                conversation_id=conversation.id,
                position=position,
                role="question",
                content=question,
            ),
            ConversationMessage(
                conversation_id=conversation.id,
                position=position + 1,
                role="answer",
                content=content,
                citations=[citation.model_dump(mode="json") for citation in citations],
                retrieved_document_ids=[str(document_id) for document_id in retrieved],
            ),
        ]
    )


def _answer(
    question: str,
    retrieved: list[retrieval.RetrievedDocument],
    history: Sequence[Turn],
    llm: LLMProvider,
) -> tuple[str, list[CitationPublic], list[uuid.UUID]]:
    """
    The answer, the Documents it cites and every Document the model was
    given, or the refusal when nothing was retrieved or the model used none of
    it. The model is not asked at all when nothing was retrieved, so it has
    nothing to make an answer up from.
    """
    if not retrieved:
        return REFUSAL, [], []
    given = [found.document_id for found in retrieved]
    sources = [
        Source(title=found.title, passages=found.passages) for found in retrieved
    ]
    try:
        answer = llm.answer(question, sources, history)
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
        return REFUSAL, [], given
    return (
        answer.text,
        [
            CitationPublic(document_id=found.document_id, title=found.title)
            for found in cited
        ],
        given,
    )


def _title(question: str) -> str:
    if len(question) <= CONVERSATION_TITLE_LENGTH:
        return question
    return question[: CONVERSATION_TITLE_LENGTH - 1].rstrip() + "…"
