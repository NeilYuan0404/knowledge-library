"""
Asking questions in a Conversation, through `app.conversations` against
Postgres with the fake providers.

The database is shared by every test, so each Document is written around a
word of its own: questions match only the Documents meant to be found. Every
test also starts with no Document left behind by another, which a question
could otherwise match by the words they share.
"""

import math
import re
import uuid
from collections.abc import Sequence

import pytest
from sqlmodel import Session, col, func, select

from app import conversations, documents, indexing, workspaces
from app.core.config import settings
from app.embeddings import EmbeddingFailed, FakeEmbeddingProvider
from app.llm import Answer, FakeLLMProvider, LLMFailed, LLMProvider, Source, Turn
from app.models import (
    CitationPublic,
    Conversation,
    ConversationPublic,
    Document,
    DocumentCreate,
    DocumentPublic,
    DocumentUpdate,
    User,
    Workspace,
)
from tests.test_documents import make_workspace
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string

pytestmark = pytest.mark.usefixtures("no_other_documents")


class DistinctWordsEmbedder:
    """
    An `EmbeddingProvider` giving each word a dimension of its own. The fake
    hashes words, which puts two in one bucket now and then and makes texts
    more alike than the words they share, and these tests depend on exactly
    how alike texts are.
    """

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions
        self.words: dict[str, int] = {}

    @property
    def model(self) -> str:
        return f"distinct-words-{self.dimensions}"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        words = re.findall(r"\w+", text.lower())
        # A text without words still needs a vector that can be stored
        if not words:
            return [1.0 / math.sqrt(self.dimensions)] * self.dimensions
        vector = [0.0] * self.dimensions
        for word in words:
            # Past the last dimension this is an IndexError, never a collision
            vector[self.words.setdefault(word, len(self.words))] += 1.0
        norm = math.hypot(*vector)
        return [value / norm for value in vector]


EMBEDDER = DistinctWordsEmbedder(dimensions=1024)


def publish(
    db: Session,
    publisher: User,
    *,
    title: str,
    body: str,
    workspace: Workspace | None = None,
) -> DocumentPublic:
    workspace = workspace or make_workspace(db, publisher)
    return documents.publish_document(
        db,
        publisher=publisher,
        document_in=DocumentCreate(workspace_id=workspace.id, title=title, body=body),
        embedder=EMBEDDER,
    )


class RecordingLLM(FakeLLMProvider):
    """The fake, keeping every source it was sent."""

    def __init__(self) -> None:
        self.sources: list[Source] = []

    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        self.sources.extend(sources)
        return super().answer(question, sources, history)

    def sent(self) -> str:
        return " ".join(" ".join(source.passages) for source in self.sources)


def ask(
    db: Session, user: User, question: str, llm: LLMProvider | None = None
) -> ConversationPublic:
    return conversations.start_conversation(
        db,
        user=user,
        question=question,
        embedder=EMBEDDER,
        llm=llm or FakeLLMProvider(),
    )


