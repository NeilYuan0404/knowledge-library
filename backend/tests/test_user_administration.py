"""
User administration, tested through its own interface against Postgres.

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

from app import users
from app.core.db import engine
from app.core.security import verify_password
from app.models import User, UserCreate, UserUpdate, UserUpdateMe
from tests.utils.user import first_administrator
from tests.utils.utils import random_email, random_lower_string


@pytest.fixture
def session() -> Generator[Session]:
    with Session(engine) as session:
        yield session


def add(session: Session, *, email: str | None = None, **fields: Any) -> User:
    return users.add_user(
        session,
        sender=first_administrator(session),
        user_in=UserCreate(
            email=email or random_email(), password=random_lower_string(), **fields
        ),
    )


def change(session: Session, user: User, **fields: Any) -> User:
    return users.change_user(
        session,
        sender=first_administrator(session),
        user_id=user.id,
        change=UserUpdate(**fields),
    )


def test_an_added_user_is_enabled_and_not_an_administrator(
    session: Session,
) -> None:
    password = random_lower_string()
    user = users.add_user(
        session,
        sender=first_administrator(session),
        user_in=UserCreate(email=random_email(), password=password),
    )

    assert user.is_active is True
    assert user.is_administrator is False
    assert verify_password(password, user.hashed_password)[0]


def test_an_administrator_can_be_added_directly(session: Session) -> None:
    assert add(session, is_administrator=True).is_administrator is True


def test_an_administrator_can_dismiss_and_disable_another(session: Session) -> None:
    other = add(session, is_administrator=True)

    assert change(session, other, is_administrator=False).is_administrator is False
    assert change(session, other, is_active=False).is_active is False


def test_re_enabling_and_appointing_change_nothing_else(session: Session) -> None:
    user = add(session, full_name="Ada Lovelace", is_active=False)
    before = user.model_dump(exclude={"is_active", "is_administrator"})

    user = change(session, user, is_active=True, is_administrator=True)

    assert user.is_active is True
    assert user.is_administrator is True
    assert user.model_dump(exclude={"is_active", "is_administrator"}) == before


def test_a_new_password_replaces_the_old_one(session: Session) -> None:
    user = add(session)
    new_password = random_lower_string()

    user = change(session, user, password=new_password)

    assert verify_password(new_password, user.hashed_password)[0]


def test_changing_a_user_who_does_not_exist_is_refused(session: Session) -> None:
    with pytest.raises(users.UserNotFound):
        users.change_user(
            session,
            sender=first_administrator(session),
            user_id=uuid.uuid4(),
            change=UserUpdate(full_name="Nobody"),
        )


@pytest.mark.parametrize(
    ("fields", "refusal"),
    [
        ({"is_administrator": False}, users.AdministratorCannotDismissThemself),
        ({"is_active": False}, users.AdministratorCannotDisableThemself),
    ],
    ids=["dismiss", "disable"],
)
def test_an_administrator_cannot_dismiss_or_disable_themself(
    session: Session,
    fields: dict[str, bool],
    refusal: type[users.UserAdministrationRefused],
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

    with pytest.raises(users.EmailTaken):
        if write == "add":
            add(session, email=taken)
        elif write == "change":
            change(session, add(session), email=taken)
        else:
            users.change_own_details(
                session,
                user_id=add(session).id,
                details=UserUpdateMe(email=taken),
            )


def test_keeping_ones_own_email_is_not_taken(session: Session) -> None:
    user = add(session)

    user = users.change_own_details(
        session, user_id=user.id, details=UserUpdateMe(email=user.email)
    )

    assert user.email


def test_changing_the_details_of_nobody_is_refused(session: Session) -> None:
    with pytest.raises(users.UserNotFound):
        users.change_own_details(
            session, user_id=uuid.uuid4(), details=UserUpdateMe(full_name="x")
        )


def test_the_first_administrator_is_set_up_once_whatever_the_letter_case(
    session: Session,
) -> None:
    email = random_email()

    first = users.ensure_first_administrator(
        session, email=email.capitalize(), password=random_lower_string()
    )
    again = users.ensure_first_administrator(
        session, email=email, password=random_lower_string()
    )

    assert first.id == again.id
    assert first.is_administrator is True


def test_a_first_administrator_set_up_concurrently_is_returned_not_refused(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    email = random_email()
    winner = users.ensure_first_administrator(
        session, email=email, password=random_lower_string()
    )
    real_lookup = users.crud.get_user_by_email
    looks = 0

    def lookup(*, session: Session, email: str) -> User | None:
        nonlocal looks
        looks += 1
        if looks == 1:
            return None  # the loser's first look finds nobody, as in a race
        return real_lookup(session=session, email=email)

    monkeypatch.setattr(users.crud, "get_user_by_email", lookup)

    loser = users.ensure_first_administrator(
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
    send: Callable[[Session], User],
) -> User:
    """
    Make the `in_flight` change without committing it, send `send` in its own
    session, commit the change in flight once `send` waits for it, and return
    what `send` returns (or raise what it raises).
    """
    with Session(engine) as holder:
        in_flight(holder)
        holder.flush()

        def sent() -> User:
            with Session(engine) as session:
                return send(session)

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(sent)
            wait_for_a_change_to_block(on=blocks_on)
            holder.commit()
            return pending.result()


def setting_false(user_id: uuid.UUID, field: str) -> Callable[[Session], None]:
    """An in-flight change that locks one User's row and sets a flag False."""

    def in_flight(holder: Session) -> None:
        user = holder.exec(
            select(User).where(User.id == user_id).with_for_update()
        ).one()
        setattr(user, field, False)
        holder.add(user)

    return in_flight


