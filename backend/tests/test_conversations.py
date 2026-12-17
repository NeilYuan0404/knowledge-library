"""
Asking questions in a Conversation, through `app.conversations` against
Postgres with the fake providers.

The database is shared by every test, so each Document is written around a
word of its own: questions match only the Documents meant to be found. Every
test also starts with no Document left behind by another, which a question
could otherwise match by a chance collision of words.
"""

import uuid
from collections.abc import Sequence

import pytest
from sqlmodel import Session, col, delete, func, select

from app import conversations, documents, indexing
from app.core.config import settings
from app.embeddings import EmbeddingFailed, FakeEmbeddingProvider
from app.llm import Answer, FakeLLMProvider, LLMFailed, LLMProvider, Source
from app.models import (
    CitationPublic,
    Conversation,
    ConversationPublic,
    Document,
    DocumentCreate,
    DocumentPublic,
    DocumentUpdate,
    Employee,
    Workspace,
    WorkspaceMembership,
)
from tests.test_documents import make_workspace
from tests.utils.employee import create_random_employee
from tests.utils.utils import random_lower_string

pytestmark = pytest.mark.usefixtures("no_other_documents")

# Wide enough that words of different Documents rarely share a bucket
EMBEDDER = FakeEmbeddingProvider(dimensions=1024)


