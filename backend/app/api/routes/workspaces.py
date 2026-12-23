import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query

from app import workspaces
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_administrator,
)
from app.models import (
    Message,
    UsersPublic,
    WorkspaceCreate,
    WorkspacePublic,
    WorkspacesPublic,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post(
    "/",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=WorkspacePublic,
)
def create_workspace(*, session: SessionDep, workspace_in: WorkspaceCreate) -> Any:
    """
    Create a Workspace.
    """
    return workspaces.create_workspace(session, workspace_in=workspace_in)


@router.get(
    "/",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=WorkspacesPublic,
)
def read_workspaces(
    session: SessionDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List every Workspace, newest first.
    """
    return workspaces.list_workspaces(session, skip=skip, limit=limit)


@router.get("/mine", response_model=WorkspacesPublic)
def read_my_workspaces(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the Workspaces the current User belongs to.
    """
    return workspaces.list_mine(session, user=current_user, skip=skip, limit=limit)


@router.get("/{workspace_id}", response_model=WorkspacePublic)
def read_workspace(
    session: SessionDep, workspace_id: uuid.UUID, current_user: CurrentUser
) -> Any:
    """
    Get a Workspace the current User belongs to, or any as an Administrator.
    """
    return workspaces.read_workspace(
        session, reader=current_user, workspace_id=workspace_id
    )


@router.patch(
    "/{workspace_id}",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=WorkspacePublic,
)
def rename_workspace(
    *, session: SessionDep, workspace_id: uuid.UUID, workspace_in: WorkspaceUpdate
) -> Any:
    """
    Rename a Workspace.
    """
    return workspaces.rename_workspace(
        session, workspace_id=workspace_id, change=workspace_in
    )


@router.delete(
    "/{workspace_id}",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=Message,
)
def delete_workspace(session: SessionDep, workspace_id: uuid.UUID) -> Any:
    """
    Delete a Workspace, which ends every membership in it. A Workspace that
    still contains a Document cannot be deleted.
    """
    workspaces.delete_workspace(session, workspace_id=workspace_id)
    return Message(message="Workspace deleted successfully")


@router.get(
    "/{workspace_id}/users",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=UsersPublic,
)
def read_workspace_users(
    session: SessionDep,
    workspace_id: uuid.UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the Users who belong to a Workspace.
    """
    return workspaces.list_users(
        session, workspace_id=workspace_id, skip=skip, limit=limit
    )


@router.put(
    "/{workspace_id}/users/{user_id}",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=Message,
)
def add_user_to_workspace(
    session: SessionDep, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> Any:
    """
    Add a User to a Workspace. Adding them again changes nothing.
    """
    workspaces.add_user(session, workspace_id=workspace_id, user_id=user_id)
    return Message(message="User added to the Workspace")


@router.delete(
    "/{workspace_id}/users/{user_id}",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=Message,
)
def remove_user_from_workspace(
    session: SessionDep, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> Any:
    """
    Remove a User from a Workspace. Removing one not in it changes nothing.
    """
    workspaces.remove_user(session, workspace_id=workspace_id, user_id=user_id)
    return Message(message="User removed from the Workspace")
