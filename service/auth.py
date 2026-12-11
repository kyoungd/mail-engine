"""Signing in (implementation-plan.md 7.2). Nobody signs themselves up: an address is
allowed by the operator. An allowed address is sent a link that works once and in
time, and redeeming it gives a session. Tokens come from `secrets`; only their SHA-256
is stored, so the tables alone sign nobody in."""

import hashlib
import secrets
from datetime import timedelta

from psycopg import errors as pg_errors

from config.params import LOGIN_LINK_MINUTES, LOGIN_THROTTLE_SECONDS, SESSION_DAYS
from db.session import transaction
from domain.errors import ValidationError
from domain.types import User

_BAD_LINK = "this sign-in link does not work; ask for a new one"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _normal(email: str) -> str:
    return email.strip().lower()


def add_user(email: str) -> User:
    address = _normal(email)
    name, at, domain = address.partition("@")
    if not name or not at or "." not in domain or any(c.isspace() for c in address):
        raise ValidationError("bad_email", f"{email!r} is not an email address")
    with transaction() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute("insert into users (email) values (%s) returning id", (address,))
            except pg_errors.UniqueViolation:
                raise ValidationError("user_exists", f"{address} is already allowed") from None
            row = cur.fetchone()
            assert row is not None
            return User(id=row[0], email=address)


def remove_user(email: str) -> bool:
    """Take an address off the list. Its links and sessions go with it."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("delete from users where email = %s", (_normal(email),))
            return cur.rowcount == 1


def list_users() -> list[User]:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("select id, email from users order by email")
            return [User(id=r[0], email=r[1]) for r in cur.fetchall()]


def _issue(cur, user_id) -> str:
    token = secrets.token_urlsafe(32)
    cur.execute(
        "insert into login_links (token_hash, user_id, expires_at) "
        "values (%s, %s, now() + %s)",
        (_hash(token), user_id, timedelta(minutes=LOGIN_LINK_MINUTES)),
    )
    return token


def issue_link(email: str) -> str:
    """A sign-in link's token for an allowed address, with no throttle: the
    operator's own way in (jobs/users_cli.py). The web route uses request_link."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("select id from users where email = %s", (_normal(email),))
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_user", f"{_normal(email)} is not an allowed address")
            return _issue(cur, row[0])


def request_link(email: str) -> str | None:
    """The token of a new link for the route to email, or None: the address is not
    allowed, or it asked within the last LOGIN_THROTTLE_SECONDS."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("select id from users where email = %s for update", (_normal(email),))
            row = cur.fetchone()
            if row is None:
                return None
            cur.execute(
                "select 1 from login_links where user_id = %s and created_at > now() - %s",
                (row[0], timedelta(seconds=LOGIN_THROTTLE_SECONDS)),
            )
            if cur.fetchone() is not None:
                return None
            return _issue(cur, row[0])


def redeem_link(token: str) -> str:
    """Spend a link and return a session token. A link that does not exist, was used,
    or is late is refused with one code and one message, whatever the cause."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update login_links set used_at = now() "
                "where token_hash = %s and used_at is null and expires_at > now() "
                "returning user_id",
                (_hash(token),),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("bad_link", _BAD_LINK)
            session = secrets.token_urlsafe(32)
            cur.execute(
                "insert into sessions (token_hash, user_id, expires_at) "
                "values (%s, %s, now() + %s)",
                (_hash(session), row[0], timedelta(days=SESSION_DAYS)),
            )
            return session


def session_user(token: str) -> User | None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select u.id, u.email from sessions s join users u on u.id = s.user_id "
                "where s.token_hash = %s and s.ended_at is null and s.expires_at > now()",
                (_hash(token),),
            )
            row = cur.fetchone()
            return User(id=row[0], email=row[1]) if row else None


def end_session(token: str) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update sessions set ended_at = now() where token_hash = %s and ended_at is null",
                (_hash(token),),
            )
