import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, func, select

from app import employees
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
        .order_by(col(Employee.created_at).desc(), col(Employee.id))
        .offset(skip)
        .limit(limit)
    )
    rows = session.exec(statement).all()

    employees_public = [EmployeePublic.model_validate(employee) for employee in rows]
    return EmployeesPublic(data=employees_public, count=count)


@router.post("/", response_model=EmployeePublic)
def create_employee(
    *,
    session: SessionDep,
    employee_in: EmployeeCreate,
    current_employee: Annotated[Employee, Depends(get_current_active_administrator)],
) -> Any:
    """
    Create new Employee.
    """
    return employees.add_employee(
        session, sender=current_employee, employee_in=employee_in
    )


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
    return employees.change_own_details(
        session, employee_id=current_employee.id, details=employee_in
    )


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
    return employees.change_employee(
        session, sender=current_employee, employee_id=employee_id, change=employee_in
    )
