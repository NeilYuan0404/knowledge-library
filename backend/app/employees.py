"""
Employee administration: every change to an Employee except their password
and sign-in.

Each entry point owns its transaction, from the Administrator lock to the
commit, and refuses a change by raising an `EmployeeAdministrationRefused`.
Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import uuid

from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app import crud
from app.core.security import get_password_hash
from app.models import (
    EMPLOYEE_EMAIL_INDEX,
    Employee,
    EmployeeCreate,
    EmployeeUpdate,
    EmployeeUpdateMe,
)


class EmployeeAdministrationRefused(Exception):
    """A change to an Employee that the rules do not allow."""


class EmployeeNotFound(EmployeeAdministrationRefused):
    pass


class AdministratorCannotDismissThemself(EmployeeAdministrationRefused):
    pass


class AdministratorCannotDisableThemself(EmployeeAdministrationRefused):
    pass


class LastAdministrator(EmployeeAdministrationRefused):
    """The change would leave no active Administrator."""


class SenderDisabled(EmployeeAdministrationRefused):
    """The sender was disabled while the change waited: their session is over."""


class SenderNotAdministrator(EmployeeAdministrationRefused):
    """The sender was dismissed while the change waited."""


class EmailTaken(EmployeeAdministrationRefused):
    pass


def add_employee(
    session: Session, *, sender: Employee, employee_in: EmployeeCreate
) -> Employee:
    """An Administrator adds an Employee, possibly already an Administrator."""
    _lock_and_recheck_sender(session, sender)
    return _commit(session, _new_employee(employee_in))


def change_employee(
    session: Session,
    *,
    sender: Employee,
    employee_id: uuid.UUID,
    change: EmployeeUpdate,
) -> Employee:
    """
    An Administrator changes an Employee: their details, password, or whether
    they are enabled and an Administrator. Several of these may change at once.
    """
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise EmployeeNotFound
    dismisses = change.is_administrator is False
    disables = change.is_active is False
    if employee.id == sender.id:
        if dismisses:
            raise AdministratorCannotDismissThemself
        if disables:
            raise AdministratorCannotDisableThemself
    active_administrator_ids = _lock_and_recheck_sender(session, sender)
    if (
        (dismisses or disables)
        and employee.id in active_administrator_ids
        and len(active_administrator_ids) <= 1
    ):
        raise LastAdministrator

    data = change.model_dump(exclude_unset=True)
    password = data.pop("password", None)
    extra = {"hashed_password": get_password_hash(password)} if password else {}
    employee.sqlmodel_update(data, update=extra)
    return _commit(session, employee)


def change_own_details(
    session: Session, *, employee_id: uuid.UUID, details: EmployeeUpdateMe
) -> Employee:
    """Any Employee changes their own name or email."""
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise EmployeeNotFound
    employee.sqlmodel_update(details.model_dump(exclude_unset=True))
    return _commit(session, employee)


def ensure_first_administrator(
    session: Session, *, email: str, password: str
) -> Employee:
    """
    Set up the Organization's first Administrator, unless an Employee with
    this email already exists. Nobody is signed in yet, so nobody is the sender.

    Several processes may start at once and all find nobody; the one that loses
    the unique index finds the winner's Employee instead of failing.
    """
    existing = crud.get_employee_by_email(session=session, email=email)
    if existing:
        return existing
    employee_in = EmployeeCreate(email=email, password=password, is_administrator=True)
    try:
        return _commit(session, _new_employee(employee_in))
    except EmailTaken:
        winner = crud.get_employee_by_email(session=session, email=email)
        if winner is None:
            raise
        return winner


def _new_employee(employee_in: EmployeeCreate) -> Employee:
    return Employee.model_validate(
        employee_in,
        update={"hashed_password": get_password_hash(employee_in.password)},
    )


def _lock_and_recheck_sender(session: Session, sender: Employee) -> list[uuid.UUID]:
    """
    Lock every active Administrator row until the transaction ends, then make
    sure the sender is still one of them.

    Two concurrent changes that each count the other Administrator as still
    active would otherwise both pass the last-Administrator check; and a change
    sent just before its sender was disabled or dismissed would otherwise go
    through. The locking read makes a change wait for any other in flight, then
    decide against the committed state. Rows are locked in id order, so two
    changes never lock them in opposite orders and deadlock each other.

    A sender who is no longer active is told so before anything else, so the
    loser of a mutual race hears that they are out rather than about the
    survivor.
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
    active_administrator_ids = list(session.exec(statement).all())
    if sender.id not in active_administrator_ids:
        session.refresh(sender)
        if not sender.is_active:
            raise SenderDisabled
        raise SenderNotAdministrator
    return active_administrator_ids


def _commit(session: Session, employee: Employee) -> Employee:
    """
    Commit a new or changed Employee, ending the transaction and so releasing
    the Administrator lock. The database's unique index decides whether the
    email is in use, so two changes choosing the same email cannot both succeed.
    """
    session.add(employee)
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        if (
            isinstance(e.orig, UniqueViolation)
            and e.orig.diag.constraint_name == EMPLOYEE_EMAIL_INDEX
        ):
            raise EmailTaken from e
        raise
    session.refresh(employee)
    return employee
