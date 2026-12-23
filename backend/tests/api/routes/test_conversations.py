"""
How Conversations answer over HTTP. The rules themselves are covered against
`app.conversations` in tests/test_conversations.py.
"""

from collections.abc import Sequence
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.api.deps import get_llm_provider
from app.core.config import settings
from app.llm import Answer, LLMFailed, Source, Turn
from app.main import app
from tests.api.routes.test_documents import (
    DOCUMENTS,
    WORKSPACES,
    signed_in_user,
    workspace_with,
)
from tests.utils.uploads import sample
from tests.utils.utils import get_administrator_token_headers, random_lower_string

pytestmark = pytest.mark.usefixtures("no_other_documents")

CONVERSATIONS = f"{settings.API_V1_STR}/conversations"


def test_a_user_asks_and_opens_the_cited_document(
    client: TestClient, db: Session
) -> None:
    user_id, user = signed_in_user(client, db)
    word = random_lower_string()
    r = client.post(
        f"{DOCUMENTS}/",
        headers=user,
        json={
            "workspace_id": workspace_with(client, user_id),
            "title": "Holidays",
            "body": f"Everyone gets {word} days off.",
        },
    )
    document_id = r.json()["id"]

    r = client.post(
        f"{CONVERSATIONS}/",
        headers=user,
        json={"question": f"  How many {word} days off? "},
    )

    assert r.status_code == 200
    conversation = r.json()
    question, answer = conversation["messages"]
    assert (question["role"], question["content"]) == (
        "question",
        f"How many {word} days off?",
    )
    assert answer["role"] == "answer"
    assert answer["citations"] == [{"document_id": document_id, "title": "Holidays"}]
    r = client.get(f"{CONVERSATIONS}/{conversation['id']}", headers=user)
    assert r.json() == conversation
    r = client.get(f"{CONVERSATIONS}/", headers=user)
    assert [summary["id"] for summary in r.json()["data"]] == [conversation["id"]]
    r = client.get(f"{DOCUMENTS}/{answer['citations'][0]['document_id']}", headers=user)
    assert r.json()["title"] == "Holidays"


