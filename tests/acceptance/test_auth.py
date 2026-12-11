"""Stage 7 gate: signing in (implementation-plan.md 7.1, 7.2). An allowed address is
sent a link that works once and in time; a session is somebody until it ends or runs
out; only hashes of either are stored; the read-only role reads none of it."""

import hashlib

import psycopg
import pytest
from psycopg import sql

from config.params import LOGIN_LINK_MINUTES, SESSION_DAYS
from domain.errors import ValidationError
from service.auth import (
    add_user,
    end_session,
    issue_link,
    list_users,
    redeem_link,
    remove_user,
    request_link,
    session_user,
)

EMAIL = "owner@example.test"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _rows(conn, table: str) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(sql.SQL("select * from {}").format(sql.Identifier(table)))
        rows = cur.fetchall()
    conn.commit()
    return rows


def _bad_link(token: str) -> str:
    with pytest.raises(ValidationError) as refused:
        redeem_link(token)
    assert refused.value.code == "bad_link"
    return str(refused.value)


@pytest.mark.parametrize("table", ["users", "login_links", "sessions"])
def test_the_read_only_role_is_refused_on_each_table(clean_db, readonly_url, table):
    with psycopg.connect(readonly_url) as conn, conn.cursor() as cur:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            cur.execute(sql.SQL("select 1 from {}").format(sql.Identifier(table)))


def test_an_allowed_address_gets_a_token_and_only_its_hash_is_stored(clean_db, owner_conn):
    add_user(" Owner@Example.Test ")
    assert [user.email for user in list_users()] == [EMAIL]
    token = request_link("OWNER@example.test")
    assert token is not None and len(token) >= 40
    stored = _rows(owner_conn, "login_links")
    assert len(stored) == 1
    assert _hash(token) in stored[0] and token not in [str(v) for v in stored[0]]


def test_an_unknown_address_gets_no_token(clean_db, owner_conn):
    add_user(EMAIL)
    assert request_link("stranger@example.test") is None
    assert request_link("not an address") is None
    assert _rows(owner_conn, "login_links") == []


def test_a_second_request_inside_the_throttle_gets_none(clean_db, owner_conn):
    add_user(EMAIL)
    assert request_link(EMAIL) is not None
    assert request_link(EMAIL) is None
    assert len(_rows(owner_conn, "login_links")) == 1
    with owner_conn.cursor() as cur:
        cur.execute("update login_links set created_at = created_at - interval '1 hour'")
    owner_conn.commit()
    assert request_link(EMAIL) is not None


def test_a_link_works_once_and_gives_a_session(clean_db, owner_conn):
    add_user(EMAIL)
    token = request_link(EMAIL)
    assert token is not None
    session = redeem_link(token)
    user = session_user(session)
    assert user is not None and user.email == EMAIL
    stored = _rows(owner_conn, "sessions")
    assert _hash(session) in stored[0] and session not in [str(v) for v in stored[0]]
    assert session != token


def test_a_second_use_a_late_use_and_a_made_up_token_are_refused_identically(
    clean_db, owner_conn
):
    add_user(EMAIL)
    used = issue_link(EMAIL)
    redeem_link(used)
    late = issue_link(EMAIL)
    with owner_conn.cursor() as cur:
        cur.execute(
            "update login_links set expires_at = now() - interval '1 second' "
            "where token_hash = %s", (_hash(late),),
        )
    owner_conn.commit()
    messages = {_bad_link(used), _bad_link(late), _bad_link("made-up"), _bad_link("")}
    assert len(messages) == 1
    assert len(_rows(owner_conn, "sessions")) == 1


def test_a_link_and_a_session_last_as_long_as_the_parameters_say(clean_db, owner_conn):
    add_user(EMAIL)
    session = redeem_link(issue_link(EMAIL))
    with owner_conn.cursor() as cur:
        cur.execute("select extract(epoch from expires_at - created_at) from login_links")
        link_row = cur.fetchone()
        cur.execute("select extract(epoch from expires_at - created_at) from sessions")
        session_row = cur.fetchone()
    owner_conn.commit()
    assert link_row is not None and round(link_row[0]) == LOGIN_LINK_MINUTES * 60
    assert session_row is not None and round(session_row[0]) == SESSION_DAYS * 86400
    assert session_user(session) is not None


def test_an_ended_session_is_nobody(clean_db):
    add_user(EMAIL)
    session = redeem_link(issue_link(EMAIL))
    end_session(session)
    assert session_user(session) is None
    end_session(session)
    end_session("made-up")


def test_an_expired_session_and_a_made_up_one_are_nobody(clean_db, owner_conn):
    add_user(EMAIL)
    session = redeem_link(issue_link(EMAIL))
    with owner_conn.cursor() as cur:
        cur.execute("update sessions set expires_at = now() - interval '1 second'")
    owner_conn.commit()
    assert session_user(session) is None
    assert session_user("made-up") is None
    assert session_user("") is None


def test_removing_a_user_ends_their_sessions_and_their_links(clean_db, owner_conn):
    add_user(EMAIL)
    session = redeem_link(issue_link(EMAIL))
    waiting = issue_link(EMAIL)
    assert remove_user(EMAIL) is True
    assert session_user(session) is None
    _bad_link(waiting)
    assert request_link(EMAIL) is None
    assert remove_user(EMAIL) is False
    assert list_users() == []


def test_an_address_is_added_once_and_must_be_an_address(clean_db):
    add_user(EMAIL)
    with pytest.raises(ValidationError) as refused:
        add_user("OWNER@example.test")
    assert refused.value.code == "user_exists"
    with pytest.raises(ValidationError) as refused:
        add_user("nobody")
    assert refused.value.code == "bad_email"
    with pytest.raises(ValidationError) as refused:
        issue_link("stranger@example.test")
    assert refused.value.code == "no_user"
