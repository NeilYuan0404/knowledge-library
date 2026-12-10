import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, func, select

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
        existing_employee = crud.get_employee_by_email(
            session=session, email=employee_in.email
        )
        if existing_employee and existing_employee.id != current_employee.id:
            raise HTTPException(
                status_code=409, detail="Employee with this email already exists"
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
    dependencies=[Depends(get_current_active_administrator)],
    response_model=EmployeePublic,
)
def update_employee(
    *,
    session: SessionDep,
    employee_id: uuid.UUID,
    employee_in: EmployeeUpdate,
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
    if employee_in.email:
        existing_employee = crud.get_employee_by_email(
            session=session, email=employee_in.email
        )
        if existing_employee and existing_employee.id != employee_id:
            raise HTTPException(
                status_code=409, detail="Employee with this email already exists"
            )

    db_employee = crud.update_employee(
        session=session, db_employee=db_employee, employee_in=employee_in
    )
    return db_employee
