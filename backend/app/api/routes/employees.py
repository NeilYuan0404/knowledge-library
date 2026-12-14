import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, col, func, select

from app import crud
from app.api.deps import (
    CurrentEmployee,
    SessionDep,
    get_current_active_administrator,
)
from app.core.security import get_password_hash, verify_password
from app.models import (
    Employee,
    EmployeeCreate,
    EmployeePublic,
    EmployeesPublic,
    EmployeeUpdate,
    EmployeeUpdateMe,
    Message,
    UpdatePassword,
)

router = APIRouter(prefix="/employees", tags=["employees"])


def _lock_active_administrator_ids(session: Session) -> list[uuid.UUID]:
    """
    Lock every active Administrator row until the transaction ends.

    Two concurrent changes that each count the other Administrator as still
    active would otherwise both pass the last-Administrator check. The locking
    read makes the second change wait, then re-check against the committed state.
    Rows are locked in id order, so two changes never lock them in opposite
    orders and deadlock each other.
    """
    statement = (
        select(Employee.id)
        .where(
            col(Employee.is_administrator).is_(True),
            col(Employee.is_active).is_(True),
        )
        .order_by(col(Employee.id))
        .with_for_update()
    )
    return list(session.exec(statement).all())


def _ensure_email_available(
    session: SessionDep, email: str, exclude_employee_id: uuid.UUID
) -> None:
    existing_employee = crud.get_employee_by_email(session=session, email=email)
    if existing_employee and existing_employee.id != exclude_employee_id:
        raise HTTPException(
            status_code=409, detail="Employee with this email already exists"
        )


@router.get(
    "/",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=EmployeesPublic,
)
def read_employees(session: SessionDep, skip: int = 0, limit: int = 100) -> Any:
    """
    Retrieve Employees.
    """

    count_statement = select(func.count()).select_from(Employee)
    count = session.exec(count_statement).one()

    statement = (
        select(Employee)
        .order_by(col(Employee.created_at).desc())
        .offset(skip)
        .limit(limit)
    )
    employees = session.exec(statement).all()

    employees_public = [
        EmployeePublic.model_validate(employee) for employee in employees
    ]
    return EmployeesPublic(data=employees_public, count=count)


@router.post(
    "/",
    dependencies=[Depends(get_current_active_administrator)],
    response_model=EmployeePublic,
)
def create_employee(*, session: SessionDep, employee_in: EmployeeCreate) -> Any:
    """
    Create new Employee.
    """
    employee = crud.get_employee_by_email(session=session, email=employee_in.email)
    if employee:
        raise HTTPException(
            status_code=400,
            detail="The Employee with this email already exists in the system.",
        )

    employee = crud.create_employee(session=session, employee_create=employee_in)
    return employee


@router.patch("/me", response_model=EmployeePublic)
def update_employee_me(
    *,
    session: SessionDep,
    employee_in: EmployeeUpdateMe,
    current_employee: CurrentEmployee,
) -> Any:
    """
    Update own Employee.
    """

    if employee_in.email:
        _ensure_email_available(
            session=session,
            email=employee_in.email,
            exclude_employee_id=current_employee.id,
        )
    employee_data = employee_in.model_dump(exclude_unset=True)
    current_employee.sqlmodel_update(employee_data)
    session.add(current_employee)
    session.commit()
    session.refresh(current_employee)
    return current_employee


@router.patch("/me/password", response_model=Message)
def update_password_me(
    *, session: SessionDep, body: UpdatePassword, current_employee: CurrentEmployee
) -> Any:
    """
    Update own password.
    """
    verified, _ = verify_password(
        body.current_password, current_employee.hashed_password
    )
    if not verified:
        raise HTTPException(status_code=400, detail="Incorrect password")
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=400, detail="New password cannot be the same as the current one"
        )
    hashed_password = get_password_hash(body.new_password)
    current_employee.hashed_password = hashed_password
    session.add(current_employee)
    session.commit()
    return Message(message="Password updated successfully")


@router.get("/me", response_model=EmployeePublic)
def read_employee_me(current_employee: CurrentEmployee) -> Any:
    """
    Get current Employee.
    """
    return current_employee


@router.get("/{employee_id}", response_model=EmployeePublic)
def read_employee_by_id(
    employee_id: uuid.UUID, session: SessionDep, current_employee: CurrentEmployee
) -> Any:
    """
    Get a specific Employee by id.
    """
    employee = session.get(Employee, employee_id)
    if employee == current_employee:
        return employee
    if not current_employee.is_administrator:
        raise HTTPException(
            status_code=403,
            detail="The Employee doesn't have enough privileges",
        )
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    return employee


@router.patch(
    "/{employee_id}",
    response_model=EmployeePublic,
)
def update_employee(
    *,
    session: SessionDep,
    employee_id: uuid.UUID,
    employee_in: EmployeeUpdate,
    current_employee: Annotated[Employee, Depends(get_current_active_administrator)],
) -> Any:
    """
    Update an Employee.
    """

    db_employee = session.get(Employee, employee_id)
    if not db_employee:
        raise HTTPException(
            status_code=404,
            detail="The Employee with this id does not exist in the system",
        )
    if db_employee.id == current_employee.id:
        if employee_in.is_administrator is False:
            raise HTTPException(
                status_code=400,
                detail="An Administrator cannot dismiss themself",
            )
        if employee_in.is_active is False:
            raise HTTPException(
                status_code=400,
                detail="An Administrator cannot disable themself",
            )
    if employee_in.is_administrator is False or employee_in.is_active is False:
        active_administrator_ids = _lock_active_administrator_ids(session)
        # The sender may have been disabled or dismissed by a change that
        # committed while this request waited for the lock. Answer as the
        # next request would: a disabled sender's session is over (401), a
        # dismissed one is merely no longer an Administrator (403). This
        # comes before the last-Administrator check, so a sender who lost a
        # mutual race is told they are out rather than told about the
        # survivor.
        if current_employee.id not in active_administrator_ids:
            session.refresh(current_employee)
            if not current_employee.is_active:
                raise HTTPException(status_code=401, detail="Inactive Employee")
            raise HTTPException(
                status_code=403,
                detail="The Employee doesn't have enough privileges",
            )
        if (
            employee_id in active_administrator_ids
            and len(active_administrator_ids) <= 1
        ):
            raise HTTPException(
                status_code=400,
                detail="The last Administrator cannot be dismissed or disabled",
            )
    if employee_in.email:
        _ensure_email_available(
            session=session,
            email=employee_in.email,
            exclude_employee_id=employee_id,
        )

    db_employee = crud.update_employee(
        session=session, db_employee=db_employee, employee_in=employee_in
    )
    return db_employee
