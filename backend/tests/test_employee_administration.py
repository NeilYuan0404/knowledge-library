"""
Employee administration, tested through its own interface against Postgres.

The HTTP mapping of each refusal is tested in tests/api/test_errors.py.
"""

import time
import uuid
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import text
from sqlmodel import Session, col, select

from app import employees
from app.core.db import engine
from app.core.security import verify_password
from app.models import Employee, EmployeeCreate, EmployeeUpdate, EmployeeUpdateMe
from tests.utils.employee import first_administrator
from tests.utils.utils import random_email, random_lower_string


@pytest.fixture
def session() -> Generator[Session]:
    with Session(engine) as session:
        yield session


def add(session: Session, *, email: str | None = None, **fields: Any) -> Employee:
    return employees.add_employee(
        session,
        sender=first_administrator(session),
        employee_in=EmployeeCreate(
            email=email or random_email(), password=random_lower_string(), **fields
        ),
    )


def change(session: Session, employee: Employee, **fields: Any) -> Employee:
    return employees.change_employee(
        session,
        sender=first_administrator(session),
        employee_id=employee.id,
        change=EmployeeUpdate(**fields),
    )


def test_an_added_employee_is_enabled_and_not_an_administrator(
    session: Session,
) -> None:
    password = random_lower_string()
    employee = employees.add_employee(
        session,
        sender=first_administrator(session),
        employee_in=EmployeeCreate(email=random_email(), password=password),
    )

    assert employee.is_active is True
    assert employee.is_administrator is False
    assert verify_password(password, employee.hashed_password)[0]


def test_an_administrator_can_be_added_directly(session: Session) -> None:
    assert add(session, is_administrator=True).is_administrator is True


def test_an_administrator_can_dismiss_and_disable_another(session: Session) -> None:
    other = add(session, is_administrator=True)

    assert change(session, other, is_administrator=False).is_administrator is False
    assert change(session, other, is_active=False).is_active is False


def test_re_enabling_and_appointing_change_nothing_else(session: Session) -> None:
    employee = add(session, full_name="Ada Lovelace", is_active=False)
    before = employee.model_dump(exclude={"is_active", "is_administrator"})

    employee = change(session, employee, is_active=True, is_administrator=True)

    assert employee.is_active is True
    assert employee.is_administrator is True
    assert employee.model_dump(exclude={"is_active", "is_administrator"}) == before


def test_a_new_password_replaces_the_old_one(session: Session) -> None:
    employee = add(session)
    new_password = random_lower_string()

    employee = change(session, employee, password=new_password)

    assert verify_password(new_password, employee.hashed_password)[0]


def test_changing_an_employee_who_does_not_exist_is_refused(session: Session) -> None:
    with pytest.raises(employees.EmployeeNotFound):
        employees.change_employee(
            session,
            sender=first_administrator(session),
            employee_id=uuid.uuid4(),
            change=EmployeeUpdate(full_name="Nobody"),
        )


@pytest.mark.parametrize(
    ("fields", "refusal"),
    [
        ({"is_administrator": False}, employees.AdministratorCannotDismissThemself),
        ({"is_active": False}, employees.AdministratorCannotDisableThemself),
    ],
    ids=["dismiss", "disable"],
)
def test_an_administrator_cannot_dismiss_or_disable_themself(
    session: Session,
    fields: dict[str, bool],
    refusal: type[employees.EmployeeAdministrationRefused],
) -> None:
    me = first_administrator(session)

    with pytest.raises(refusal):
        change(session, me, **fields)

    session.refresh(me)
    assert me.is_active is True
    assert me.is_administrator is True


def test_an_administrator_may_change_their_own_details(session: Session) -> None:
    me = first_administrator(session)
    name = random_lower_string()

    assert change(session, me, full_name=name).full_name == name


