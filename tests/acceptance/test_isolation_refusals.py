"""Stage 12 gate (implementation-plan.md 12.4): a request not to be mailed belongs to
the business it was made to. It never marks another business's contact for the same
plumber, and for its own business it survives deletion of the contact and a fresh
fetch (PRD FR-4). Every place here is made up.

Where a contact is deleted, the delete is raw SQL: no verb deletes a contact, and the
delete is the adversarial point."""

import pytest

from seams.directory import ListCriteria
from seams.fakes import FakeDirectory, FakePrintApi
from service.campaigns import approve_mailing, create_campaign, plan_cycle
from service.contacts import carry_refusals, suppress
from service.execution import execute_wave
from service.landing import request_stop
from service.lists import fetch_and_build, latest_list
from service.waves import preview_audience, resolve_audience
from tests.cycle_helpers import CARD, day, own_address, ready_campaign
from tests.landing_helpers import new_business
from tests.places import phone, place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
PLACES = [place(n) for n in range(1, 7)]

# Written here, independently of the audience's own clauses: who a business may not
# mail. A tombstone counts only for the business it was written for.
FORBIDDEN_SQL = """
select c.id from contacts c
where c.business_id = %(business)s and c.is_seed = false and (
  c.do_not_mail
  or c.address_undeliverable
  or c.stage_snapshot = 'suppressed'
  or exists (select 1 from suppression_tombstones t
             where t.channel = 'mail' and t.business_id = %(business)s
               and t.phone_e164 = c.phone_e164)
  or exists (select 1 from suppression_tombstones t
             join intake_overture i on i.list_key = t.list_key
             where t.channel = 'mail' and t.business_id = %(business)s
               and i.business_id = %(business)s and i.contact_id = c.id)
)
"""


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def two(clean_db, campaigns_root):
    one = new_business("Acme Plumbing", "acme")
    other = new_business("Bolt Electric", "bolt")
    return (one, create_campaign(one, "Spring Push")), (other, create_campaign(other, "Spring Push"))


def _rows(conn, query: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _build(campaign_id, tmp_path, release: str = "2026-01-01.0") -> None:
    fetch_and_build(
        campaign_id, FakeDirectory(PLACES, release=release), CRITERIA, str(tmp_path / "directory")
    )


def _contact(conn, business_id, n: int):
    rows = _rows(
        conn, "select id from contacts where business_id = %s and phone_e164 = %s",
        (business_id, phone(n)),
    )
    assert len(rows) == 1
    return rows[0][0]


def _mailable(conn, business_id, n: int) -> bool:
    return not _rows(
        conn, "select do_not_mail from contacts where business_id = %s and phone_e164 = %s",
        (business_id, phone(n)),
    )[0][0]


def _audience(conn, campaign_id) -> set:
    with conn.cursor() as cur:
        ids = set(resolve_audience(cur, {"list": str(latest_list(campaign_id))}).ids)
    conn.commit()
    return ids


def _delete(conn, contact_id) -> None:
    with conn.cursor() as cur:
        # A hard delete. No verb does this; raw SQL is the adversarial point.
        cur.execute("delete from events where contact_id = %s", (contact_id,))
        cur.execute("delete from list_members where contact_id = %s", (contact_id,))
        cur.execute("delete from intake_overture where contact_id = %s", (contact_id,))
        cur.execute("delete from contacts where id = %s", (contact_id,))
    conn.commit()


def test_a_refusal_writes_its_tombstone_for_the_contact_s_business(two, tmp_path, owner_conn):
    (one, first), (_, second) = two
    _build(first, tmp_path)
    _build(second, tmp_path)
    suppress(_contact(owner_conn, one, 2), "mail", "asked")
    assert _rows(
        owner_conn, "select business_id, phone_e164, channel from suppression_tombstones"
    ) == [(one, phone(2), "mail")]


def test_a_refusal_made_to_one_business_leaves_the_other_s_contact_mailable(
    two, tmp_path, owner_conn
):
    (one, first), (other, second) = two
    _build(first, tmp_path)
    _build(second, tmp_path)
    suppress(_contact(owner_conn, one, 2), "mail", "asked")

    assert not _mailable(owner_conn, one, 2)
    assert _mailable(owner_conn, other, 2)
    assert _contact(owner_conn, one, 2) not in _audience(owner_conn, first)
    assert _contact(owner_conn, other, 2) in _audience(owner_conn, second)


def test_a_stop_on_one_business_s_page_leaves_the_other_s_contact_mailable(
    clean_db, campaigns_root, tmp_path, owner_conn
):
    ready = ready_campaign(campaigns_root, tmp_path)
    other = new_business("Bolt Electric", "bolt")
    second = create_campaign(other, "Spring Push")
    _build(second, tmp_path)

    wave_id = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)[0]
    own_address(ready.business_id)
    approve_mailing(ready.campaign_id, wave_id, "young", preview_audience(wave_id).state_hash)
    execute_wave(wave_id, FakePrintApi())
    mine = _contact(owner_conn, ready.business_id, 3)
    code = _rows(
        owner_conn, "select mailer_code from pieces where wave_id = %s and contact_id = %s",
        (wave_id, mine),
    )[0][0]
    request_stop(code)

    assert not _mailable(owner_conn, ready.business_id, 3)
    assert _mailable(owner_conn, other, 3)
    assert _contact(owner_conn, other, 3) in _audience(owner_conn, second)
    assert _rows(owner_conn, "select distinct business_id from suppression_tombstones") == [
        (ready.business_id,)
    ]


