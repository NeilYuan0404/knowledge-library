"""
How publishing, reading, changing and deleting Documents answer over HTTP. The rules themselves
are covered against `app.documents` in tests/test_documents.py.
"""

import uuid
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlmodel import Session

from app.core.config import settings
from app.models import EmployeeCreate
from tests.utils.employee import (
    add_employee,
    create_random_employee,
    employee_authentication_headers,
)
from tests.utils.uploads import DOCX, LEGACY_DOC, PDF
from tests.utils.utils import (
    get_administrator_token_headers,
    random_email,
    random_lower_string,
)

DOCUMENTS = f"{settings.API_V1_STR}/documents"
WORKSPACES = f"{settings.API_V1_STR}/workspaces"


def signed_in_employee(
    client: TestClient, db: Session, full_name: str | None = None
) -> tuple[str, dict[str, str]]:
    """Add an Employee and sign them in, returning their id and headers."""
    email, password = random_email(), random_lower_string()
    employee = add_employee(
        db, EmployeeCreate(email=email, password=password, full_name=full_name)
    )
    headers = employee_authentication_headers(
        client=client, email=email, password=password
    )
    return str(employee.id), headers


def workspace_with(client: TestClient, *employee_ids: str) -> str:
    administrator = get_administrator_token_headers(client)
    r = client.post(
        f"{WORKSPACES}/",
        headers=administrator,
        json={"name": f"Workspace {random_lower_string()}"},
    )
    assert r.status_code == 200
    workspace_id: str = r.json()["id"]
    for employee_id in employee_ids:
        r = client.put(
            f"{WORKSPACES}/{workspace_id}/employees/{employee_id}",
            headers=administrator,
        )
        assert r.status_code == 200
    return workspace_id


def publish(
    client: TestClient, headers: dict[str, str], workspace_id: str, title: str = "Guide"
) -> Response:
    return client.post(
        f"{DOCUMENTS}/",
        headers=headers,
        json={"workspace_id": workspace_id, "title": title, "body": "# Hello"},
    )


def test_employee_publishes_and_a_colleague_lists_and_opens_it(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)

    r = publish(client, publisher, workspace_id, title="  Guide ")
    assert r.status_code == 200
    document = r.json()
    assert document["title"] == "Guide"
    assert document["body"] == "# Hello"
    assert document["workspace_id"] == workspace_id
    assert document["workspace_name"].startswith("Workspace ")
    assert "@" in document["publisher"]

    r = client.get(f"{DOCUMENTS}/", headers=colleague)
    assert r.status_code == 200
    assert [d["id"] for d in r.json()["data"]] == [document["id"]]
    assert "body" not in r.json()["data"][0]

    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=colleague)
    assert r.status_code == 200
    # Only the publisher may change it
    assert r.json() == {**document, "can_change": False}


