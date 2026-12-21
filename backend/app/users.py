"""
User administration: every change to a User except their password
and sign-in.

Each entry point owns its transaction, from the Administrator lock to the
commit, and refuses a change by raising a `UserAdministrationRefused`.
Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import uuid

from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app import crud
from app.core.security import get_password_hash
from app.models import (
    USER_EMAIL_INDEX,
    User,
    UserCreate,
    UserUpdate,
    UserUpdateMe,
)


class UserAdministrationRefused(Exception):
    """A change to a User that the rules do not allow."""


class UserNotFound(UserAdministrationRefused):
    pass


class AdministratorCannotDismissThemself(UserAdministrationRefused):
    pass


class AdministratorCannotDisableThemself(UserAdministrationRefused):
    pass


class LastAdministrator(UserAdministrationRefused):
    """The change would leave no active Administrator."""


class SenderDisabled(UserAdministrationRefused):
    """The sender was disabled while the change waited: their session is over."""


class SenderNotAdministrator(UserAdministrationRefused):
    """The sender was dismissed while the change waited."""


class EmailTaken(UserAdministrationRefused):
    pass


def add_user(session: Session, *, sender: User, user_in: UserCreate) -> User:
    """An Administrator adds a User, possibly already an Administrator."""
    _lock_and_recheck_sender(session, sender)
    return _commit(session, _new_user(user_in))


def change_user(
    session: Session,
    *,
    sender: User,
    user_id: uuid.UUID,
    change: UserUpdate,
) -> User:
    """
    An Administrator changes a User: their details, password, or whether
    they are enabled and an Administrator. Several of these may change at once.
    """
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFound
    dismisses = change.is_administrator is False
    disables = change.is_active is False
    if user.id == sender.id:
        if dismisses:
            raise AdministratorCannotDismissThemself
        if disables:
            raise AdministratorCannotDisableThemself
    active_administrator_ids = _lock_and_recheck_sender(session, sender)
    if (
        (dismisses or disables)
        and user.id in active_administrator_ids
        and len(active_administrator_ids) <= 1
    ):
        raise LastAdministrator

    data = change.model_dump(exclude_unset=True)
    password = data.pop("password", None)
    extra = {"hashed_password": get_password_hash(password)} if password else {}
    user.sqlmodel_update(data, update=extra)
    return _commit(session, user)


def change_own_details(
    session: Session, *, user_id: uuid.UUID, details: UserUpdateMe
) -> User:
    """Any User changes their own name or email."""
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFound
    user.sqlmodel_update(details.model_dump(exclude_unset=True))
    return _commit(session, user)


def ensure_first_administrator(session: Session, *, email: str, password: str) -> User:
    """
    Set up the Organization's first Administrator, unless a User with
    this email already exists. Nobody is signed in yet, so nobody is the sender.

    Several processes may start at once and all find nobody; the one that loses
    the unique index finds the winner's User instead of failing.
    """
    existing = crud.get_user_by_email(session=session, email=email)
    if existing:
        return existing
    user_in = UserCreate(email=email, password=password, is_administrator=True)
    try:
        return _commit(session, _new_user(user_in))
    except EmailTaken:
        winner = crud.get_user_by_email(session=session, email=email)
        if winner is None:
            raise
        return winner


def _new_user(user_in: UserCreate) -> User:
    return User.model_validate(
        user_in,
        update={"hashed_password": get_password_hash(user_in.password)},
    )


def _lock_and_recheck_sender(session: Session, sender: User) -> list[uuid.UUID]:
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
        select(User.id)
        .where(
            col(User.is_administrator).is_(True),
            col(User.is_active).is_(True),
        )
        .order_by(col(User.id))
        .with_for_update()
    )
    active_administrator_ids = list(session.exec(statement).all())
    if sender.id not in active_administrator_ids:
        session.refresh(sender)
        if not sender.is_active:
            raise SenderDisabled
        raise SenderNotAdministrator
    return active_administrator_ids


def _commit(session: Session, user: User) -> User:
    """
    Commit a new or changed User, ending the transaction and so releasing
    the Administrator lock. The database's unique index decides whether the
    email is in use, so two changes choosing the same email cannot both succeed.
    """
    session.add(user)
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        if (
            isinstance(e.orig, UniqueViolation)
            and e.orig.diag.constraint_name == USER_EMAIL_INDEX
        ):
            raise EmailTaken from e
        raise
    session.refresh(user)
    return user