@pytest.mark.parametrize("write", ["add", "change", "change own details"])
def test_an_email_taken_in_any_letter_case_is_refused(
    session: Session, write: str
) -> None:
    unique = random_lower_string()
    add(session, email=f"{unique}.alice@example.com")
    taken = f"{unique}.Alice@Example.COM"

    with pytest.raises(employees.EmailTaken):
        if write == "add":
            add(session, email=taken)
        elif write == "change":
            change(session, add(session), email=taken)
        else:
            employees.change_own_details(
                session,
                employee_id=add(session).id,
                details=EmployeeUpdateMe(email=taken),
            )


def test_keeping_ones_own_email_is_not_taken(session: Session) -> None:
    employee = add(session)

    employee = employees.change_own_details(
        session, employee_id=employee.id, details=EmployeeUpdateMe(email=employee.email)
    )

    assert employee.email


def test_changing_the_details_of_nobody_is_refused(session: Session) -> None:
    with pytest.raises(employees.EmployeeNotFound):
        employees.change_own_details(
            session, employee_id=uuid.uuid4(), details=EmployeeUpdateMe(full_name="x")
        )


def test_the_first_administrator_is_set_up_once_whatever_the_letter_case(
    session: Session,
) -> None:
    email = random_email()

    first = employees.ensure_first_administrator(
        session, email=email.capitalize(), password=random_lower_string()
    )
    again = employees.ensure_first_administrator(
        session, email=email, password=random_lower_string()
    )

    assert first.id == again.id
    assert first.is_administrator is True


def test_a_first_administrator_set_up_concurrently_is_returned_not_refused(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = random_email()
    winner = employees.ensure_first_administrator(
        session, email=email, password=random_lower_string()
    )
    real_lookup = employees.crud.get_employee_by_email
    looks = 0

    def lookup(*, session: Session, email: str) -> Employee | None:
        nonlocal looks
        looks += 1
        if looks == 1:
            return None  # the loser's first look finds nobody, as in a race
        return real_lookup(session=session, email=email)

    monkeypatch.setattr(employees.crud, "get_employee_by_email", lookup)

    loser = employees.ensure_first_administrator(
        session, email=email, password=random_lower_string()
    )

    assert loser.id == winner.id


# Races: one change is in flight, uncommitted, while another is sent.


def wait_for_a_change_to_block(on: str) -> None:
    # A fresh connection each time: within one transaction pg_stat_activity
    # is a snapshot and would never show the change starting to wait.
    for _ in range(100):
        with engine.connect() as observer:
            blocked = observer.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND pid <> pg_backend_pid() "
                    "AND wait_event_type = 'Lock' AND query LIKE :on"
                ),
                {"on": f"%{on}%"},
            ).scalar_one()
        if blocked:
            return
        time.sleep(0.05)
    pytest.fail("The change never waited for the change in flight")


def send_while_in_flight(
    in_flight: Callable[[Session], None],
    blocks_on: str,
    send: Callable[[Session], Employee],
) -> Employee:
    """
    Make the `in_flight` change without committing it, send `send` in its own
    session, commit the change in flight once `send` waits for it, and return
    what `send` returns (or raise what it raises).
    """
    with Session(engine) as holder:
        in_flight(holder)
        holder.flush()

        def sent() -> Employee:
            with Session(engine) as session:
                return send(session)

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(sent)
            wait_for_a_change_to_block(on=blocks_on)
            holder.commit()
            return pending.result()


def setting_false(employee_id: uuid.UUID, field: str) -> Callable[[Session], None]:
    """An in-flight change that locks one Employee's row and sets a flag False."""

    def in_flight(holder: Session) -> None:
        employee = holder.exec(
            select(Employee).where(Employee.id == employee_id).with_for_update()
        ).one()
        setattr(employee, field, False)
        holder.add(employee)

    return in_flight


def leave_only_me_as_active_administrator(session: Session) -> Employee:
    me = first_administrator(session)
    others = session.exec(
        select(Employee).where(
            col(Employee.is_administrator).is_(True),
            col(Employee.is_active).is_(True),
            Employee.id != me.id,
        )
    ).all()
    for other in others:
        change(session, other, is_active=False)
    return me


