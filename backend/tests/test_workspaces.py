"""
Workspaces and who belongs to them, tested through `app.workspaces` against
Postgres.

The HTTP mapping of each refusal is tested in tests/api/test_errors.py.
"""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlmodel import Session

from app import documents, workspaces
from app.core.db import engine
from app.models import DocumentCreate, User, Workspace, WorkspaceCreate, WorkspaceUpdate
from tests.utils.user import create_random_user, first_administrator
from tests.utils.utils import random_lower_string


def new_workspace(db: Session, *users: User) -> Workspace:
    workspace = workspaces.create_workspace(
        db, workspace_in=WorkspaceCreate(name=f"Workspace {random_lower_string()}")
    )
    for user in users:
        workspaces.add_user(db, workspace_id=workspace.id, user_id=user.id)
    return workspace


def user_ids_in(db: Session, workspace: Workspace) -> set[uuid.UUID]:
    found = workspaces.list_users(db, workspace_id=workspace.id, skip=0, limit=100)
    return {user.id for user in found.data}


def mine(db: Session, user: User) -> set[uuid.UUID]:
    return {w.id for w in workspaces.list_mine(db, user=user, skip=0, limit=100).data}


def test_a_name_in_use_is_refused_whatever_its_case(db: Session) -> None:
    taken = new_workspace(db)

    with pytest.raises(workspaces.NameTaken):
        workspaces.create_workspace(
            db, workspace_in=WorkspaceCreate(name=taken.name.upper())
        )


def test_renaming_to_its_own_name_in_another_case_is_allowed(db: Session) -> None:
    workspace = new_workspace(db)

    renamed = workspaces.rename_workspace(
        db,
        workspace_id=workspace.id,
        change=WorkspaceUpdate(name=workspace.name.upper()),
    )

    assert renamed.name == workspace.name.upper()


def test_renaming_to_a_name_in_use_is_refused(db: Session) -> None:
    taken = new_workspace(db)
    workspace = new_workspace(db)

    with pytest.raises(workspaces.NameTaken):
        workspaces.rename_workspace(
            db, workspace_id=workspace.id, change=WorkspaceUpdate(name=taken.name)
        )


def test_a_missing_workspace_is_not_found_by_any_change(db: Session) -> None:
    missing = uuid.uuid4()
    user = create_random_user(db)

    for change in (
        lambda: workspaces.rename_workspace(
            db, workspace_id=missing, change=WorkspaceUpdate(name="Anything")
        ),
        lambda: workspaces.delete_workspace(db, workspace_id=missing),
        lambda: workspaces.add_user(db, workspace_id=missing, user_id=user.id),
        lambda: workspaces.remove_user(db, workspace_id=missing, user_id=user.id),
        lambda: workspaces.list_users(db, workspace_id=missing, skip=0, limit=100),
    ):
        with pytest.raises(workspaces.WorkspaceNotFound):
            change()


def test_adding_a_missing_user_is_not_found(db: Session) -> None:
    workspace = new_workspace(db)

    with pytest.raises(workspaces.UserNotFound):
        workspaces.add_user(db, workspace_id=workspace.id, user_id=uuid.uuid4())


def test_adding_a_user_twice_keeps_one_membership(db: Session) -> None:
    user = create_random_user(db)
    workspace = new_workspace(db, user)

    workspaces.add_user(db, workspace_id=workspace.id, user_id=user.id)

    found = workspaces.list_users(db, workspace_id=workspace.id, skip=0, limit=100)
    assert [u.id for u in found.data] == [user.id]
    assert found.count == 1


def test_removing_a_user_ends_only_that_membership(db: Session) -> None:
    user = create_random_user(db)
    colleague = create_random_user(db)
    kept = new_workspace(db, user)
    left = new_workspace(db, user, colleague)

    workspaces.remove_user(db, workspace_id=left.id, user_id=user.id)
    # Removing someone who is not in it changes nothing
    workspaces.remove_user(db, workspace_id=left.id, user_id=user.id)

    assert user_ids_in(db, left) == {colleague.id}
    assert mine(db, user) == {kept.id}


def test_a_user_reads_only_the_workspaces_they_belong_to(db: Session) -> None:
    user = create_random_user(db)
    theirs = new_workspace(db, user)
    other = new_workspace(db)

    assert workspaces.read_workspace(db, reader=user, workspace_id=theirs.id)
    # Exactly as if it did not exist
    with pytest.raises(workspaces.WorkspaceNotFound):
        workspaces.read_workspace(db, reader=user, workspace_id=other.id)
    assert mine(db, user) == {theirs.id}


def test_an_administrator_reads_any_workspace(db: Session) -> None:
    other = new_workspace(db)

    read = workspaces.read_workspace(
        db, reader=first_administrator(db), workspace_id=other.id
    )

    assert read.id == other.id


def test_deleting_a_workspace_ends_its_memberships(db: Session) -> None:
    user = create_random_user(db)
    workspace = new_workspace(db, user)

    workspaces.delete_workspace(db, workspace_id=workspace.id)

    assert mine(db, user) == set()
    with pytest.raises(workspaces.WorkspaceNotFound):
        workspaces.read_workspace(
            db, reader=first_administrator(db), workspace_id=workspace.id
        )


def test_a_workspace_that_contains_a_document_cannot_be_deleted(db: Session) -> None:
    publisher = create_random_user(db)
    workspace = new_workspace(db, publisher)
    documents.publish_document(
        db,
        publisher=publisher,
        document_in=DocumentCreate(
            workspace_id=workspace.id, title="Plans", body="# Plans"
        ),
    )

    with pytest.raises(workspaces.ContainsDocuments):
        workspaces.delete_workspace(db, workspace_id=workspace.id)

    assert user_ids_in(db, workspace) == {publisher.id}


def test_belongs_answers_for_one_user_and_workspace(db: Session) -> None:
    user = create_random_user(db)
    workspace = new_workspace(db, user)
    other = new_workspace(db)

    assert workspaces.belongs(db, user=user, workspace_id=workspace.id)
    assert not workspaces.belongs(db, user=user, workspace_id=other.id)


def test_a_held_membership_makes_its_removal_wait(db: Session) -> None:
    user = create_random_user(db)
    workspace = new_workspace(db, user)

    with Session(engine) as holder, ThreadPoolExecutor(1) as pool:
        assert workspaces.belongs(
            holder, user=user, workspace_id=workspace.id, hold=True
        )

        def remove() -> float:
            with Session(engine) as remover:
                workspaces.remove_user(
                    remover, workspace_id=workspace.id, user_id=user.id
                )
            return time.monotonic()

        removal = pool.submit(remove)
        time.sleep(0.5)
        assert not removal.done()
        released = time.monotonic()
        holder.commit()
        assert removal.result(timeout=5) >= released

    assert not workspaces.belongs(db, user=user, workspace_id=workspace.id)