def test_publishing_outside_ones_workspaces_is_refused(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    workspace_id = workspace_with(client, str(create_random_employee(db).id))
    _, outsider = signed_in_employee(client, db)

    for headers in (outsider, administrator_token_headers):
        r = publish(client, headers, workspace_id)
        assert r.status_code == 400
        assert (
            r.json()["detail"] == "You can publish only into a Workspace you belong to"
        )


@pytest.mark.parametrize(
    ("title", "body"),
    [("x" * 256, "# Hello"), ("Guide", "x" * 100_001)],
)
def test_publishing_an_overlong_title_or_markdown_is_invalid(
    client: TestClient, db: Session, title: str, body: str
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = client.post(
        f"{DOCUMENTS}/",
        headers=publisher,
        json={"workspace_id": workspace_id, "title": title, "body": body},
    )
    assert r.status_code == 422
    assert client.get(f"{DOCUMENTS}/", headers=publisher).json()["count"] == 0


def test_a_document_at_the_title_and_markdown_limits_is_published(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    title, body = "T" * 255, "m" * 100_000

    r = client.post(
        f"{DOCUMENTS}/",
        headers=publisher,
        json={
            "workspace_id": workspace_with(client, publisher_id),
            "title": title,
            "body": body,
        },
    )
    assert r.status_code == 200
    assert (r.json()["title"], r.json()["body"]) == (title, body)


def test_publishing_without_a_title_is_invalid(client: TestClient, db: Session) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = publish(client, publisher, workspace_id, title="   ")
    assert r.status_code == 422


def test_opening_an_unreadable_document_is_not_found_like_a_missing_one(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    _, outsider = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    unreadable = client.get(f"{DOCUMENTS}/{document['id']}", headers=outsider)
    missing = client.get(f"{DOCUMENTS}/{uuid.uuid4()}", headers=outsider)
    assert unreadable.status_code == missing.status_code == 404
    assert unreadable.json() == missing.json() == {"detail": "Document not found"}
    assert client.get(f"{DOCUMENTS}/", headers=outsider).json()["count"] == 0


def test_administrator_opens_any_document(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=administrator_token_headers)
    assert r.status_code == 200


def test_a_document_cannot_be_moved_to_another_workspace(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    document = publish(client, publisher, workspace_id).json()

    r = client.patch(
        f"{DOCUMENTS}/{document['id']}",
        headers=publisher,
        json={"workspace_id": workspace_with(client, publisher_id)},
    )
    assert r.status_code == 422
    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.json()["workspace_id"] == workspace_id


def test_workspace_containing_a_document_cannot_be_deleted(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    publish(client, publisher, workspace_id)

    r = client.delete(
        f"{WORKSPACES}/{workspace_id}", headers=administrator_token_headers
    )
    assert r.status_code == 409
    assert r.json()["detail"] == (
        "This Workspace contains Documents, so it cannot be deleted"
    )
    r = client.get(f"{WORKSPACES}/{workspace_id}", headers=administrator_token_headers)
    assert r.status_code == 200


def test_publisher_is_shown_by_name_or_by_email_when_they_have_none(
    client: TestClient, db: Session
) -> None:
    named_id, named = signed_in_employee(client, db, full_name="Grace Hopper")
    unnamed_id, unnamed = signed_in_employee(client, db)
    workspace_id = workspace_with(client, named_id, unnamed_id)
    unnamed_email = client.get(
        f"{settings.API_V1_STR}/employees/me", headers=unnamed
    ).json()["email"]

    by_named = publish(client, named, workspace_id).json()
    by_unnamed = publish(client, unnamed, workspace_id).json()

    listed = client.get(f"{DOCUMENTS}/", headers=named).json()["data"]
    publishers = {d["id"]: d["publisher"] for d in listed}
    assert publishers == {
        by_named["id"]: "Grace Hopper",
        by_unnamed["id"]: unnamed_email,
    }
    assert by_unnamed["publisher"] == unnamed_email


def test_administrator_lists_documents_of_workspaces_they_do_not_belong_to(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    r = client.get(f"{DOCUMENTS}/", headers=administrator_token_headers)
    assert r.status_code == 200
    assert document["id"] in {d["id"] for d in r.json()["data"]}


def test_publisher_removed_from_the_workspace_can_no_longer_read_it(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)
    document = publish(client, publisher, workspace_id).json()

    r = client.delete(
        f"{WORKSPACES}/{workspace_id}/employees/{publisher_id}",
        headers=administrator_token_headers,
    )
    assert r.status_code == 200

    assert (
        client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher).status_code
        == 404
    )
    assert client.get(f"{DOCUMENTS}/", headers=publisher).json()["count"] == 0
    assert (
        client.get(f"{DOCUMENTS}/{document['id']}", headers=colleague).status_code
        == 200
    )


NOT_PUBLISHER = (
    "Only its publisher or an Administrator can change or delete this Document"
)


def test_publisher_changes_and_deletes_their_document(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)
    document = publish(client, publisher, workspace_id).json()
    assert document["can_change"] is True
    assert document["changed_by_administrator"] is None

    r = client.patch(
        f"{DOCUMENTS}/{document['id']}",
        headers=publisher,
        json={"title": " Guide v2 ", "body": "# Changed"},
    )
    assert r.status_code == 200
    assert (r.json()["title"], r.json()["body"]) == ("Guide v2", "# Changed")
    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=colleague)
    assert (r.json()["title"], r.json()["body"]) == ("Guide v2", "# Changed")
    assert r.json()["can_change"] is False

    r = client.delete(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.status_code == 200
    assert r.json() == {"message": "Document deleted successfully"}
    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=colleague)
    assert r.status_code == 404


def test_changing_to_an_overlong_title_or_markdown_is_invalid(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    for change in ({"title": "x" * 256}, {"body": "x" * 100_001}):
        r = client.patch(
            f"{DOCUMENTS}/{document['id']}", headers=publisher, json=change
        )
        assert r.status_code == 422
    kept = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher).json()
    assert (kept["title"], kept["body"]) == ("Guide", "# Hello")


def test_changing_to_an_empty_title_or_markdown_is_invalid(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    for change in ({"title": "  "}, {"body": ""}):
        r = client.patch(
            f"{DOCUMENTS}/{document['id']}", headers=publisher, json=change
        )
        assert r.status_code == 422


def test_another_employee_in_the_workspace_cannot_change_or_delete_it(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    document = publish(
        client, publisher, workspace_with(client, publisher_id, colleague_id)
    ).json()

    changed = client.patch(
        f"{DOCUMENTS}/{document['id']}", headers=colleague, json={"title": "Mine"}
    )
    deleted = client.delete(f"{DOCUMENTS}/{document['id']}", headers=colleague)
    for r in (changed, deleted):
        assert r.status_code == 400
        assert r.json()["detail"] == NOT_PUBLISHER
    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.json()["title"] == "Guide"


def test_employee_outside_the_workspace_changes_nothing_as_if_it_does_not_exist(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    _, outsider = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    changed = client.patch(
        f"{DOCUMENTS}/{document['id']}", headers=outsider, json={"title": "Mine"}
    )
    deleted = client.delete(f"{DOCUMENTS}/{document['id']}", headers=outsider)
    for r in (changed, deleted):
        assert r.status_code == 404
        assert r.json() == {"detail": "Document not found"}


def test_publisher_removed_from_the_workspace_regains_their_document_on_rejoining(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    document = publish(client, publisher, workspace_id).json()
    membership = f"{WORKSPACES}/{workspace_id}/employees/{publisher_id}"

    r = client.delete(membership, headers=administrator_token_headers)
    assert r.status_code == 200
    changed = client.patch(
        f"{DOCUMENTS}/{document['id']}", headers=publisher, json={"title": "Late"}
    )
    deleted = client.delete(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    read = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert changed.status_code == deleted.status_code == read.status_code == 404

    r = client.put(membership, headers=administrator_token_headers)
    assert r.status_code == 200
    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert (r.status_code, r.json()["title"]) == (200, "Guide")
    r = client.patch(
        f"{DOCUMENTS}/{document['id']}", headers=publisher, json={"title": "Back"}
    )
    assert r.status_code == 200
    r = client.delete(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.status_code == 200


def test_administrator_changes_and_deletes_any_document_and_is_named_by_the_change(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db, full_name="Ada Lovelace")
    _, administrator = signed_in_employee(client, db, full_name="Grace Hopper")
    r = client.patch(
        f"{settings.API_V1_STR}/employees/{_id_of(client, administrator)}",
        headers=get_administrator_token_headers(client),
        json={"is_administrator": True},
    )
    assert r.status_code == 200
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()

    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=administrator)
    assert r.json()["can_change"] is True
    r = client.patch(
        f"{DOCUMENTS}/{document['id']}",
        headers=administrator,
        json={"body": "# Corrected"},
    )
    assert r.status_code == 200

    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.json()["body"] == "# Corrected"
    assert r.json()["publisher"] == "Ada Lovelace"
    assert r.json()["changed_by_administrator"] == "Grace Hopper"

    r = client.delete(f"{DOCUMENTS}/{document['id']}", headers=administrator)
    assert r.status_code == 200
    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.status_code == 404


def _id_of(client: TestClient, headers: dict[str, str]) -> str:
    me: str = client.get(f"{settings.API_V1_STR}/employees/me", headers=headers).json()[
        "id"
    ]
    return me


def upload(
    client: TestClient,
    headers: dict[str, str],
    workspace_id: str,
    filename: str = "report.pdf",
    content: bytes = PDF,
    title: str = "Quarterly report",
) -> Response:
    return client.post(
        f"{DOCUMENTS}/upload",
        headers=headers,
        data={"workspace_id": workspace_id, "title": title},
        files={"file": (filename, content, "application/octet-stream")},
    )


@pytest.mark.parametrize(
    ("filename", "content", "content_type"),
    [
        ("Q3 報告 (Ada's).pdf", PDF, "application/pdf"),
        (
            "Handbook.docx",
            DOCX,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
    ],
)
def test_employee_uploads_and_a_colleague_opens_the_original(
    client: TestClient, db: Session, filename: str, content: bytes, content_type: str
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)

    r = upload(
        client,
        publisher,
        workspace_id,
        filename=filename,
        content=content,
        title="  Quarterly report ",
    )
    assert r.status_code == 200
    document = r.json()
    assert document["title"] == "Quarterly report"
    assert document["body"] is None
    assert document["original"] == {
        "filename": filename,
        "content_type": content_type,
        "size": len(content),
    }

    r = client.get(f"{DOCUMENTS}/", headers=colleague)
    assert [d["id"] for d in r.json()["data"]] == [document["id"]]

    r = client.get(f"{DOCUMENTS}/{document['id']}/original", headers=colleague)
    assert r.status_code == 200
    assert r.content == content
    assert r.headers["content-type"] == content_type
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cache-control"] == "private, no-store"
    disposition = r.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert f"filename*=UTF-8''{quote(filename)}" in disposition


@pytest.mark.parametrize(
    ("filename", "content"),
    [("notes.doc", LEGACY_DOC), ("notes.docx", LEGACY_DOC), ("notes.txt", b"hi")],
)
def test_uploading_another_format_is_refused_naming_the_supported_ones(
    client: TestClient, db: Session, filename: str, content: bytes
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = upload(client, publisher, workspace_id, filename=filename, content=content)

    assert r.status_code == 415
    assert r.json()["detail"] == "Only PDF and .docx files can be uploaded"
    assert client.get(f"{DOCUMENTS}/", headers=publisher).json()["count"] == 0


def test_uploading_over_the_limit_is_refused_stating_it(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "DOCUMENT_UPLOAD_MAX_BYTES", 1024 * 1024)
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = upload(client, publisher, workspace_id, content=PDF + b"\0" * 1024 * 1024)

    assert r.status_code == 413
    assert r.json()["detail"] == "An upload can be at most 1 MB"


def test_uploading_outside_ones_workspaces_is_refused(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    workspace_id = workspace_with(client, str(create_random_employee(db).id))
    _, outsider = signed_in_employee(client, db)

    for headers in (outsider, administrator_token_headers):
        r = upload(client, headers, workspace_id)
        assert r.status_code == 400
        assert (
            r.json()["detail"] == "You can publish only into a Workspace you belong to"
        )


@pytest.mark.parametrize(
    "form",
    [
        {"title": "   "},
        {"title": "x" * 256},
        {"workspace_id": "not-a-uuid"},
    ],
)
def test_uploading_with_an_invalid_title_or_workspace_is_invalid(
    client: TestClient, db: Session, form: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = client.post(
        f"{DOCUMENTS}/upload",
        headers=publisher,
        data={"workspace_id": workspace_id, "title": "Report", **form},
        files={"file": ("report.pdf", PDF, "application/pdf")},
    )

    assert r.status_code == 422
    assert client.get(f"{DOCUMENTS}/", headers=publisher).json()["count"] == 0


def test_uploading_without_a_file_is_invalid(client: TestClient, db: Session) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = client.post(
        f"{DOCUMENTS}/upload",
        headers=publisher,
        data={"workspace_id": workspace_id, "title": "Report"},
    )

    assert r.status_code == 422


def test_original_requested_directly_is_hidden_from_those_who_cannot_read_it(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    _, outsider = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    document_id = upload(client, publisher, workspace_id).json()["id"]
    original = f"{DOCUMENTS}/{document_id}/original"

    r = client.get(original, headers=outsider)
    assert r.status_code == 404
    assert r.json()["detail"] == "Document not found"
    assert client.get(original).status_code == 401
    r = client.get(f"{DOCUMENTS}/{uuid.uuid4()}/original", headers=publisher)
    assert r.status_code == 404


def test_markdown_document_has_no_original(client: TestClient, db: Session) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = publish(client, publisher, workspace_with(client, publisher_id)).json()
    assert document["original"] is None

    r = client.get(f"{DOCUMENTS}/{document['id']}/original", headers=publisher)

    assert r.status_code == 404


def test_editing_an_uploads_markdown_is_refused(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document_id = upload(
        client, publisher, workspace_with(client, publisher_id)
    ).json()["id"]

    r = client.patch(
        f"{DOCUMENTS}/{document_id}", headers=publisher, json={"body": "# Markdown"}
    )

    assert r.status_code == 400
    assert r.json()["detail"] == "Only a Markdown Document can be edited in place"


def replace(
    client: TestClient,
    headers: dict[str, str],
    document_id: str,
    filename: str = "Handbook.docx",
    content: bytes = DOCX,
    title: str | None = None,
) -> Response:
    return client.put(
        f"{DOCUMENTS}/{document_id}/original",
        headers=headers,
        data={"title": title} if title is not None else None,
        files={"file": (filename, content, "application/octet-stream")},
    )


def test_publisher_retitles_replaces_and_deletes_their_upload(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)
    document = upload(client, publisher, workspace_id).json()
    url = f"{DOCUMENTS}/{document['id']}"

    r = client.patch(url, headers=publisher, json={"title": "Annual report"})
    assert r.status_code == 200
    assert r.json()["title"] == "Annual report"
    assert r.json()["original"] == document["original"]

    r = replace(client, publisher, document["id"])
    assert r.status_code == 200
    replaced = r.json()
    assert (replaced["id"], replaced["title"]) == (document["id"], "Annual report")
    assert replaced["original"] == {
        "filename": "Handbook.docx",
        "content_type": (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        "size": len(DOCX),
    }
    r = client.get(f"{url}/original", headers=colleague)
    assert r.content == DOCX
    assert "filename*=UTF-8''Handbook.docx" in r.headers["content-disposition"]

    r = client.delete(url, headers=publisher)
    assert r.status_code == 200
    assert client.get(f"{url}/original", headers=colleague).status_code == 404


def test_replacing_and_retitling_an_upload_is_one_change(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = upload(client, publisher, workspace_with(client, publisher_id)).json()

    r = replace(client, publisher, document["id"], title="Annual report")

    assert r.status_code == 200
    assert r.json()["title"] == "Annual report"
    assert r.json()["original"]["filename"] == "Handbook.docx"
    r = client.get(f"{DOCUMENTS}/{document['id']}/original", headers=publisher)
    assert r.content == DOCX


def test_a_refused_replacement_does_not_retitle_the_upload(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = upload(client, publisher, workspace_with(client, publisher_id)).json()

    r = replace(
        client, publisher, document["id"], "notes.doc", LEGACY_DOC, "Annual report"
    )
    assert r.status_code == 415

    # A blank title is refused before the file is stored, so neither changes
    r = replace(client, publisher, document["id"], title="   ")
    assert r.status_code == 422

    r = client.get(f"{DOCUMENTS}/{document['id']}", headers=publisher)
    assert r.status_code == 200
    assert r.json()["title"] == document["title"]
    assert r.json()["original"] == document["original"]
    r = client.get(f"{DOCUMENTS}/{document['id']}/original", headers=publisher)
    assert r.content == PDF


def test_administrator_replaces_any_upload_and_is_named_by_the_change(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    document = upload(client, publisher, workspace_with(client, publisher_id)).json()

    r = replace(client, administrator_token_headers, document["id"])

    assert r.status_code == 200
    assert r.json()["changed_by_administrator"] == settings.FIRST_SUPERUSER
    r = client.get(f"{DOCUMENTS}/{document['id']}/original", headers=publisher)
    assert r.content == DOCX


def test_replacing_with_another_format_or_too_large_a_file_is_refused_and_keeps_the_upload(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "DOCUMENT_UPLOAD_MAX_BYTES", 1024 * 1024)
    publisher_id, publisher = signed_in_employee(client, db)
    document_id = upload(
        client, publisher, workspace_with(client, publisher_id)
    ).json()["id"]

    r = replace(client, publisher, document_id, "notes.doc", LEGACY_DOC)
    assert r.status_code == 415
    assert r.json()["detail"] == "Only PDF and .docx files can be uploaded"
    r = replace(client, publisher, document_id, "big.pdf", PDF + b"\0" * 1024 * 1024)
    assert r.status_code == 413
    assert r.json()["detail"] == "An upload can be at most 1 MB"

    r = client.get(f"{DOCUMENTS}/{document_id}/original", headers=publisher)
    assert r.content == PDF


def test_only_its_publisher_or_an_administrator_replaces_an_upload(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    _, outsider = signed_in_employee(client, db)
    document_id = upload(
        client, publisher, workspace_with(client, publisher_id, colleague_id)
    ).json()["id"]

    r = replace(client, colleague, document_id)
    assert r.status_code == 400
    assert r.json()["detail"] == (
        "Only its publisher or an Administrator can change or delete this Document"
    )
    r = replace(client, outsider, document_id)
    assert r.status_code == 404
    assert r.json()["detail"] == "Document not found"
    assert replace(client, publisher, str(uuid.uuid4())).status_code == 404
    assert client.put(f"{DOCUMENTS}/{document_id}/original").status_code == 401


def test_replacing_markdown_with_a_file_or_without_one_is_refused(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    markdown_id = publish(client, publisher, workspace_id).json()["id"]
    upload_id = upload(client, publisher, workspace_id).json()["id"]

    r = replace(client, publisher, markdown_id)
    assert r.status_code == 400
    assert r.json()["detail"] == (
        "Only an uploaded Document can be replaced with a file"
    )
    r = client.put(f"{DOCUMENTS}/{upload_id}/original", headers=publisher)
    assert r.status_code == 422


def test_upload_permissions_match_those_of_markdown(
    client: TestClient, db: Session, administrator_token_headers: dict[str, str]
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)
    document_id = upload(client, publisher, workspace_id).json()["id"]
    url = f"{DOCUMENTS}/{document_id}"

    # Another Employee in the Workspace neither retitles nor deletes it
    assert client.patch(url, headers=colleague, json={"title": "X"}).status_code == 400
    assert client.delete(url, headers=colleague).status_code == 400

    # Removed from the Workspace, the publisher can do nothing with it
    r = client.delete(
        f"{WORKSPACES}/{workspace_id}/employees/{publisher_id}",
        headers=administrator_token_headers,
    )
    assert r.status_code == 200
    assert client.patch(url, headers=publisher, json={"title": "X"}).status_code == 404
    assert replace(client, publisher, document_id).status_code == 404
    assert client.delete(url, headers=publisher).status_code == 404

    # An Administrator, outside the Workspace, retitles it, is named, and deletes it
    r = client.patch(
        url, headers=administrator_token_headers, json={"title": "Annual report"}
    )
    assert r.status_code == 200
    assert r.json()["changed_by_administrator"] == settings.FIRST_SUPERUSER
    r = client.get(url, headers=colleague)
    assert r.json()["title"] == "Annual report"
    assert r.json()["original"]["filename"] == "report.pdf"
    assert client.delete(url, headers=administrator_token_headers).status_code == 200
    assert client.get(f"{url}/original", headers=colleague).status_code == 404