def publish(
    db: Session,
    publisher: Employee,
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

    def answer(self, question: str, sources: Sequence[Source]) -> Answer:
        self.sources.extend(sources)
        return super().answer(question, sources)

    def sent(self) -> str:
        return " ".join(" ".join(source.passages) for source in self.sources)


def ask(
    db: Session, employee: Employee, question: str, llm: LLMProvider | None = None
) -> ConversationPublic:
    return conversations.start_conversation(
        db,
        employee=employee,
        question=question,
        embedder=EMBEDDER,
        llm=llm or FakeLLMProvider(),
    )


def test_an_employee_gets_an_answer_citing_the_document_it_used(db: Session) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    document = publish(
        db, employee, title="Holidays", body=f"Everyone gets {word} days off."
    )

    conversation = ask(db, employee, f"How many {word} days off?")

    question, answer = conversation.messages
    assert question.content == f"How many {word} days off?"
    assert question.citations == []
    assert f"Everyone gets {word} days off." in answer.content
    assert answer.citations == [
        CitationPublic(document_id=document.id, title="Holidays")
    ]
    assert isinstance(conversation.id, uuid.UUID)


def make_administrator(db: Session) -> Employee:
    administrator = create_random_employee(db)
    administrator.is_administrator = True
    db.add(administrator)
    db.commit()
    return administrator


def answer_of(conversation: ConversationPublic) -> tuple[str, list[CitationPublic]]:
    answer = conversation.messages[-1]
    assert answer.role == "answer"
    return answer.content, answer.citations


def test_text_of_a_workspace_the_employee_is_not_in_is_never_sent_to_the_model(
    db: Session,
) -> None:
    employee = create_random_employee(db)
    outsider = create_random_employee(db)
    word = random_lower_string()
    readable = publish(db, employee, title="Readable", body=f"{word} is fine.")
    # The best match there is, word for word, but in another Workspace
    publish(db, outsider, title="Secret", body=f"Is {word} secret? Yes, secret.")
    llm = RecordingLLM()

    conversation = ask(db, employee, f"Is {word} secret?", llm)

    assert "secret" not in llm.sent().lower()
    content, citations = answer_of(conversation)
    assert "Secret" not in content
    assert citations == [CitationPublic(document_id=readable.id, title="Readable")]


def test_losing_membership_takes_effect_on_the_next_question(db: Session) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    workspace = make_workspace(db, employee)
    document = publish(
        db, employee, title="Plans", body=f"The {word} plan.", workspace=workspace
    )
    assert answer_of(ask(db, employee, f"What is the {word} plan?"))[1] == [
        CitationPublic(document_id=document.id, title="Plans")
    ]

    db.exec(
        delete(WorkspaceMembership).where(
            col(WorkspaceMembership.workspace_id) == workspace.id
        )
    )
    db.commit()
    llm = RecordingLLM()

    content, citations = answer_of(ask(db, employee, f"What is the {word} plan?", llm))
    assert (content, citations) == (conversations.REFUSAL, [])
    assert llm.sources == []


def test_an_administrator_retrieves_across_every_document(db: Session) -> None:
    administrator = make_administrator(db)
    word = random_lower_string()
    # In a Workspace the Administrator does not belong to
    document = publish(
        db, create_random_employee(db), title="Payroll", body=f"Payday is {word}."
    )

    _, citations = answer_of(ask(db, administrator, f"When is payday {word}?"))

    assert citations == [CitationPublic(document_id=document.id, title="Payroll")]


def test_documents_of_the_same_title_are_cited_each_by_its_own_id(
    db: Session,
) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    first = publish(db, employee, title="Policy", body=f"{word} start: nine.")
    second = publish(db, employee, title="Policy", body=f"{word} end: five.")

    _, citations = answer_of(ask(db, employee, f"When does {word} start and end?"))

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
    employee = create_random_employee(db)
    word = random_lower_string()
    document = publish(db, employee, title="Old title", body=f"About {word}.")
    conversation = ask(db, employee, f"What about {word}?")

    documents.change_document(
        db,
        editor=employee,
        document_id=document.id,
        document_in=DocumentUpdate(title="New title"),
    )
    documents.delete_document(db, deleter=employee, document_id=document.id)

    reopened = conversations.read_conversation(
        db, owner=employee, conversation_id=conversation.id
    )
    assert answer_of(reopened)[1] == [
        CitationPublic(document_id=document.id, title="Old title")
    ]


def test_a_question_nothing_readable_supports_is_refused_without_asking_the_model(
    db: Session,
) -> None:
    employee = create_random_employee(db)
    publish(db, employee, title="Holidays", body=f"{random_lower_string()} days off.")
    llm = RecordingLLM()

    conversation = ask(db, employee, f"What is {random_lower_string()}?", llm)

    assert answer_of(conversation) == (conversations.REFUSAL, [])
    assert llm.sources == []


def test_the_relevance_threshold_decides_what_is_alike_enough(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    # Shares one word in three with the question
    document = publish(db, employee, title="Faint", body=f"{word} other things")
    question = f"{word} unrelated words"

    monkeypatch.setattr(settings, "ANSWER_MIN_SIMILARITY", 0.5)
    assert answer_of(ask(db, employee, question)) == (conversations.REFUSAL, [])

    monkeypatch.setattr(settings, "ANSWER_MIN_SIMILARITY", 0.2)
    assert answer_of(ask(db, employee, question))[1] == [
        CitationPublic(document_id=document.id, title="Faint")
    ]


class CitingLLM(FakeLLMProvider):
    """Answers, citing exactly the indexes it is given, whatever it was sent."""

    def __init__(self, cited: list[int]) -> None:
        self.cited = cited

    def answer(self, question: str, sources: Sequence[Source]) -> Answer:
        return Answer(text="An answer.", cited=self.cited)


def test_an_answer_cites_only_documents_retrieved_for_it(db: Session) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    document = publish(db, employee, title="Only", body=f"{word} only.")

    conversation = ask(db, employee, f"{word}?", CitingLLM([7, 0, -1, 0]))

    assert answer_of(conversation) == (
        "An answer.",
        [CitationPublic(document_id=document.id, title="Only")],
    )


def test_an_answer_that_cites_nothing_is_a_refusal(db: Session) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    publish(db, employee, title="Some", body=f"{word} here.")

    conversation = ask(db, employee, f"{word}?", CitingLLM([]))

    assert answer_of(conversation) == (conversations.REFUSAL, [])


def test_nobody_else_can_list_or_open_a_conversation(db: Session) -> None:
    owner = create_random_employee(db)
    other = create_random_employee(db)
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
    def answer(self, question: str, sources: Sequence[Source]) -> Answer:
        raise LLMFailed("The provider is down")


class FailingEmbedder(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(dimensions=EMBEDDER.dimensions)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingFailed("The provider is down")


def conversations_of(db: Session, employee: Employee) -> int:
    db.expire_all()
    return db.exec(
        select(func.count())
        .select_from(Conversation)
        .where(col(Conversation.employee_id) == employee.id)
    ).one()


def test_a_failing_model_stores_nothing(db: Session) -> None:
    employee = create_random_employee(db)
    word = random_lower_string()
    publish(db, employee, title="Some", body=f"{word} here.")

    with pytest.raises(conversations.AnsweringFailed):
        ask(db, employee, f"{word}?", FailingLLM())

    assert conversations.list_conversations(db, owner=employee).count == 0


def test_a_failing_embedder_stores_nothing(db: Session) -> None:
    employee = create_random_employee(db)

    with pytest.raises(conversations.AnsweringFailed):
        conversations.start_conversation(
            db,
            employee=employee,
            question="Anything?",
            embedder=FailingEmbedder(),
            llm=FakeLLMProvider(),
        )

    assert conversations.list_conversations(db, owner=employee).count == 0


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
        employee=administrator,
        question=f"{word} then?",
        embedder=smaller,
        llm=FakeLLMProvider(),
    )
    assert older.id in [citation.document_id for citation in answer_of(conversation)[1]]
    assert current.id not in [
        citation.document_id for citation in answer_of(conversation)[1]
    ]
