"""
Publishing and reading Documents, through `app.documents` against Postgres.
"""

import io
import uuid

import pytest
from sqlmodel import Session, col, delete

from app import documents
from app.core.config import Settings, settings
from app.models import (
    DocumentCreate,
    DocumentOriginal,
    DocumentPublic,
    DocumentUpdate,
    Employee,
    EmployeeCreate,
    Workspace,
    WorkspaceMembership,
)
from tests.utils.employee import (
    add_employee,
    create_random_employee,
    first_administrator,
)
from tests.utils.uploads import DOCM, DOCX, LEGACY_DOC, PDF, XLSX
from tests.utils.utils import random_email, random_lower_string


def make_workspace(db: Session, *employees: Employee) -> Workspace:
    workspace = Workspace(name=f"Workspace {random_lower_string()}")
    db.add(workspace)
    db.flush()
    for employee in employees:
        db.add(WorkspaceMembership(workspace_id=workspace.id, employee_id=employee.id))
    db.commit()
    db.refresh(workspace)
    return workspace


def markdown(workspace: Workspace, title: str = "Onboarding") -> DocumentCreate:
    return DocumentCreate(
        workspace_id=workspace.id, title=title, body="# Welcome\n\nRead *this* first."
    )


def test_published_document_is_readable_at_once_by_everyone_in_the_workspace(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)

    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    read = documents.read_document(db, reader=colleague, document_id=published.id)
    assert read.title == "Onboarding"
    assert read.body == "# Welcome\n\nRead *this* first."
    assert read.workspace_id == workspace.id
    assert read.publisher == publisher.email


def test_publisher_is_named_by_their_name_when_they_have_one(db: Session) -> None:
    publisher = add_employee(
        db,
        EmployeeCreate(
            email=random_email(),
            password=random_lower_string(),
            full_name="Ada Lovelace",
        ),
    )
    workspace = make_workspace(db, publisher)

    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    assert published.publisher == "Ada Lovelace"


