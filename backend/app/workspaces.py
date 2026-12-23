"""
Workspaces: creating, renaming, and deleting them, who belongs to each, and
which of them a User sees.

No two Workspaces share a name, whatever its case. A Workspace that still
contains a Document cannot be deleted; deleting one ends every membership in
it. A User sees the Workspaces they belong to; an Administrator sees every
one (ADR 0002). A Workspace a User cannot see is reported exactly as one that
does not exist.

Whether a User belongs to a Workspace is answered here for every other
module. `belongs(..., hold=True)` keeps the membership until the caller's
commit, so a removal waits for it: nobody publishes into, or changes a
Document of, a Workspace they were removed from in the meantime.

Only an Administrator changes a Workspace or its memberships; the caller
checks that before calling. Each change owns its transaction and refuses by
raising a `WorkspaceRefused`. Nothing here knows about HTTP;
`app.api.errors` maps the refusals.
"""

import uuid

from psycopg.errors import ForeignKeyViolation, RestrictViolation, UniqueViolation
from sqlalchemy import Select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select

from app.models import (
    DOCUMENT_WORKSPACE_FK,
    WORKSPACE_NAME_INDEX,
    User,
    UserPublic,
    UsersPublic,
    Workspace,
    WorkspaceCreate,
    WorkspaceMembership,
    WorkspacePublic,
    WorkspacesPublic,
    WorkspaceUpdate,
)


class WorkspaceRefused(Exception):
    """A change to, or read of, a Workspace that the rules do not allow."""


class WorkspaceNotFound(WorkspaceRefused):
    """Missing, or one the reader does not belong to."""


class UserNotFound(WorkspaceRefused):
    pass


class NameTaken(WorkspaceRefused):
    pass


class ContainsDocuments(WorkspaceRefused):
    pass


def create_workspace(session: Session, *, workspace_in: WorkspaceCreate) -> Workspace:
    return _commit(session, Workspace.model_validate(workspace_in))


def rename_workspace(
    session: Session, *, workspace_id: uuid.UUID, change: WorkspaceUpdate
) -> Workspace:
    workspace = _get(session, workspace_id)
    workspace.name = change.name
    return _commit(session, workspace)


def delete_workspace(session: Session, *, workspace_id: uuid.UUID) -> None:
    # Memberships go with it through the database's ON DELETE CASCADE, while
    # its Documents' ON DELETE RESTRICT refuses, even for a Document published
    # while this runs.
    try:
        result = session.exec(
            delete(Workspace).where(col(Workspace.id) == workspace_id)
        )
    except IntegrityError as e:
        session.rollback()
        if (
            isinstance(e.orig, RestrictViolation)
            and e.orig.diag.constraint_name == DOCUMENT_WORKSPACE_FK
        ):
            raise ContainsDocuments from e
        raise
    if result.rowcount == 0:
        session.rollback()
        raise WorkspaceNotFound
    session.commit()


def read_workspace(
    session: Session, *, reader: User, workspace_id: uuid.UUID
) -> Workspace:
    """A Workspace the reader belongs to, or any for an Administrator."""
    if reader.is_administrator:
        return _get(session, workspace_id)
    # Membership is part of the query, so a Workspace the User does not
    # belong to looks the same as one that does not exist.
    workspace = session.exec(
        select(Workspace)
        .join(WorkspaceMembership)
        .where(
            col(Workspace.id) == workspace_id,
            col(WorkspaceMembership.user_id) == reader.id,
        )
    ).first()
    if workspace is None:
        raise WorkspaceNotFound
    return workspace


def list_workspaces(session: Session, *, skip: int, limit: int) -> WorkspacesPublic:
    """Every Workspace, newest first, as an Administrator sees them."""
    count = session.exec(select(func.count()).select_from(Workspace)).one()
    found = session.exec(
        select(Workspace)
        .order_by(col(Workspace.created_at).desc(), col(Workspace.id))
        .offset(skip)
        .limit(limit)
    ).all()
    return WorkspacesPublic(
        data=[WorkspacePublic.model_validate(w) for w in found], count=count
    )