def test_a_refusal_survives_deletion_and_a_fresh_fetch_for_its_own_business_only(
    two, tmp_path, owner_conn
):
    (one, first), (other, second) = two
    _build(first, tmp_path)
    _build(second, tmp_path)
    for business_id in (one, other):
        if business_id == one:
            suppress(_contact(owner_conn, one, 4), "mail", "asked, then deleted")
        _delete(owner_conn, _contact(owner_conn, business_id, 4))

    _build(first, tmp_path, release="2026-02-01.0")
    _build(second, tmp_path, release="2026-02-01.0")

    assert not _mailable(owner_conn, one, 4)
    assert _mailable(owner_conn, other, 4)
    assert _contact(owner_conn, one, 4) not in _audience(owner_conn, first)
    assert _contact(owner_conn, other, 4) in _audience(owner_conn, second)


def test_a_carried_refusal_lands_on_the_business_it_was_carried_for_and_no_other(
    two, tmp_path, owner_conn
):
    (one, first), (other, second) = two
    rows: list[tuple[str | None, str | None, str, str]] = [(phone(5), None, "mail", "carried")]
    assert carry_refusals(rows, one) == 1
    assert carry_refusals(rows, one) == 0
    _build(first, tmp_path)
    _build(second, tmp_path)

    assert not _mailable(owner_conn, one, 5)
    assert _mailable(owner_conn, other, 5)
    assert _rows(owner_conn, "select business_id from suppression_tombstones") == [(one,)]


def test_a_carried_refusal_marks_only_its_own_business_s_held_contact(two, tmp_path, owner_conn):
    (one, first), (other, second) = two
    _build(first, tmp_path)
    _build(second, tmp_path)
    carry_refusals([(phone(6), None, "mail", "carried")], one)

    assert not _mailable(owner_conn, one, 6)
    assert _mailable(owner_conn, other, 6)


def test_no_audience_of_either_business_contains_anyone_it_may_not_mail(two, tmp_path, owner_conn):
    """The standing invariant of 4.6, for two businesses side by side. Each business
    refuses different plumbers; each one's audience is its own mailable contacts and
    nobody else."""
    (one, first), (other, second) = two
    carry_refusals([(phone(1), None, "mail", "carried")], one)
    _build(first, tmp_path)
    _build(second, tmp_path)
    suppress(_contact(owner_conn, one, 2), "mail", "asked")
    suppress(_contact(owner_conn, other, 3), "all", "lose my number")
    gone = _contact(owner_conn, one, 4)
    suppress(gone, "mail", "asked, then deleted")
    _delete(owner_conn, gone)
    _build(first, tmp_path, release="2026-02-01.0")
    _build(second, tmp_path, release="2026-02-01.0")

    expected = {one: {3, 5, 6}, other: {1, 2, 4, 5, 6}}
    for business_id, campaign_id in ((one, first), (other, second)):
        forbidden = {r[0] for r in _rows(owner_conn, FORBIDDEN_SQL, {"business": business_id})}
        audience = _audience(owner_conn, campaign_id)
        assert audience & forbidden == set()
        assert audience == {_contact(owner_conn, business_id, n) for n in expected[business_id]}
