"""Stage 12 gate (implementation-plan.md 12.5): the audience. A mailing that belongs
to a campaign selects only contacts of that campaign's business, and carries only that
business's own seed. A mailing with no campaign selects only contacts with no
business. Every place here is made up."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from domain.errors import ValidationError
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory, FakePrintApi
from service.campaigns import create_business, create_campaign, set_question
from service.contacts import ensure_seed_contacts
from service.execution import execute_wave
from service.lists import fetch_and_build, latest_list
from service.waves import approve_wave, create_variant, draft_wave, preview_audience
from tests.factories import new_contact
from tests.places import place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
PLACES = [place(n) for n in range(1, 5)]


def _seed(line1: str = "1 Owner Way") -> list[dict]:
    return [{"name": "Owner", "line1": line1, "city": "Burbank", "state": "CA", "zip": "91505"}]


@pytest.fixture()
def two(clean_db, campaigns_root, tmp_path):
    made = []
    for name in ("Acme Plumbing", "Bolt Electric"):
        business_id = create_business(name)
        campaign_id = create_campaign(business_id, "Spring Push")
        set_question(campaign_id, "Does a $49 inspection pay?")
        fetch_and_build(campaign_id, FakeDirectory(PLACES), CRITERIA, str(tmp_path / "directory"))
        made.append((business_id, campaign_id))
    return made


def _rows(conn, query: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _ids(conn, query: str, params=()) -> set:
    return {r[0] for r in _rows(conn, query, params)}


def _contacts(conn, business_id) -> set:
    return _ids(
        conn,
        "select id from contacts where business_id is not distinct from %s and is_seed = false",
        (business_id,),
    )


def _seeds(conn, business_id) -> set:
    return _ids(
        conn,
        "select id from contacts where business_id is not distinct from %s and is_seed",
        (business_id,),
    )


def _mailing(rule: dict, campaign_id=None):
    variant_id = create_variant(f"v-{uuid4()}", "h", {}, campaign_id=campaign_id)
    return draft_wave(
        f"w-{uuid4()}", 1, rule, {str(variant_id): 1.0},
        datetime.now(UTC).date() + timedelta(days=5), campaign_id=campaign_id,
    )


def _printed(conn, wave_id) -> set:
    approve_wave(wave_id, "young")
    execute_wave(wave_id, FakePrintApi())
    return _ids(conn, "select contact_id from pieces where wave_id = %s", (wave_id,))


def test_a_campaign_s_mailing_reaches_only_its_own_business_s_contacts(two, owner_conn):
    (one, first), (other, _) = two
    wave_id = _mailing({}, first)
    assert preview_audience(wave_id).count == 4
    assert _printed(owner_conn, wave_id) == _contacts(owner_conn, one)


def test_a_rule_that_names_another_business_s_list_resolves_to_nobody(two, owner_conn):
    (_, first), (_, second) = two
    wave_id = _mailing({"list": str(latest_list(second))}, first)
    assert preview_audience(wave_id).count == 0
    with pytest.raises(ValidationError) as refused:
        approve_wave(wave_id, "young")
    assert refused.value.code == "empty_audience"


def test_a_mailing_with_no_campaign_reaches_only_contacts_with_no_business(two, owner_conn):
    with owner_conn.cursor() as cur:
        older = new_contact(cur)
    owner_conn.commit()
    assert _printed(owner_conn, _mailing({})) == {older}


def test_a_mailing_with_no_campaign_cannot_name_a_business_s_list(two, owner_conn):
    (_, first), _ = two
    with owner_conn.cursor() as cur:
        new_contact(cur)
    owner_conn.commit()
    assert preview_audience(_mailing({"list": str(latest_list(first))})).count == 0


def test_a_mailing_carries_its_own_business_s_seed_and_no_other(two, owner_conn):
    (one, first), (other, _) = two
    ensure_seed_contacts(_seed(), one)
    ensure_seed_contacts(_seed("2 Other Way"), other)
    ensure_seed_contacts(_seed("3 Older Way"))
    wave_id = _mailing({"list": str(latest_list(first))}, first)

    preview = preview_audience(wave_id)
    assert (preview.count, preview.seed_count) == (5, 1)
    assert _printed(owner_conn, wave_id) == _contacts(owner_conn, one) | _seeds(owner_conn, one)


def test_a_mailing_with_no_campaign_carries_only_the_seed_with_no_business(two, owner_conn):
    (one, _), _ = two
    ensure_seed_contacts(_seed(), one)
    ensure_seed_contacts(_seed("3 Older Way"))
    with owner_conn.cursor() as cur:
        older = new_contact(cur)
    owner_conn.commit()
    assert _printed(owner_conn, _mailing({})) == {older} | _seeds(owner_conn, None)


def test_two_businesses_each_hold_a_seed_under_the_same_key(two, owner_conn):
    (one, _), (other, _) = two
    assert ensure_seed_contacts(_seed(), one).created == 1
    assert ensure_seed_contacts(_seed("2 Other Way"), other).created == 1
    assert _rows(
        owner_conn,
        "select business_id, addr_line1 from contacts where is_seed order by addr_line1",
    ) == [(one, "1 Owner Way"), (other, "2 Other Way")]


def test_seeding_again_updates_only_that_business_s_seed(two, owner_conn):
    (one, _), (other, _) = two
    ensure_seed_contacts(_seed(), one)
    ensure_seed_contacts(_seed("2 Other Way"), other)
    ensure_seed_contacts(_seed("3 Older Way"))

    report = ensure_seed_contacts(_seed("9 Moved St"), one)

    assert (report.total, report.created) == (1, 0)
    assert _rows(
        owner_conn,
        "select business_id, addr_line1 from contacts where is_seed order by addr_line1",
    ) == [(other, "2 Other Way"), (None, "3 Older Way"), (one, "9 Moved St")]