def list_mine(
    session: Session, *, user: User, skip: int, limit: int
) -> WorkspacesPublic:
    """The Workspaces the User belongs to, by name, Administrator or not."""
    theirs = col(WorkspaceMembership.user_id) == user.id
    count = session.exec(
        select(func.count()).select_from(WorkspaceMembership).where(theirs)
    ).one()
    found = session.exec(
        select(Workspace)
        .join(WorkspaceMembership)
        .where(theirs)
        .order_by(col(Workspace.name))
        .offset(skip)
        .limit(limit)
    ).all()
    return WorkspacesPublic(
        data=[WorkspacePublic.model_validate(w) for w in found], count=count
    )


def list_users(
    session: Session, *, workspace_id: uuid.UUID, skip: int, limit: int
) -> UsersPublic:
    """The Users who belong to a Workspace, by email."""
    _get(session, workspace_id)
    in_workspace = col(WorkspaceMembership.workspace_id) == workspace_id
    count = session.exec(
        select(func.count()).select_from(WorkspaceMembership).where(in_workspace)
    ).one()
    found = session.exec(
        select(User)
        .join(WorkspaceMembership)
        .where(in_workspace)
        .order_by(col(User.email))
        .offset(skip)
        .limit(limit)
    ).all()
    return UsersPublic(data=[UserPublic.model_validate(u) for u in found], count=count)


def add_user(session: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Add a User to a Workspace. Adding them again changes nothing."""
    _get(session, workspace_id)
    _get_user(session, user_id)
    statement = (
        insert(WorkspaceMembership)
        .values(workspace_id=workspace_id, user_id=user_id)
        .on_conflict_do_nothing()
    )
    try:
        session.exec(statement)
        session.commit()
    except IntegrityError as e:
        # The Workspace or the User was deleted after it was looked up
        session.rollback()
        if not isinstance(e.orig, ForeignKeyViolation):
            raise
        _get(session, workspace_id)
        _get_user(session, user_id)
        raise


def remove_user(
    session: Session, *, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """
    Remove a User from a Workspace. Removing one not in it changes nothing.
    It waits for any change that holds the membership (see `belongs`).
    """
    _get(session, workspace_id)
    session.exec(
        delete(WorkspaceMembership).where(
            col(WorkspaceMembership.workspace_id) == workspace_id,
            col(WorkspaceMembership.user_id) == user_id,
        )
    )
    session.commit()


def belongs(
    session: Session, *, user: User, workspace_id: uuid.UUID, hold: bool = False
) -> bool:
    """
    Whether the User belongs to the Workspace, Administrator or not. With
    `hold`, a membership found is kept until the caller's transaction ends,
    and a removal of it waits until then.
    """
    statement = select(WorkspaceMembership).where(
        col(WorkspaceMembership.workspace_id) == workspace_id,
        col(WorkspaceMembership.user_id) == user.id,
    )
    if hold:
        statement = statement.with_for_update(read=True)
    return session.exec(statement).first() is not None


def ids_of_workspaces_of(user: User) -> Select[tuple[uuid.UUID]]:
    """
    The ids of the Workspaces the User belongs to, as a subquery for another
    module's WHERE clause.
    """
    return select(WorkspaceMembership.workspace_id).where(
        col(WorkspaceMembership.user_id) == user.id
    )


def _get(session: Session, workspace_id: uuid.UUID) -> Workspace:
    workspace = session.get(Workspace, workspace_id)
    if workspace is None:
        raise WorkspaceNotFound
    return workspace


def _get_user(session: Session, user_id: uuid.UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFound
    return user


def _commit(session: Session, workspace: Workspace) -> Workspace:
    """
    Commit a new or renamed Workspace. The database's unique index decides
    whether the name is in use, so two Administrators choosing the same name
    at once cannot both succeed.
    """
    session.add(workspace)
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        if (
            isinstance(e.orig, UniqueViolation)
            and e.orig.diag.constraint_name == WORKSPACE_NAME_INDEX
        ):
            raise NameTaken from e
        raise
    session.refresh(workspace)
    return workspace
