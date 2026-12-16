import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg.errors import ForeignKeyViolation, RestrictViolation, UniqueViolation
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select

from app.api.deps import (
    CurrentEmployee,
    SessionDep,
    get_current_active_administrator,
)
from app.models import (
    DOCUMENT_WORKSPACE_FK,
    WORKSPACE_NAME_INDEX,
    Employee,
    EmployeePublic,
    EmployeesPublic,
    Message,
    Workspace,
    WorkspaceCreate,
    WorkspaceMembership,
    WorkspacePublic,
    WorkspacesPublic,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _get_workspace(session: Session, workspace_id: uuid.UUID) -> Workspace:
    workspace = session.get(Workspace, workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace


def _get_employee(session: Session, employee_id: uuid.UUID) -> Employee:
    employee = session.get(Employee, employee_id)
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


def _save_workspace(session: Session, workspace: Workspace) -> Workspace:
    """
    Commit a new or renamed Workspace.

    The database's unique index decides whether the name is in use, so two
    Administrators choosing the same name at once cannot both succeed.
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
            raise HTTPException(
                status_code=409, detail="A Workspace with this name already exists"
            )
        raise
    session.refresh(workspace)
    return workspace


@router.post(
    "/",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=WorkspacePublic,
)
def create_workspace(*, session: SessionDep, workspace_in: WorkspaceCreate) -> Any:
    """
    Create a Workspace.
    """
    return _save_workspace(session, Workspace.model_validate(workspace_in))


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
    count = session.exec(select(func.count()).select_from(Workspace)).one()
    workspaces = session.exec(
        select(Workspace)
        .order_by(col(Workspace.created_at).desc(), col(Workspace.id))
        .offset(skip)
        .limit(limit)
    ).all()
    return WorkspacesPublic(
        data=[WorkspacePublic.model_validate(workspace) for workspace in workspaces],
        count=count,
    )


@router.get("/mine", response_model=WorkspacesPublic)
def read_my_workspaces(
    session: SessionDep,
    current_employee: CurrentEmployee,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the Workspaces the current Employee belongs to.
    """
    mine = col(WorkspaceMembership.employee_id) == current_employee.id
    count = session.exec(
        select(func.count()).select_from(WorkspaceMembership).where(mine)
    ).one()
    workspaces = session.exec(
        select(Workspace)
        .join(WorkspaceMembership)
        .where(mine)
        .order_by(col(Workspace.name))
        .offset(skip)
        .limit(limit)
    ).all()
    return WorkspacesPublic(
        data=[WorkspacePublic.model_validate(workspace) for workspace in workspaces],
        count=count,
    )


@router.get("/{workspace_id}", response_model=WorkspacePublic)
def read_workspace(
    session: SessionDep, workspace_id: uuid.UUID, current_employee: CurrentEmployee
) -> Any:
    """
    Get a Workspace the current Employee belongs to, or any as an Administrator.
    """
    if current_employee.is_administrator:
        return _get_workspace(session, workspace_id)
    # Membership is part of the query, so a Workspace the Employee does not
    # belong to looks the same as one that does not exist.
    workspace = session.exec(
        select(Workspace)
        .join(WorkspaceMembership)
        .where(
            col(Workspace.id) == workspace_id,
            col(WorkspaceMembership.employee_id) == current_employee.id,
        )
    ).first()
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return workspace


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
    workspace = _get_workspace(session, workspace_id)
    workspace.name = workspace_in.name
    return _save_workspace(session, workspace)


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
            raise HTTPException(
                status_code=409,
                detail="This Workspace contains Documents, so it cannot be deleted",
            )
        raise
    if result.rowcount == 0:
        session.rollback()
        raise HTTPException(status_code=404, detail="Workspace not found")
    session.commit()
    return Message(message="Workspace deleted successfully")


@router.get(
    "/{workspace_id}/employees",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=EmployeesPublic,
)
def read_workspace_employees(
    session: SessionDep,
    workspace_id: uuid.UUID,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the Employees who belong to a Workspace.
    """
    _get_workspace(session, workspace_id)
    in_workspace = col(WorkspaceMembership.workspace_id) == workspace_id
    count = session.exec(
        select(func.count()).select_from(WorkspaceMembership).where(in_workspace)
    ).one()
    employees = session.exec(
        select(Employee)
        .join(WorkspaceMembership)
        .where(in_workspace)
        .order_by(col(Employee.email))
        .offset(skip)
        .limit(limit)
    ).all()
    return EmployeesPublic(
        data=[EmployeePublic.model_validate(employee) for employee in employees],
        count=count,
    )


@router.put(
    "/{workspace_id}/employees/{employee_id}",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=Message,
)
def add_employee_to_workspace(
    session: SessionDep, workspace_id: uuid.UUID, employee_id: uuid.UUID
) -> Any:
    """
    Add an Employee to a Workspace. Adding them again changes nothing.
    """
    _get_workspace(session, workspace_id)
    _get_employee(session, employee_id)
    statement = (
        insert(WorkspaceMembership)
        .values(workspace_id=workspace_id, employee_id=employee_id)
        .on_conflict_do_nothing()
    )
    try:
        session.exec(statement)
        session.commit()
    except IntegrityError as e:
        # The Workspace or the Employee was deleted after it was looked up
        session.rollback()
        if not isinstance(e.orig, ForeignKeyViolation):
            raise
        _get_workspace(session, workspace_id)
        _get_employee(session, employee_id)
        raise
    return Message(message="Employee added to the Workspace")


@router.delete(
    "/{workspace_id}/employees/{employee_id}",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=Message,
)
def remove_employee_from_workspace(
    session: SessionDep, workspace_id: uuid.UUID, employee_id: uuid.UUID
) -> Any:
    """
    Remove an Employee from a Workspace. Removing one not in it changes nothing.
    """
    _get_workspace(session, workspace_id)
    session.exec(
        delete(WorkspaceMembership).where(
            col(WorkspaceMembership.workspace_id) == workspace_id,
            col(WorkspaceMembership.employee_id) == employee_id,
        )
    )
    session.commit()
    return Message(message="Employee removed from the Workspace")
