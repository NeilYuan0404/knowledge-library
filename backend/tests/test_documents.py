"""
Publishing and reading Documents, through `app.documents` against Postgres.
"""

import pytest
from sqlmodel import Session, col, delete

from app import documents
from app.models import (
    DocumentCreate,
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