def active_administrator_ids() -> list[uuid.UUID]:
    with Session(engine) as session:
        return list(
            session.exec(
                select(Employee.id).where(
                    col(Employee.is_administrator).is_(True),
                    col(Employee.is_active).is_(True),
                )
            ).all()
        )


@pytest.mark.parametrize(
    ("field", "refusal"),
    [
        ("is_active", employees.SenderDisabled),
        ("is_administrator", employees.SenderNotAdministrator),
    ],
    ids=["mutual-disable", "mutual-dismiss"],
)
def test_two_changes_cannot_leave_no_active_administrator(
    session: Session,
    field: str,
    refusal: type[employees.EmployeeAdministrationRefused],
) -> None:
    """
    The only two active Administrators disabling (or dismissing) each other at
    the same moment must not leave zero active Administrators. The one whose
    change lands second is already disabled (or dismissed), and is told so.
    """
    me = leave_only_me_as_active_administrator(session)
    other = add(session, is_administrator=True)

    with pytest.raises(refusal):
        send_while_in_flight(
            in_flight=setting_false(other.id, field),
            blocks_on="FOR UPDATE",
            send=lambda s: employees.change_employee(
                s,
                sender=s.get_one(Employee, other.id),
                employee_id=me.id,
                change=EmployeeUpdate.model_validate({field: False}),
            ),
        )

    assert active_administrator_ids() == [me.id]


@pytest.mark.parametrize(
    "action",
    ["disable", "dismiss", "appoint", "re-enable", "change details", "add"],
)
@pytest.mark.parametrize(
    ("in_flight_field", "refusal"),
    [
        ("is_active", employees.SenderDisabled),
        ("is_administrator", employees.SenderNotAdministrator),
    ],
    ids=["sender-disabled", "sender-dismissed"],
)
def test_an_administrator_changed_meanwhile_cannot_finish_any_change(
    session: Session,
    in_flight_field: str,
    refusal: type[employees.EmployeeAdministrationRefused],
    action: str,
) -> None:
    """
    A change sent just before its sender was disabled (session over) or
    dismissed does not go through, whatever it was going to do.
    """
    actor = add(session, is_administrator=True)
    target = add(
        session,
        is_administrator=action == "dismiss",
        is_active=action != "re-enable",
    )
    before = target.model_dump()
    new_email = random_email()
    changes = {
        "disable": EmployeeUpdate(is_active=False),
        "dismiss": EmployeeUpdate(is_administrator=False),
        "appoint": EmployeeUpdate(is_administrator=True),
        "re-enable": EmployeeUpdate(is_active=True),
        "change details": EmployeeUpdate(full_name="Changed"),
    }

    def send(s: Session) -> Employee:
        sender = s.get_one(Employee, actor.id)
        if action == "add":
            return employees.add_employee(
                s,
                sender=sender,
                employee_in=EmployeeCreate(
                    email=new_email, password=random_lower_string()
                ),
            )
        return employees.change_employee(
            s, sender=sender, employee_id=target.id, change=changes[action]
        )

    with pytest.raises(refusal):
        send_while_in_flight(
            in_flight=setting_false(actor.id, in_flight_field),
            blocks_on="FOR UPDATE",
            send=send,
        )

    session.refresh(target)
    assert target.model_dump() == before
    assert (
        session.exec(select(Employee).where(Employee.email == new_email)).first()
        is None
    )


def test_two_employees_added_with_the_same_email_at_once_one_is_refused() -> None:
    email = random_email()

    def in_flight(holder: Session) -> None:
        holder.add(Employee(email=email, hashed_password=random_lower_string()))

    with pytest.raises(employees.EmailTaken):
        send_while_in_flight(
            in_flight=in_flight,
            blocks_on="INSERT INTO employee",
            send=lambda s: employees.add_employee(
                s,
                sender=first_administrator(s),
                employee_in=EmployeeCreate(email=email, password=random_lower_string()),
            ),
        )