def test_employee_outside_the_workspace_cannot_read_it_as_if_it_does_not_exist(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    outsider = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    with pytest.raises(documents.DocumentNotFound):
        documents.read_document(db, reader=outsider, document_id=published.id)


def test_administrator_reads_any_document_without_belonging_to_its_workspace(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    read = documents.read_document(
        db, reader=first_administrator(db), document_id=published.id
    )
    assert read.id == published.id


def test_publishing_into_a_workspace_one_does_not_belong_to_is_refused(
    db: Session,
) -> None:
    outsider = create_random_employee(db)
    workspace = make_workspace(db, create_random_employee(db))

    with pytest.raises(documents.NotInWorkspace):
        documents.publish_document(
            db, publisher=outsider, document_in=markdown(workspace)
        )


def test_administrator_too_publishes_only_where_they_belong(db: Session) -> None:
    workspace = make_workspace(db, create_random_employee(db))

    with pytest.raises(documents.NotInWorkspace):
        documents.publish_document(
            db, publisher=first_administrator(db), document_in=markdown(workspace)
        )


def test_removing_the_publisher_leaves_the_document_for_others_but_not_for_them(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    db.exec(
        delete(WorkspaceMembership).where(
            col(WorkspaceMembership.workspace_id) == workspace.id,
            col(WorkspaceMembership.employee_id) == publisher.id,
        )
    )
    db.commit()

    assert documents.read_document(db, reader=colleague, document_id=published.id)
    with pytest.raises(documents.DocumentNotFound):
        documents.read_document(db, reader=publisher, document_id=published.id)


def test_employee_lists_only_documents_of_their_workspaces_and_titles_may_repeat(
    db: Session,
) -> None:
    reader = create_random_employee(db)
    mine = make_workspace(db, reader)
    others = make_workspace(db, create_random_employee(db))
    first = documents.publish_document(
        db, publisher=reader, document_in=markdown(mine, title="Same title")
    )
    second = documents.publish_document(
        db, publisher=reader, document_in=markdown(mine, title="Same title")
    )
    hidden = documents.publish_document(
        db, publisher=first_administrator_in(db, others), document_in=markdown(others)
    )

    listed = documents.list_documents(db, reader=reader)
    assert [d.id for d in listed.data] == [second.id, first.id]
    assert listed.count == 2

    everything = documents.list_documents(db, reader=first_administrator(db), limit=100)
    listed_ids = {d.id for d in everything.data}
    assert {first.id, second.id, hidden.id} <= listed_ids


def first_administrator_in(db: Session, workspace: Workspace) -> Employee:
    administrator = first_administrator(db)
    db.add(WorkspaceMembership(workspace_id=workspace.id, employee_id=administrator.id))
    db.commit()
    return administrator


def test_publisher_changes_the_title_and_markdown_in_place(db: Session) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    changed = documents.change_document(
        db,
        editor=publisher,
        document_id=published.id,
        document_in=DocumentUpdate(title=" Onboarding v2 ", body="# Updated"),
    )

    assert (changed.title, changed.body) == ("Onboarding v2", "# Updated")
    read = documents.read_document(db, reader=colleague, document_id=published.id)
    assert (read.id, read.title, read.body) == (
        published.id,
        "Onboarding v2",
        "# Updated",
    )
    assert read.workspace_id == workspace.id
    assert read.publisher == publisher.email
    assert read.changed_by_administrator is None


def test_publisher_changes_only_what_they_send(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    changed = documents.change_document(
        db,
        editor=publisher,
        document_id=published.id,
        document_in=DocumentUpdate(title="Renamed"),
    )

    assert (changed.title, changed.body) == ("Renamed", published.body)


def test_publisher_deletes_their_document(db: Session) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    documents.delete_document(db, deleter=publisher, document_id=published.id)

    with pytest.raises(documents.DocumentNotFound):
        documents.read_document(db, reader=colleague, document_id=published.id)
    assert documents.list_documents(db, reader=colleague).count == 0


def test_another_employee_in_the_workspace_cannot_change_or_delete_it(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    with pytest.raises(documents.NotPublisher):
        documents.change_document(
            db,
            editor=colleague,
            document_id=published.id,
            document_in=DocumentUpdate(title="Hijacked"),
        )
    with pytest.raises(documents.NotPublisher):
        documents.delete_document(db, deleter=colleague, document_id=published.id)

    read = documents.read_document(db, reader=colleague, document_id=published.id)
    assert read.title == "Onboarding"
    assert read.can_change is False


def test_publisher_removed_from_the_workspace_cannot_change_or_delete_it_until_they_rejoin(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )
    remove_from(db, workspace, publisher)

    with pytest.raises(documents.DocumentNotFound):
        documents.change_document(
            db,
            editor=publisher,
            document_id=published.id,
            document_in=DocumentUpdate(title="Too late"),
        )
    with pytest.raises(documents.DocumentNotFound):
        documents.delete_document(db, deleter=publisher, document_id=published.id)

    db.add(WorkspaceMembership(workspace_id=workspace.id, employee_id=publisher.id))
    db.commit()
    read = documents.read_document(db, reader=publisher, document_id=published.id)
    assert read.title == "Onboarding"
    assert read.can_change is True
    documents.delete_document(db, deleter=publisher, document_id=published.id)


def test_administrator_changes_any_document_and_is_named_beside_the_publisher(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )
    administrator = add_employee(
        db,
        EmployeeCreate(
            email=random_email(),
            password=random_lower_string(),
            full_name="Grace Hopper",
            is_administrator=True,
        ),
    )

    changed = documents.change_document(
        db,
        editor=administrator,
        document_id=published.id,
        document_in=DocumentUpdate(body="# Corrected"),
    )
    assert changed.can_change is True

    read = documents.read_document(db, reader=colleague, document_id=published.id)
    assert read.body == "# Corrected"
    assert read.publisher == publisher.email
    assert read.changed_by_administrator == "Grace Hopper"

    # A later change by the publisher still shows the Administrator's oversight
    documents.change_document(
        db,
        editor=publisher,
        document_id=published.id,
        document_in=DocumentUpdate(title="Onboarding, again"),
    )
    read = documents.read_document(db, reader=colleague, document_id=published.id)
    assert read.changed_by_administrator == "Grace Hopper"


def test_administrator_changing_their_own_document_is_only_its_publisher(
    db: Session,
) -> None:
    workspace = make_workspace(db)
    administrator = first_administrator_in(db, workspace)
    published = documents.publish_document(
        db, publisher=administrator, document_in=markdown(workspace)
    )

    changed = documents.change_document(
        db,
        editor=administrator,
        document_id=published.id,
        document_in=DocumentUpdate(title="Mine"),
    )

    assert changed.changed_by_administrator is None


def test_administrator_deletes_any_document_without_belonging_to_its_workspace(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )
    remove_from(db, workspace, publisher)

    documents.delete_document(
        db, deleter=first_administrator(db), document_id=published.id
    )

    with pytest.raises(documents.DocumentNotFound):
        documents.read_document(
            db, reader=first_administrator(db), document_id=published.id
        )


def test_changing_or_deleting_a_missing_document_is_not_found(db: Session) -> None:
    administrator = first_administrator(db)

    with pytest.raises(documents.DocumentNotFound):
        documents.change_document(
            db,
            editor=administrator,
            document_id=uuid.uuid4(),
            document_in=DocumentUpdate(title="Nothing"),
        )
    with pytest.raises(documents.DocumentNotFound):
        documents.delete_document(db, deleter=administrator, document_id=uuid.uuid4())


def remove_from(db: Session, workspace: Workspace, employee: Employee) -> None:
    db.exec(
        delete(WorkspaceMembership).where(
            col(WorkspaceMembership.workspace_id) == workspace.id,
            col(WorkspaceMembership.employee_id) == employee.id,
        )
    )
    db.commit()


def test_administrator_sending_no_change_is_not_named(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    unchanged = documents.change_document(
        db,
        editor=first_administrator(db),
        document_id=published.id,
        document_in=DocumentUpdate(),
    )

    assert unchanged.changed_by_administrator is None
    assert (unchanged.title, unchanged.body) == (published.title, published.body)


def upload(
    db: Session,
    publisher: Employee,
    workspace: Workspace,
    filename: str = "report.pdf",
    content: bytes = PDF,
    title: str = "Quarterly report",
) -> DocumentPublic:
    return documents.upload_document(
        db,
        publisher=publisher,
        workspace_id=workspace.id,
        title=title,
        filename=filename,
        file=io.BytesIO(content),
    )


def test_uploaded_pdf_opens_for_a_colleague_exactly_as_it_was_uploaded(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)

    uploaded = upload(db, publisher, workspace, filename="Q3 report.pdf")

    read = documents.read_document(db, reader=colleague, document_id=uploaded.id)
    assert read.title == "Quarterly report"
    assert read.body is None
    assert read.original is not None
    assert read.original.filename == "Q3 report.pdf"
    assert read.original.content_type == "application/pdf"
    assert read.original.size == len(PDF)
    original = documents.open_original(db, reader=colleague, document_id=uploaded.id)
    assert original.filename == "Q3 report.pdf"
    assert original.content_type == "application/pdf"
    assert original.content == PDF


def test_uploaded_docx_opens_as_a_word_document(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)

    uploaded = upload(db, publisher, workspace, filename="Handbook.DOCX", content=DOCX)

    original = documents.open_original(db, reader=publisher, document_id=uploaded.id)
    assert original.filename == "Handbook.DOCX"
    assert original.content_type == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert original.content == DOCX


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("notes.doc", LEGACY_DOC),
        # Renamed, so only the content gives it away
        ("notes.docx", LEGACY_DOC),
        ("notes.pdf", b"Just some text"),
        ("budget.docx", XLSX),
        ("macros.docx", DOCM),
        # A real file, but its name claims another format
        ("report.docx", PDF),
        ("report", PDF),
        ("notes.txt", b"Just some text"),
    ],
)
def test_upload_in_any_other_format_is_refused_and_nothing_is_published(
    db: Session, filename: str, content: bytes
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)

    with pytest.raises(documents.UnsupportedFormat):
        upload(db, publisher, workspace, filename=filename, content=content)

    assert documents.list_documents(db, reader=publisher).count == 0


def test_upload_over_the_limit_is_refused_naming_the_limit(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "DOCUMENT_UPLOAD_MAX_BYTES", 8 * 1024)
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)

    with pytest.raises(documents.UploadTooLarge) as refusal:
        upload(db, publisher, workspace, content=PDF + b"\0" * (8 * 1024))

    assert str(refusal.value) == "An upload can be at most 8 KB"
    assert documents.list_documents(db, reader=publisher).count == 0


def test_upload_exactly_at_the_limit_is_published(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "DOCUMENT_UPLOAD_MAX_BYTES", 8 * 1024)
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    content = PDF + b"\0" * (8 * 1024 - len(PDF))

    uploaded = upload(db, publisher, workspace, content=content)

    assert uploaded.original is not None
    assert uploaded.original.size == 8 * 1024


def test_the_limit_is_25_mb_unless_configured() -> None:
    assert (
        Settings.model_fields["DOCUMENT_UPLOAD_MAX_BYTES"].default == 25 * 1024 * 1024
    )


def test_original_opens_only_for_those_who_can_read_the_document(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    outsider = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    uploaded = upload(db, publisher, workspace)

    with pytest.raises(documents.DocumentNotFound):
        documents.open_original(db, reader=outsider, document_id=uploaded.id)
    # An Administrator opens it without belonging to the Workspace
    original = documents.open_original(
        db, reader=first_administrator(db), document_id=uploaded.id
    )
    assert original.content == PDF

    # Removed from the Workspace, the publisher can no longer open it either
    db.exec(
        delete(WorkspaceMembership).where(
            col(WorkspaceMembership.workspace_id) == workspace.id,
            col(WorkspaceMembership.employee_id) == publisher.id,
        )
    )
    db.commit()
    with pytest.raises(documents.DocumentNotFound):
        documents.open_original(db, reader=publisher, document_id=uploaded.id)
    assert documents.open_original(db, reader=colleague, document_id=uploaded.id)


def test_uploading_into_a_workspace_one_does_not_belong_to_is_refused(
    db: Session,
) -> None:
    outsider = create_random_employee(db)
    workspace = make_workspace(db, create_random_employee(db))

    for publisher in (outsider, first_administrator(db)):
        with pytest.raises(documents.NotInWorkspace):
            upload(db, publisher, workspace)


def test_markdown_document_has_no_original_to_open(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    assert published.original is None
    with pytest.raises(documents.DocumentNotFound):
        documents.open_original(db, reader=publisher, document_id=published.id)


def test_missing_document_has_no_original(db: Session) -> None:
    with pytest.raises(documents.DocumentNotFound):
        documents.open_original(
            db, reader=first_administrator(db), document_id=uuid.uuid4()
        )


def test_listing_and_reading_do_not_return_the_uploaded_bytes(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    listed = documents.list_documents(db, reader=publisher)
    read = documents.read_document(db, reader=publisher, document_id=uploaded.id)

    assert [document.id for document in listed.data] == [uploaded.id]
    assert read.body is None
    assert read.original == DocumentOriginal(
        filename="report.pdf",
        content_type="application/pdf",
        size=len(PDF),
    )
    # The bytes come back only when the original is opened
    assert (
        documents.open_original(db, reader=publisher, document_id=uploaded.id).content
        == PDF
    )


def test_an_upload_cannot_be_edited_into_markdown(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    with pytest.raises(documents.NotMarkdown):
        documents.change_document(
            db,
            editor=publisher,
            document_id=uploaded.id,
            document_in=DocumentUpdate(body="# Now Markdown"),
        )

    read = documents.read_document(db, reader=publisher, document_id=uploaded.id)
    assert read.body is None
    assert documents.open_original(db, reader=publisher, document_id=uploaded.id)


def test_deleting_an_upload_deletes_its_original(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    documents.delete_document(db, deleter=publisher, document_id=uploaded.id)

    with pytest.raises(documents.DocumentNotFound):
        documents.open_original(
            db, reader=first_administrator(db), document_id=uploaded.id
        )


def replace(
    db: Session,
    replacer: Employee,
    document_id: uuid.UUID,
    filename: str = "Handbook.docx",
    content: bytes = DOCX,
    title: str | None = None,
) -> DocumentPublic:
    return documents.replace_original(
        db,
        replacer=replacer,
        document_id=document_id,
        filename=filename,
        file=io.BytesIO(content),
        title=title,
    )


def test_publisher_replaces_a_pdf_with_a_docx_and_readers_get_only_the_new_one(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    uploaded = upload(db, publisher, workspace)

    replaced = replace(db, publisher, uploaded.id)

    assert replaced.id == uploaded.id
    assert replaced.title == "Quarterly report"
    assert replaced.workspace_id == workspace.id
    assert replaced.publisher == uploaded.publisher
    assert replaced.created_at == uploaded.created_at
    assert replaced.changed_by_administrator is None
    assert replaced.original == DocumentOriginal(
        filename="Handbook.docx",
        content_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        size=len(DOCX),
    )
    original = documents.open_original(db, reader=colleague, document_id=uploaded.id)
    assert (original.filename, original.content) == ("Handbook.docx", DOCX)
    assert documents.list_documents(db, reader=colleague).count == 1


def test_replacing_an_upload_can_retitle_it_in_the_same_change(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    replaced = replace(db, publisher, uploaded.id, title="Annual report")

    assert replaced.id == uploaded.id
    assert replaced.title == "Annual report"
    assert replaced.workspace_id == workspace.id
    assert replaced.publisher == uploaded.publisher
    assert replaced.original is not None
    assert replaced.original.filename == "Handbook.docx"
    original = documents.open_original(db, reader=publisher, document_id=uploaded.id)
    assert original.content == DOCX


def test_a_refused_replacement_does_not_retitle_the_upload(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    with pytest.raises(documents.UnsupportedFormat):
        replace(
            db,
            publisher,
            uploaded.id,
            filename="notes.doc",
            content=LEGACY_DOC,
            title="Annual report",
        )

    read = documents.read_document(db, reader=publisher, document_id=uploaded.id)
    assert read.title == uploaded.title
    assert read.original == uploaded.original
    original = documents.open_original(db, reader=publisher, document_id=uploaded.id)
    assert original.content == PDF


def test_a_markdown_document_cannot_be_replaced_with_a_file(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    published = documents.publish_document(
        db, publisher=publisher, document_in=markdown(workspace)
    )

    with pytest.raises(documents.NotUpload):
        replace(db, publisher, published.id)

    read = documents.read_document(db, reader=publisher, document_id=published.id)
    assert (read.body, read.original) == (published.body, None)


def test_administrator_replaces_any_upload_and_is_named_beside_the_publisher(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)
    administrator = first_administrator(db)

    replaced = replace(db, administrator, uploaded.id)

    assert replaced.publisher == uploaded.publisher
    assert replaced.changed_by_administrator == (
        administrator.full_name or administrator.email
    )
    assert (
        documents.open_original(db, reader=publisher, document_id=uploaded.id).content
        == DOCX
    )


@pytest.mark.parametrize(
    ("filename", "content", "refusal"),
    [
        ("notes.doc", LEGACY_DOC, documents.UnsupportedFormat),
        ("macros.docx", DOCM, documents.UnsupportedFormat),
        ("report.docx", PDF, documents.UnsupportedFormat),
        ("big.pdf", PDF + b"\0" * (8 * 1024), documents.UploadTooLarge),
    ],
)
def test_a_refused_replacement_leaves_the_existing_upload_untouched(
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    content: bytes,
    refusal: type[Exception],
) -> None:
    monkeypatch.setattr(settings, "DOCUMENT_UPLOAD_MAX_BYTES", 8 * 1024)
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    with pytest.raises(refusal):
        replace(db, publisher, uploaded.id, filename=filename, content=content)

    read = documents.read_document(db, reader=publisher, document_id=uploaded.id)
    assert read.original == uploaded.original
    original = documents.open_original(db, reader=publisher, document_id=uploaded.id)
    assert (original.filename, original.content) == ("report.pdf", PDF)


def test_only_the_publisher_who_can_read_it_or_an_administrator_replaces_an_upload(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    colleague = create_random_employee(db)
    outsider = create_random_employee(db)
    workspace = make_workspace(db, publisher, colleague)
    uploaded = upload(db, publisher, workspace)

    with pytest.raises(documents.NotPublisher):
        replace(db, colleague, uploaded.id)
    with pytest.raises(documents.DocumentNotFound):
        replace(db, outsider, uploaded.id)
    with pytest.raises(documents.DocumentNotFound):
        replace(db, first_administrator(db), uuid.uuid4())

    remove_from(db, workspace, publisher)
    with pytest.raises(documents.DocumentNotFound):
        replace(db, publisher, uploaded.id)
    original = documents.open_original(db, reader=colleague, document_id=uploaded.id)
    assert original.content == PDF

    # Back in the Workspace, it is theirs to replace again
    db.add(WorkspaceMembership(workspace_id=workspace.id, employee_id=publisher.id))
    db.commit()
    replaced = replace(db, publisher, uploaded.id)
    assert replaced.original is not None
    assert replaced.original.filename == "Handbook.docx"


def test_publisher_retitles_an_upload_without_uploading_again(db: Session) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    uploaded = upload(db, publisher, workspace)

    retitled = documents.change_document(
        db,
        editor=publisher,
        document_id=uploaded.id,
        document_in=DocumentUpdate(title="Annual report"),
    )

    assert retitled.title == "Annual report"
    assert retitled.original == uploaded.original
    original = documents.open_original(db, reader=publisher, document_id=uploaded.id)
    assert original.content == PDF
