"""Stage 15 gate (implementation-plan.md 15.4): THE BUSINESSES BEYOND THE SIZE ARE KEPT.

Planning a cycle numbers every ready member of the list into slices of the size asked
for and mails slice 1. Nobody is deleted: what is deleted cannot be brought back
without a new fetch."""

import hashlib

import psycopg
import pytest

from domain.errors import ValidationError
from service.campaigns import plan_cycle
from service.contacts import suppress
from service.lists import list_report
from service.waves import preview_audience, resolve_audience
from tests.cycle_helpers import CARD, contact_id, day, ready_campaign


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def ready(clean_db, campaigns_root, tmp_path):
    return ready_campaign(campaigns_root, tmp_path, places=7)


def _q(conn, query: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _slices(conn, list_id) -> dict:
    return dict(_q(conn, "select contact_id, slice from list_members where list_id = %s", (list_id,)))


def _audience(conn, wave_id) -> set:
    with conn.cursor() as cur:
        cur.execute("select audience_rule from waves where id = %s", (wave_id,))
        (rule,) = cur.fetchone()
        ids = set(resolve_audience(cur, rule).ids)
    conn.commit()
    return ids


def test_seven_ready_and_a_size_of_three_give_three_three_and_one_and_delete_nobody(
    ready, owner_conn
):
    before = set(_slices(owner_conn, ready.list_id))
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 3)
    slices = _slices(owner_conn, ready.list_id)
    assert set(slices) == before and len(before) == 7
    assert sorted(slices.values()) == [1, 1, 1, 2, 2, 2, 3]


def test_slice_one_is_who_would_have_been_kept_before(ready, owner_conn):
    """The fixed order is unchanged: by the hash of the contact's id."""
    members = list(_slices(owner_conn, ready.list_id))
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 3)
    in_order = sorted(members, key=lambda c: hashlib.md5(str(c).encode()).hexdigest())
    slices = _slices(owner_conn, ready.list_id)
    assert [slices[c] for c in in_order] == [1, 1, 1, 2, 2, 2, 3]


def test_all_three_mailings_of_the_cycle_go_to_slice_one(ready, owner_conn):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 3)
    rules = [r[0] for r in _q(
        owner_conn, "select audience_rule from waves where id = any(%s) order by drop_number",
        (waves,),
    )]
    assert [(rule["list"], rule["slice"]) for rule in rules] == [(str(ready.list_id), 1)] * 3
    first = {c for c, n in _slices(owner_conn, ready.list_id).items() if n == 1}
    for wave_id in waves:
        assert _audience(owner_conn, wave_id) == first
        assert preview_audience(wave_id).count == 3


def test_a_mailing_never_reaches_into_another_slice(ready, owner_conn):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 3)
    slices = _slices(owner_conn, ready.list_id)
    first = {c for c, n in slices.items() if n == 1}
    gone = next(iter(first))
    suppress(gone, "mail", "asked to stop")
    assert _audience(owner_conn, waves[0]) == first - {gone}
    assert _slices(owner_conn, ready.list_id) == slices


def test_a_size_as_large_as_the_list_is_one_slice(ready, owner_conn):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    assert set(_slices(owner_conn, ready.list_id).values()) == {1}
    assert preview_audience(waves[0]).count == 7


def test_a_member_who_is_not_ready_is_in_no_slice(ready, owner_conn):
    marked = contact_id(owner_conn, 2)
    suppress(marked, "mail", "asked to stop before the plan")
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 3)
    slices = _slices(owner_conn, ready.list_id)
    assert slices[marked] is None
    assert sorted(n for n in slices.values() if n) == [1, 1, 1, 2, 2, 2]


def test_the_list_report_says_how_many_are_waiting(ready, owner_conn):
    before = list_report(ready.list_id)
    assert (before.ready, before.waiting) == (7, 0)
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 3)
    after = list_report(ready.list_id)
    assert (after.ready, after.waiting) == (3, 4)
    assert after.found == (
        sum(after.set_aside.values()) + after.excluded_by_owner + after.do_not_mail
        + after.undeliverable + after.shared_address + after.ready + after.waiting
    )


@pytest.mark.parametrize("rule", [
    {"slice": 1},
    {"list": "00000000-0000-4000-8000-000000000001", "slice": 0},
    {"list": "00000000-0000-4000-8000-000000000001", "slice": "1"},
    {"list": "00000000-0000-4000-8000-000000000001", "slice": True},
])
def test_a_slice_needs_its_list_and_a_positive_whole_number(clean_db, owner_conn, rule):
    with owner_conn.cursor() as cur:
        with pytest.raises(ValidationError, check=lambda e: e.code == "bad_slice"):
            resolve_audience(cur, rule, None)
    owner_conn.rollback()


def test_the_database_refuses_a_slice_below_one(ready, owner_conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with owner_conn.cursor() as cur:
            cur.execute("update list_members set slice = 0 where list_id = %s", (ready.list_id,))
    owner_conn.rollback()


def test_a_slice_with_no_list_is_refused_where_the_audience_is_read(clean_db, owner_conn):
    """Not only where a rule is stored: a rule that reached the reader some other way
    must not quietly widen to everyone."""
    with owner_conn.cursor() as cur:
        with pytest.raises(ValidationError, check=lambda e: e.code == "bad_slice"):
            resolve_audience(cur, {"slice": 1}, None)
    owner_conn.rollback()


def test_a_member_who_becomes_ready_after_the_planning_is_waiting_not_ready(
    clean_db, campaigns_root, tmp_path, owner_conn
):
    """The report's `ready` is what the cycle mails. A member numbered into no slice is
    in none of its mailings, whatever happens to it later."""
    made = ready_campaign(campaigns_root, tmp_path, places=7)
    late = contact_id(owner_conn, 7)
    with owner_conn.cursor() as cur:
        cur.execute("update contacts set do_not_mail = true where id = %s", (late,))
    owner_conn.commit()
    waves = plan_cycle(made.campaign_id, made.list_id, CARD, day(10), 6)
    with owner_conn.cursor() as cur:
        cur.execute("update contacts set do_not_mail = false where id = %s", (late,))
    owner_conn.commit()
    report = list_report(made.list_id)
    assert (report.ready, report.waiting) == (6, 1)
    assert preview_audience(waves[0]).count == report.ready