def leave_only_me_as_active_administrator(session: Session) -> User:
    me = first_administrator(session)
    others = session.exec(
        select(User).where(
            col(User.is_administrator).is_(True),
            col(User.is_active).is_(True),
            User.id != me.id,
        )
    ).all()
    for other in others:
        change(session, other, is_active=False)
    return me


def active_administrator_ids() -> list[uuid.UUID]:
    with Session(engine) as session:
        return list(
            session.exec(
                select(User.id).where(
                    col(User.is_administrator).is_(True),
                    col(User.is_active).is_(True),
                )
            ).all()
        )


@pytest.mark.parametrize(
    ("field", "refusal"),
    [
        ("is_active", users.SenderDisabled),
        ("is_administrator", users.SenderNotAdministrator),
    ],
    ids=["mutual-disable", "mutual-dismiss"],
)
def test_two_changes_cannot_leave_no_active_administrator(
    session: Session,
    field: str,
    refusal: type[users.UserAdministrationRefused],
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
            send=lambda s: users.change_user(
                s,
                sender=s.get_one(User, other.id),
                user_id=me.id,
                change=UserUpdate.model_validate({field: False}),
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
        ("is_active", users.SenderDisabled),
        ("is_administrator", users.SenderNotAdministrator),
    ],
    ids=["sender-disabled", "sender-dismissed"],
)
def test_an_administrator_changed_meanwhile_cannot_finish_any_change(
    session: Session,
    in_flight_field: str,
    refusal: type[users.UserAdministrationRefused],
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
        "disable": UserUpdate(is_active=False),
        "dismiss": UserUpdate(is_administrator=False),
        "appoint": UserUpdate(is_administrator=True),
        "re-enable": UserUpdate(is_active=True),
        "change details": UserUpdate(full_name="Changed"),
    }

    def send(s: Session) -> User:
        sender = s.get_one(User, actor.id)
        if action == "add":
            return users.add_user(
                s,
                sender=sender,
                user_in=UserCreate(email=new_email, password=random_lower_string()),
            )
        return users.change_user(
            s, sender=sender, user_id=target.id, change=changes[action]
        )

    with pytest.raises(refusal):
        send_while_in_flight(
            in_flight=setting_false(actor.id, in_flight_field),
            blocks_on="FOR UPDATE",
            send=send,
        )

    session.refresh(target)
    assert target.model_dump() == before
    assert session.exec(select(User).where(User.email == new_email)).first() is None


def test_two_users_added_with_the_same_email_at_once_one_is_refused() -> None:
    email = random_email()

    def in_flight(holder: Session) -> None:
        holder.add(User(email=email, hashed_password=random_lower_string()))

    with pytest.raises(users.EmailTaken):
        send_while_in_flight(
            in_flight=in_flight,
            blocks_on='INSERT INTO "user"',
            send=lambda s: users.add_user(
                s,
                sender=first_administrator(s),
                user_in=UserCreate(email=email, password=random_lower_string()),
            ),
        )