def test_a_user_gets_an_answer_citing_the_document_it_used(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    document = publish(
        db, user, title="Holidays", body=f"Everyone gets {word} days off."
    )

    conversation = ask(db, user, f"How many {word} days off?")

    question, answer = conversation.messages
    assert question.content == f"How many {word} days off?"
    assert question.citations == []
    assert f"Everyone gets {word} days off." in answer.content
    assert answer.citations == [
        CitationPublic(document_id=document.id, title="Holidays")
    ]
    assert isinstance(conversation.id, uuid.UUID)


def make_administrator(db: Session) -> User:
    administrator = create_random_user(db)
    administrator.is_administrator = True
    db.add(administrator)
    db.commit()
    return administrator


def answer_of(conversation: ConversationPublic) -> tuple[str, list[CitationPublic]]:
    answer = conversation.messages[-1]
    assert answer.role == "answer"
    return answer.content, answer.citations


def test_text_of_a_workspace_the_user_is_not_in_is_never_sent_to_the_model(
    db: Session,
) -> None:
    user = create_random_user(db)
    outsider = create_random_user(db)
    word = random_lower_string()
    readable = publish(db, user, title="Readable", body=f"{word} is fine.")
    # The best match there is, word for word, but in another Workspace
    publish(db, outsider, title="Secret", body=f"Is {word} secret? Yes, secret.")
    llm = RecordingLLM()

    conversation = ask(db, user, f"Is {word} secret?", llm)

    assert "secret" not in llm.sent().lower()
    content, citations = answer_of(conversation)
    assert "Secret" not in content
    assert citations == [CitationPublic(document_id=readable.id, title="Readable")]


def test_losing_membership_takes_effect_on_the_next_question(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    workspace = make_workspace(db, user)
    document = publish(
        db, user, title="Plans", body=f"The {word} plan.", workspace=workspace
    )
    assert answer_of(ask(db, user, f"What is the {word} plan?"))[1] == [
        CitationPublic(document_id=document.id, title="Plans")
    ]

    workspaces.remove_user(db, workspace_id=workspace.id, user_id=user.id)
    llm = RecordingLLM()

    content, citations = answer_of(ask(db, user, f"What is the {word} plan?", llm))
    assert (content, citations) == (conversations.REFUSAL, [])
    assert llm.sources == []


def test_an_administrator_retrieves_across_every_document(db: Session) -> None:
    administrator = make_administrator(db)
    word = random_lower_string()
    # In a Workspace the Administrator does not belong to
    document = publish(
        db, create_random_user(db), title="Payroll", body=f"Payday is {word}."
    )

    _, citations = answer_of(ask(db, administrator, f"When is payday {word}?"))

    assert citations == [CitationPublic(document_id=document.id, title="Payroll")]


def test_documents_of_the_same_title_are_cited_each_by_its_own_id(
    db: Session,
) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    first = publish(db, user, title="Policy", body=f"{word} start: nine.")
    second = publish(db, user, title="Policy", body=f"{word} end: five.")

    _, citations = answer_of(ask(db, user, f"When does {word} start and end?"))

    assert sorted(citations, key=lambda citation: str(citation.document_id)) == sorted(
        [
            CitationPublic(document_id=first.id, title="Policy"),
            CitationPublic(document_id=second.id, title="Policy"),
        ],
        key=lambda citation: str(citation.document_id),
    )


def test_a_citation_keeps_the_title_the_document_had_when_it_was_cited(
    db: Session,
) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    document = publish(db, user, title="Old title", body=f"About {word}.")
    conversation = ask(db, user, f"What about {word}?")

    documents.change_document(
        db,
        editor=user,
        document_id=document.id,
        document_in=DocumentUpdate(title="New title"),
    )
    documents.delete_document(db, deleter=user, document_id=document.id)

    reopened = conversations.read_conversation(
        db, owner=user, conversation_id=conversation.id
    )
    assert answer_of(reopened)[1] == [
        CitationPublic(document_id=document.id, title="Old title")
    ]


def test_a_question_nothing_readable_supports_is_refused_without_asking_the_model(
    db: Session,
) -> None:
    user = create_random_user(db)
    publish(db, user, title="Holidays", body=f"{random_lower_string()} days off.")
    llm = RecordingLLM()

    conversation = ask(db, user, f"What is {random_lower_string()}?", llm)

    assert answer_of(conversation) == (conversations.REFUSAL, [])
    assert llm.sources == []


def test_the_relevance_threshold_decides_what_is_alike_enough(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    # Shares one word in three with the question
    document = publish(db, user, title="Faint", body=f"{word} other things")
    question = f"{word} unrelated words"

    monkeypatch.setattr(settings, "ANSWER_MIN_SIMILARITY", 0.5)
    assert answer_of(ask(db, user, question)) == (conversations.REFUSAL, [])

    monkeypatch.setattr(settings, "ANSWER_MIN_SIMILARITY", 0.2)
    assert answer_of(ask(db, user, question))[1] == [
        CitationPublic(document_id=document.id, title="Faint")
    ]


class CitingLLM(FakeLLMProvider):
    """Answers, citing exactly the indexes it is given, whatever it was sent."""

    def __init__(self, cited: list[int]) -> None:
        self.cited = cited

    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        return Answer(text="An answer.", cited=self.cited)


def test_an_answer_cites_only_documents_retrieved_for_it(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    document = publish(db, user, title="Only", body=f"{word} only.")

    conversation = ask(db, user, f"{word}?", CitingLLM([7, 0, -1, 0]))

    assert answer_of(conversation) == (
        "An answer.",
        [CitationPublic(document_id=document.id, title="Only")],
    )


def test_an_answer_that_cites_nothing_is_a_refusal(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    publish(db, user, title="Some", body=f"{word} here.")

    conversation = ask(db, user, f"{word}?", CitingLLM([]))

    assert answer_of(conversation) == (conversations.REFUSAL, [])


def test_nobody_else_can_list_or_open_a_conversation(db: Session) -> None:
    owner = create_random_user(db)
    other = create_random_user(db)
    administrator = make_administrator(db)
    conversation = ask(db, owner, f"What is {random_lower_string()}?")

    assert [
        summary.id for summary in conversations.list_conversations(db, owner=owner).data
    ] == [conversation.id]
    for reader in (other, administrator):
        assert conversations.list_conversations(db, owner=reader).count == 0
        with pytest.raises(conversations.ConversationNotFound):
            conversations.read_conversation(
                db, owner=reader, conversation_id=conversation.id
            )


class FailingLLM(FakeLLMProvider):
    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        raise LLMFailed("The provider is down")


class FailingEmbedder(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(dimensions=EMBEDDER.dimensions)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingFailed("The provider is down")


def conversations_of(db: Session, user: User) -> int:
    db.expire_all()
    return db.exec(
        select(func.count())
        .select_from(Conversation)
        .where(col(Conversation.user_id) == user.id)
    ).one()


def test_a_failing_model_stores_nothing(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    publish(db, user, title="Some", body=f"{word} here.")

    with pytest.raises(conversations.AnsweringFailed):
        ask(db, user, f"{word}?", FailingLLM())

    assert conversations.list_conversations(db, owner=user).count == 0


def test_a_failing_embedder_stores_nothing(db: Session) -> None:
    user = create_random_user(db)

    with pytest.raises(conversations.AnsweringFailed):
        conversations.start_conversation(
            db,
            user=user,
            question="Anything?",
            embedder=FailingEmbedder(),
            llm=FakeLLMProvider(),
        )

    assert conversations.list_conversations(db, owner=user).count == 0


def test_documents_indexed_by_another_model_are_left_out_without_error(
    db: Session,
) -> None:
    administrator = make_administrator(db)
    word = random_lower_string()
    current = publish(db, administrator, title="Current", body=f"{word} now.")
    # Indexed by a model of another size, as when one fails to index again
    # after the model changes
    older = publish(db, administrator, title="Older", body=f"{word} then.")
    smaller = FakeEmbeddingProvider(dimensions=16)
    indexing.store(
        db,
        db.get_one(Document, older.id),
        indexing.embed(f"{word} then.", embedder=smaller),
    )
    db.commit()

    # Retrieval with either model leaves the other's chunks out
    _, citations = answer_of(ask(db, administrator, f"{word} now?"))
    assert citations == [CitationPublic(document_id=current.id, title="Current")]
    conversation = conversations.start_conversation(
        db,
        user=administrator,
        question=f"{word} then?",
        embedder=smaller,
        llm=FakeLLMProvider(),
    )
    assert older.id in [citation.document_id for citation in answer_of(conversation)[1]]
    assert current.id not in [
        citation.document_id for citation in answer_of(conversation)[1]
    ]


class HistoryLLM(FakeLLMProvider):
    """The fake, keeping the earlier turns it was sent with each question."""

    def __init__(self) -> None:
        self.histories: list[list[Turn]] = []

    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        self.histories.append(list(history))
        return super().answer(question, sources, history)


def follow_up(
    db: Session,
    user: User,
    conversation: ConversationPublic,
    question: str,
    llm: LLMProvider | None = None,
) -> ConversationPublic:
    return conversations.ask_follow_up(
        db,
        owner=user,
        conversation_id=conversation.id,
        question=question,
        embedder=EMBEDDER,
        llm=llm or FakeLLMProvider(),
    )


def test_a_follow_up_is_answered_in_the_light_of_earlier_turns(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    document = publish(
        db, user, title="Holidays", body=f"Everyone gets {word} days off."
    )
    conversation = ask(db, user, f"How many {word} days off?")
    first_answer = conversation.messages[1].content
    llm = HistoryLLM()

    # Means nothing on its own: only the earlier question names the subject
    followed = follow_up(db, user, conversation, "And part-timers?", llm)

    assert [(m.role, m.content) for m in followed.messages[:3]] == [
        ("question", f"How many {word} days off?"),
        ("answer", first_answer),
        ("question", "And part-timers?"),
    ]
    assert answer_of(followed)[1] == [
        CitationPublic(document_id=document.id, title="Holidays")
    ]
    assert llm.histories == [
        [Turn(question=f"How many {word} days off?", answer=first_answer)]
    ]
    reopened = conversations.read_conversation(
        db, owner=user, conversation_id=conversation.id
    )
    assert reopened == followed
    assert [s.id for s in conversations.list_conversations(db, owner=user).data] == [
        conversation.id
    ]


def test_a_turn_citing_a_document_no_longer_readable_stays_but_never_reaches_the_model(
    db: Session,
) -> None:
    user = create_random_user(db)
    secret, kept = random_lower_string(), random_lower_string()
    sealed = make_workspace(db, user)
    kept_document = publish(db, user, title="Kept", body=f"The {kept} rule.")
    publish(db, user, title="Sealed", body=f"The {secret} code.", workspace=sealed)
    conversation = ask(db, user, f"What is the {kept} rule?")
    conversation = follow_up(db, user, conversation, f"And the {secret} code?")
    shown = conversation.messages
    assert "Sealed" in [citation.title for citation in shown[3].citations]

    workspaces.remove_user(db, workspace_id=sealed.id, user_id=user.id)
    llm = HistoryLLM()
    recording = RecordingLLM()

    followed = follow_up(db, user, conversation, f"Tell me the {secret}.", llm)
    follow_up(db, user, conversation, "Say that again?", recording)

    # Still shown to its owner, citations and all
    assert followed.messages[:4] == shown
    # Only the turn citing what is still readable is sent, and retrieved for
    assert llm.histories == [
        [Turn(question=f"What is the {kept} rule?", answer=shown[1].content)]
    ]
    assert answer_of(followed)[1] == [
        CitationPublic(document_id=kept_document.id, title="Kept")
    ]
    assert secret not in recording.sent()
    assert kept in recording.sent()


class CitingKept(HistoryLLM):
    """Keeps the earlier turns it was sent, and cites only the source "Kept"."""

    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        super().answer(question, sources, history)
        titles = [source.title for source in sources]
        return Answer(text="From Kept.", cited=[titles.index("Kept")])


def test_a_turn_given_a_document_it_did_not_cite_never_reaches_the_model_once_it_is_lost(
    db: Session,
) -> None:
    user = create_random_user(db)
    kept, secret = random_lower_string(), random_lower_string()
    sealed = make_workspace(db, user)
    publish(db, user, title="Kept", body=f"The {kept} rule.")
    publish(db, user, title="Sealed", body=f"The {secret} code.", workspace=sealed)
    llm = CitingKept()
    # Both are retrieved and sent to the model, which cites only Kept
    conversation = ask(db, user, f"The {kept} rule and the {secret} code?", llm)
    assert [c.title for c in conversation.messages[1].citations] == ["Kept"]
    workspaces.remove_user(db, workspace_id=sealed.id, user_id=user.id)

    follow_up(db, user, conversation, f"What was the {kept} rule?", llm)

    # The turn stays out though it cites only Kept: the model was given Sealed
    assert llm.histories[-1] == []


def test_a_turn_citing_a_deleted_document_stays_but_never_reaches_the_model(
    db: Session,
) -> None:
    user = create_random_user(db)
    word, other = random_lower_string(), random_lower_string()
    document = publish(db, user, title="Gone", body=f"The {word} plan.")
    remaining = publish(db, user, title="Remaining", body=f"{other} only.")
    conversation = ask(db, user, f"What is the {word} plan?")
    documents.delete_document(db, deleter=user, document_id=document.id)
    llm = HistoryLLM()

    followed = follow_up(db, user, conversation, f"{other} only?", llm)

    assert followed.messages[:2] == conversation.messages
    assert answer_of(conversation)[1] == [
        CitationPublic(document_id=document.id, title="Gone")
    ]
    assert llm.histories == [[]]
    assert answer_of(followed)[1] == [
        CitationPublic(document_id=remaining.id, title="Remaining")
    ]


def test_a_follow_up_is_asked_with_only_the_latest_turns(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = create_random_user(db)
    conversation = ask(db, user, "First?")
    conversation = follow_up(db, user, conversation, "Second?")
    conversation = follow_up(db, user, conversation, "Third?")
    word = random_lower_string()
    publish(db, user, title="Some", body=f"{word} here.")
    monkeypatch.setattr(settings, "ANSWER_MAX_TURNS", 2)
    llm = HistoryLLM()

    follow_up(db, user, conversation, f"{word}?", llm)

    assert [[turn.question for turn in history] for history in llm.histories] == [
        ["Second?", "Third?"]
    ]


def test_nobody_else_can_ask_in_a_conversation(db: Session) -> None:
    owner = create_random_user(db)
    conversation = ask(db, owner, "Whose is it?")

    for other in (create_random_user(db), make_administrator(db)):
        with pytest.raises(conversations.ConversationNotFound):
            follow_up(db, other, conversation, "May I?")

    assert (
        conversations.read_conversation(
            db, owner=owner, conversation_id=conversation.id
        )
        == conversation
    )


def test_a_follow_up_a_provider_fails_to_answer_stores_nothing(db: Session) -> None:
    user = create_random_user(db)
    word = random_lower_string()
    publish(db, user, title="Some", body=f"{word} here.")
    conversation = ask(db, user, f"{word}?")

    with pytest.raises(conversations.AnsweringFailed):
        follow_up(db, user, conversation, f"{word} again?", FailingLLM())
    with pytest.raises(conversations.AnsweringFailed):
        conversations.ask_follow_up(
            db,
            owner=user,
            conversation_id=conversation.id,
            question="Anything?",
            embedder=FailingEmbedder(),
            llm=FakeLLMProvider(),
        )

    assert (
        conversations.read_conversation(db, owner=user, conversation_id=conversation.id)
        == conversation
    )


def test_a_turn_asked_after_one_no_longer_readable_never_reaches_the_model(
    db: Session,
) -> None:
    user = create_random_user(db)
    secret, kept = random_lower_string(), random_lower_string()
    sealed = make_workspace(db, user)
    publish(db, user, title="Sealed", body=f"The {secret} code.", workspace=sealed)
    kept_document = publish(db, user, title="Kept", body=f"{kept} only.")
    conversation = ask(db, user, f"What is the {secret} code?")
    # Cites only Kept, but was answered with the Sealed turn before it, so its
    # answer may restate what Sealed says
    conversation = follow_up(
        db, user, conversation, f"{kept} {kept} {kept} only?", CitingLLM([0])
    )
    assert conversation.messages[3].citations == [
        CitationPublic(document_id=kept_document.id, title="Kept")
    ]

    workspaces.remove_user(db, workspace_id=sealed.id, user_id=user.id)
    llm = HistoryLLM()

    follow_up(db, user, conversation, f"{kept} only?", llm)

    assert llm.histories == [[]]


def test_a_users_current_conversation_is_the_last_saved_until_emptied(
    db: Session,
) -> None:
    user = create_random_user(db)
    first, second = ask(db, user, "One?"), ask(db, user, "Two?")
    assert conversations.read_current_conversation(db, owner=user) is None

    # None saved yet, then replaced, saved again, emptied, and emptied again
    for conversation_id in (first.id, second.id, second.id, None, None, first.id):
        conversations.save_current_conversation(
            db, owner=user, conversation_id=conversation_id
        )
        db.expire_all()
        assert (
            conversations.read_current_conversation(db, owner=user) == conversation_id
        )


def test_nobody_else_can_read_or_change_a_current_conversation(db: Session) -> None:
    owner = create_random_user(db)
    mine = ask(db, owner, "Mine?").id
    conversations.save_current_conversation(db, owner=owner, conversation_id=mine)

    for other in (create_random_user(db), make_administrator(db)):
        assert conversations.read_current_conversation(db, owner=other) is None
        theirs = ask(db, other, "Theirs?").id
        conversations.save_current_conversation(db, owner=other, conversation_id=theirs)
        # Someone else's is refused as a missing one is, and changes nothing
        for refused in (mine, uuid.uuid4()):
            with pytest.raises(conversations.ConversationNotFound):
                conversations.save_current_conversation(
                    db, owner=other, conversation_id=refused
                )
        assert conversations.read_current_conversation(db, owner=other) == theirs
        conversations.save_current_conversation(db, owner=other, conversation_id=None)

    assert conversations.read_current_conversation(db, owner=owner) == mine