def test_nobody_else_can_open_a_conversation_or_learn_what_it_cited(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    _, owner = signed_in_user(client, db)
    _, other = signed_in_user(client, db)
    r = client.post(
        f"{CONVERSATIONS}/", headers=owner, json={"question": "Who is it for?"}
    )
    conversation_id = r.json()["id"]

    for headers in (other, administrator_token_headers):
        r = client.get(f"{CONVERSATIONS}/{conversation_id}", headers=headers)
        assert (r.status_code, r.json()) == (404, {"detail": "Conversation not found"})
        r = client.get(f"{CONVERSATIONS}/", headers=headers)
        assert conversation_id not in [summary["id"] for summary in r.json()["data"]]


def test_a_missing_conversation_answers_as_someone_elses_does(
    client: TestClient, db: Session
) -> None:
    _, user = signed_in_user(client, db)

    r = client.get(
        f"{CONVERSATIONS}/00000000-0000-0000-0000-000000000000", headers=user
    )

    assert (r.status_code, r.json()) == (404, {"detail": "Conversation not found"})


@pytest.mark.parametrize("question", ["   ", "x" * 4001])
def test_an_empty_or_overlong_question_is_invalid(
    client: TestClient, db: Session, question: str
) -> None:
    _, user = signed_in_user(client, db)

    r = client.post(f"{CONVERSATIONS}/", headers=user, json={"question": question})

    assert r.status_code == 422


def test_asking_needs_a_session(client: TestClient) -> None:
    r = client.post(f"{CONVERSATIONS}/", json={"question": "Anything?"})

    assert r.status_code == 401


class FailingLLM:
    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        raise LLMFailed("The provider is down")


def test_a_provider_failure_is_a_clear_error_and_keeps_nothing(
    client: TestClient, db: Session
) -> None:
    user_id, user = signed_in_user(client, db)
    word = random_lower_string()
    client.post(
        f"{DOCUMENTS}/",
        headers=user,
        json={
            "workspace_id": workspace_with(client, user_id),
            "title": "Some",
            "body": f"{word} here.",
        },
    )

    app.dependency_overrides[get_llm_provider] = FailingLLM
    try:
        r = client.post(
            f"{CONVERSATIONS}/", headers=user, json={"question": f"{word}?"}
        )
    finally:
        app.dependency_overrides.pop(get_llm_provider)

    assert r.status_code == 503
    assert r.json()["detail"] == (
        "The question could not be answered right now, so nothing was kept. "
        "Try again later."
    )
    r = client.get(f"{CONVERSATIONS}/", headers=user)
    assert r.json()["count"] == 0


def test_a_user_asks_a_follow_up_in_their_conversation(
    client: TestClient, db: Session
) -> None:
    user_id, user = signed_in_user(client, db)
    word = random_lower_string()
    r = client.post(
        f"{DOCUMENTS}/",
        headers=user,
        json={
            "workspace_id": workspace_with(client, user_id),
            "title": "Holidays",
            "body": f"Everyone gets {word} days off.",
        },
    )
    document_id = r.json()["id"]
    r = client.post(
        f"{CONVERSATIONS}/",
        headers=user,
        json={"question": f"How many {word} days off?"},
    )
    conversation = r.json()

    r = client.post(
        f"{CONVERSATIONS}/{conversation['id']}/questions",
        headers=user,
        json={"question": " And part-timers? "},
    )

    assert r.status_code == 200
    followed = r.json()
    assert followed["messages"][:2] == conversation["messages"]
    question, answer = followed["messages"][2:]
    assert (question["role"], question["content"]) == ("question", "And part-timers?")
    assert answer["citations"] == [{"document_id": document_id, "title": "Holidays"}]
    r = client.get(f"{CONVERSATIONS}/{conversation['id']}", headers=user)
    assert r.json() == followed


def test_nobody_else_can_ask_in_a_conversation(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    _, owner = signed_in_user(client, db)
    _, other = signed_in_user(client, db)
    r = client.post(f"{CONVERSATIONS}/", headers=owner, json={"question": "Mine?"})
    conversation_id = r.json()["id"]

    for headers in (other, administrator_token_headers):
        r = client.post(
            f"{CONVERSATIONS}/{conversation_id}/questions",
            headers=headers,
            json={"question": "May I?"},
        )
        assert (r.status_code, r.json()) == (404, {"detail": "Conversation not found"})


@pytest.mark.parametrize("question", ["   ", "x" * 4001])
def test_an_empty_or_overlong_follow_up_is_invalid(
    client: TestClient, db: Session, question: str
) -> None:
    _, user = signed_in_user(client, db)
    r = client.post(f"{CONVERSATIONS}/", headers=user, json={"question": "Hi?"})

    r = client.post(
        f"{CONVERSATIONS}/{r.json()['id']}/questions",
        headers=user,
        json={"question": question},
    )

    assert r.status_code == 422


def test_a_follow_up_a_provider_fails_to_answer_is_a_clear_error(
    client: TestClient, db: Session
) -> None:
    user_id, user = signed_in_user(client, db)
    word = random_lower_string()
    client.post(
        f"{DOCUMENTS}/",
        headers=user,
        json={
            "workspace_id": workspace_with(client, user_id),
            "title": "Some",
            "body": f"{word} here.",
        },
    )
    r = client.post(f"{CONVERSATIONS}/", headers=user, json={"question": "Hi?"})
    conversation = r.json()

    app.dependency_overrides[get_llm_provider] = FailingLLM
    try:
        r = client.post(
            f"{CONVERSATIONS}/{conversation['id']}/questions",
            headers=user,
            json={"question": f"{word}?"},
        )
    finally:
        app.dependency_overrides.pop(get_llm_provider)

    assert r.status_code == 503
    r = client.get(f"{CONVERSATIONS}/{conversation['id']}", headers=user)
    assert r.json() == conversation


def test_answers_citing_a_lost_or_deleted_document_stay_and_its_citation_is_not_found(
    client: TestClient, db: Session
) -> None:
    user_id, user = signed_in_user(client, db)
    lost_word, deleted_word = random_lower_string(), random_lower_string()
    lost_workspace = workspace_with(client, user_id)
    cited: dict[str, str] = {}
    for title, word, workspace_id in (
        ("Lost", lost_word, lost_workspace),
        ("Deleted", deleted_word, workspace_with(client, user_id)),
    ):
        r = client.post(
            f"{DOCUMENTS}/",
            headers=user,
            json={"workspace_id": workspace_id, "title": title, "body": f"{word}."},
        )
        cited[title] = r.json()["id"]
    r = client.post(f"{CONVERSATIONS}/", headers=user, json={"question": "Hi?"})
    conversation_id = r.json()["id"]
    for word in (lost_word, deleted_word):
        client.post(
            f"{CONVERSATIONS}/{conversation_id}/questions",
            headers=user,
            json={"question": f"{word}?"},
        )
    r = client.get(f"{CONVERSATIONS}/{conversation_id}", headers=user)
    before = r.json()

    client.delete(
        f"{WORKSPACES}/{lost_workspace}/users/{user_id}",
        headers=get_administrator_token_headers(client),
    )
    client.delete(f"{DOCUMENTS}/{cited['Deleted']}", headers=user)

    r = client.get(f"{CONVERSATIONS}/{conversation_id}", headers=user)
    assert r.json() == before
    assert {c["title"] for m in before["messages"] for c in m["citations"]} == {
        "Lost",
        "Deleted",
    }
    for document_id in cited.values():
        r = client.get(f"{DOCUMENTS}/{document_id}", headers=user)
        assert r.status_code == 404
    r = client.post(
        f"{CONVERSATIONS}/{conversation_id}/questions",
        headers=user,
        json={"question": "And now?"},
    )
    assert r.status_code == 200
    assert r.json()["messages"][:6] == before["messages"]


CURRENT = f"{CONVERSATIONS}/current"


def started(client: TestClient, headers: dict[str, str], question: str) -> str:
    r = client.post(f"{CONVERSATIONS}/", headers=headers, json={"question": question})
    assert r.status_code == 200
    conversation_id: str = r.json()["id"]
    return conversation_id


def test_a_user_saves_and_empties_their_current_conversation(
    client: TestClient, db: Session
) -> None:
    _, user = signed_in_user(client, db)
    r = client.get(CURRENT, headers=user)
    assert (r.status_code, r.json()) == (200, {"conversation_id": None})
    first, second = started(client, user, "One?"), started(client, user, "Two?")

    # The last save wins, and every later read has it
    for conversation_id in (first, second, first, None):
        r = client.put(CURRENT, headers=user, json={"conversation_id": conversation_id})
        assert (r.status_code, r.json()) == (200, {"conversation_id": conversation_id})
        r = client.get(CURRENT, headers=user)
        assert r.json() == {"conversation_id": conversation_id}


def test_nobody_else_can_read_or_change_a_users_current_conversation(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    _, owner = signed_in_user(client, db)
    _, other = signed_in_user(client, db)
    mine = started(client, owner, "Mine?")
    client.put(CURRENT, headers=owner, json={"conversation_id": mine})

    for headers in (other, administrator_token_headers):
        theirs = started(client, headers, "Theirs?")
        r = client.put(CURRENT, headers=headers, json={"conversation_id": theirs})
        assert r.status_code == 200
        # Refused, and what they had saved stays
        r = client.put(CURRENT, headers=headers, json={"conversation_id": mine})
        assert (r.status_code, r.json()) == (404, {"detail": "Conversation not found"})
        r = client.get(CURRENT, headers=headers)
        assert r.json() == {"conversation_id": theirs}
        client.put(CURRENT, headers=headers, json={"conversation_id": None})

    r = client.get(CURRENT, headers=owner)
    assert r.json() == {"conversation_id": mine}


def test_saving_a_missing_conversation_as_current_is_not_found(
    client: TestClient, db: Session
) -> None:
    _, user = signed_in_user(client, db)

    r = client.put(
        CURRENT,
        headers=user,
        json={"conversation_id": "00000000-0000-0000-0000-000000000000"},
    )

    assert (r.status_code, r.json()) == (404, {"detail": "Conversation not found"})


def test_which_conversation_is_current_must_be_said(
    client: TestClient, db: Session
) -> None:
    _, user = signed_in_user(client, db)

    r = client.put(CURRENT, headers=user, json={})

    assert r.status_code == 422


def test_the_current_conversation_needs_a_session(client: TestClient) -> None:
    assert client.get(CURRENT).status_code == 401
    assert client.put(CURRENT, json={"conversation_id": None}).status_code == 401


class HistoryRecordingLLM:
    """Cites only the source titled "Kept", and keeps what it was sent."""

    def __init__(self) -> None:
        self.histories: list[list[Turn]] = []
        self.sources: list[Source] = []

    def answer(
        self, question: str, sources: Sequence[Source], history: Sequence[Turn]
    ) -> Answer:
        self.histories.append(list(history))
        self.sources.extend(sources)
        titles = [source.title for source in sources]
        return Answer(text="From Kept.", cited=[titles.index("Kept")])


def test_turns_answered_from_a_document_since_lost_are_not_sent_to_the_model(
    client: TestClient, db: Session
) -> None:
    user_id, user = signed_in_user(client, db)
    kept, lost = random_lower_string(), random_lower_string()
    lost_workspace = workspace_with(client, user_id)
    for title, word, workspace_id in (
        ("Kept", kept, workspace_with(client, user_id)),
        ("Lost", lost, lost_workspace),
    ):
        r = client.post(
            f"{DOCUMENTS}/",
            headers=user,
            json={"workspace_id": workspace_id, "title": title, "body": f"{word}."},
        )
        assert r.status_code == 200
    # No word shared between the Documents, which would retrieve both
    llm = HistoryRecordingLLM()
    app.dependency_overrides[get_llm_provider] = lambda: llm
    try:

        def ask(path: str, question: str) -> dict[str, Any]:
            r = client.post(path, headers=user, json={"question": question})
            assert r.status_code == 200
            conversation: dict[str, Any] = r.json()
            return conversation

        conversation = ask(f"{CONVERSATIONS}/", f"{kept}?")
        questions = f"{CONVERSATIONS}/{conversation['id']}/questions"
        # Retrieves both Documents, though the answer cites only Kept
        conversation = ask(questions, f"{kept} {lost}?")
        assert {c["title"] for c in conversation["messages"][3]["citations"]} == {
            "Kept"
        }
        client.delete(
            f"{WORKSPACES}/{lost_workspace}/users/{user_id}",
            headers=get_administrator_token_headers(client),
        )
        llm.sources.clear()

        conversation = ask(questions, f"{kept} again?")
    finally:
        app.dependency_overrides.pop(get_llm_provider)

    # Only the first turn, answered from Kept alone, is sent with the third
    assert llm.histories[0] == []
    assert [[turn.question for turn in history] for history in llm.histories[1:]] == [
        [f"{kept}?"],
        [f"{kept}?"],
    ]
    assert all(source.title == "Kept" for source in llm.sources)
    # The turn answered from the lost Document stays in view
    assert len(conversation["messages"]) == 6
    assert conversation["messages"][2]["content"] == f"{kept} {lost}?"


def upload_sample(
    client: TestClient, headers: dict[str, str], workspace_id: str, name: str
) -> str:
    r = client.post(
        f"{DOCUMENTS}/upload",
        headers=headers,
        data={"workspace_id": workspace_id, "title": name},
        files={"file": (name, sample(name), "application/octet-stream")},
    )
    assert r.status_code == 200
    document_id: str = r.json()["id"]
    return document_id


def cited_by_asking(client: TestClient, headers: dict[str, str], question: str) -> Any:
    r = client.post(f"{CONVERSATIONS}/", headers=headers, json={"question": question})
    assert r.status_code == 200
    return r.json()["messages"][-1]["citations"]


SABBATICAL = "How many weeks of sabbatical may a User take?"
EXPENSES = "Within how many days are receipts for travel expenses filed?"


def test_an_uploaded_pdf_or_docx_answers_only_those_who_can_read_it(
    client: TestClient, db: Session
) -> None:
    reader_id, reader = signed_in_user(client, db)
    _, outsider = signed_in_user(client, db)
    workspace_id = workspace_with(client, reader_id)
    pdf_id = upload_sample(client, reader, workspace_id, "handbook.pdf")
    docx_id = upload_sample(client, reader, workspace_id, "handbook.docx")

    assert cited_by_asking(client, reader, SABBATICAL) == [
        {"document_id": pdf_id, "title": "handbook.pdf"}
    ]
    assert cited_by_asking(client, reader, EXPENSES) == [
        {"document_id": docx_id, "title": "handbook.docx"}
    ]
    for question in (SABBATICAL, EXPENSES):
        assert cited_by_asking(client, outsider, question) == []


def test_a_replaced_upload_answers_only_from_its_new_text(
    client: TestClient, db: Session
) -> None:
    reader_id, reader = signed_in_user(client, db)
    document_id = upload_sample(
        client, reader, workspace_with(client, reader_id), "handbook.pdf"
    )

    r = client.put(
        f"{DOCUMENTS}/{document_id}/original",
        headers=reader,
        files={"file": ("handbook.docx", sample("handbook.docx"), "")},
    )
    assert r.status_code == 200

    assert cited_by_asking(client, reader, SABBATICAL) == []
    assert [c["document_id"] for c in cited_by_asking(client, reader, EXPENSES)] == [
        document_id
    ]


def test_an_upload_with_no_text_answers_nothing(
    client: TestClient, db: Session
) -> None:
    reader_id, reader = signed_in_user(client, db)
    upload_sample(client, reader, workspace_with(client, reader_id), "scan.pdf")

    assert cited_by_asking(client, reader, SABBATICAL) == []
