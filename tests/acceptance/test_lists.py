"""Stage 4 gate: lists (implementation-plan.md 4.4, 4.6, 4.11), with a fake
directory of made-up places.

Where a test deletes a contact, the delete is raw SQL and says so: no verb deletes a
contact, and the delete is the adversarial point."""

import csv
from pathlib import Path

import pytest

from domain.errors import ValidationError
from seams.directory import CLOSED, ListCriteria
from seams.fakes import FakeDirectory
from service.campaigns import create_business, create_campaign
from service.contacts import carry_refusals, load_list, suppress
from service.lists import (
    build_list,
    fetch_and_build,
    find_fetch,
    latest_list as _latest_list,
    list_report,
    record_fetch,
)
from service.waves import resolve_audience
from tests.factories import new_contact
from tests.places import phone, place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))


@pytest.fixture()
def campaign(clean_db, campaigns_root):
    return create_campaign(create_business("Acme Plumbing"), "Spring Push")


def latest_list(campaign_id):
    list_id = _latest_list(campaign_id)
    assert list_id is not None
    return list_id


def _one(conn, query: str, params: tuple = ()):
    with conn.cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        assert row is not None
        return row[0]


def _build(campaign, places, tmp_path: Path, exclude=(), release="2026-01-01.0"):
    directory = FakeDirectory(places, release=release)
    result = fetch_and_build(campaign, directory, CRITERIA, str(tmp_path / "directory"), exclude)
    return result, directory


def _business(conn, campaign_id):
    return _one(conn, "select business_id from campaigns where id = %s", (campaign_id,))


def _members(conn, list_id) -> set:
    with conn.cursor() as cur:
        cur.execute("select contact_id from list_members where list_id = %s", (list_id,))
        return {r[0] for r in cur.fetchall()}


# --- 4.6 fetches ----------------------------------------------------------------


def test_a_fetch_is_recorded_and_found_again(campaign):
    fetch_id = record_fetch("overture", "2026-01-01.0", CRITERIA.as_dict(), 12, "/x/y.jsonl")
    assert find_fetch("overture", "2026-01-01.0", CRITERIA.as_dict()) == fetch_id
    assert find_fetch("overture", "2026-02-01.0", CRITERIA.as_dict()) is None
    other = ListCriteria(("plumbing",), postcodes=("91506",))
    assert find_fetch("overture", "2026-01-01.0", other.as_dict()) is None


def test_the_order_of_the_criteria_does_not_hide_an_earlier_fetch(campaign):
    asked = ListCriteria(("plumbing", "hvac_service"), postcodes=("91505", "91506"))
    fetch_id = record_fetch("overture", "2026-01-01.0", asked.as_dict(), 1, "/x")
    again = ListCriteria(("hvac_service", "plumbing"), postcodes=("91506", "91505"))
    assert find_fetch("overture", "2026-01-01.0", again.as_dict()) == fetch_id


def test_a_second_request_reuses_the_fetch(campaign, tmp_path, owner_conn):
    directory = FakeDirectory([place(1), place(2)])
    first = fetch_and_build(campaign, directory, CRITERIA, str(tmp_path))
    second = fetch_and_build(campaign, directory, CRITERIA, str(tmp_path))
    assert len(directory.fetches) == 1
    assert (first["reused_an_earlier_fetch"], second["reused_an_earlier_fetch"]) == (False, True)
    assert _one(owner_conn, "select count(*) from list_fetches") == 1
    assert _one(owner_conn, "select count(*) from contacts") == 2
    assert first["list_id"] != second["list_id"]


# --- 4.4 the source is registered ------------------------------------------------


def test_a_directory_file_loads_and_an_unregistered_source_is_still_refused(campaign, tmp_path):
    path = tmp_path / "x.csv"
    path.write_text(
        "list_key,business_name,contact_name,trade,trades,license_class,phone,email,"
        "addr_line1,addr_line2,addr_city,addr_state,addr_zip,segment,do_not_mail\n"
        "overture-1,Made Up Co,,,,,818-555-0001,,1 A St,,Burbank,CA,91505,plumbing,\n"
    )
    assert load_list(str(path), "overture-2026-01-01.0").loaded == 1
    with pytest.raises(ValidationError) as refused:
        load_list(str(path), "yelp-2026")
    assert refused.value.code == "unknown_source"


# --- 4.6 a list ------------------------------------------------------------------


def test_a_list_holds_the_loaded_contacts(campaign, tmp_path, owner_conn):
    result, _ = _build(campaign, [place(1), place(2), place(3)], tmp_path)
    list_id = latest_list(campaign)
    assert str(list_id) == result["list_id"]
    assert len(_members(owner_conn, list_id)) == 3
    assert _one(owner_conn, "select count(*) from contacts where source = 'overture-2026-01-01.0'") == 3
    assert _one(owner_conn, "select business_id from lists where id = %s", (list_id,)) == _one(
        owner_conn, "select business_id from campaigns where id = %s", (campaign,)
    )


def test_the_directory_s_own_facts_are_kept_on_the_intake_row(campaign, tmp_path, owner_conn):
    _build(campaign, [place(1, confidence=0.77, source_licence="Apache-2.0")], tmp_path)
    with owner_conn.cursor() as cur:
        cur.execute(
            "select overture_id, category, confidence, source_licence, is_primary, segment "
            "from intake_overture"
        )
        assert cur.fetchall() == [
            ("00000000-0000-4000-8000-000000000001", "plumbing", 0.77, "Apache-2.0", True, "plumbing")
        ]


def test_a_business_already_held_under_the_same_phone_is_attached_not_duplicated(
    campaign, tmp_path, owner_conn
):
    with owner_conn.cursor() as cur:
        held = new_contact(
            cur, phone_e164=phone(1), business_name="Held Already",
            business_id=_business(owner_conn, campaign),
        )
    owner_conn.commit()
    _build(campaign, [place(1), place(2)], tmp_path)
    assert _one(owner_conn, "select count(*) from contacts") == 2
    assert held in _members(owner_conn, latest_list(campaign))
    assert _one(owner_conn, "select business_name from contacts where id = %s", (held,)) == "Held Already"


def test_a_business_loaded_by_an_earlier_fetch_is_found_not_loaded_twice(
    campaign, tmp_path, owner_conn
):
    _build(campaign, [place(1), place(2)], tmp_path)
    first = _members(owner_conn, latest_list(campaign))
    wider = ListCriteria(("plumbing",), postcodes=("91505", "91506"))
    fetch_and_build(campaign, FakeDirectory([place(1), place(2), place(3)]), wider, str(tmp_path / "d"))
    assert _one(owner_conn, "select count(*) from contacts") == 3
    assert _one(owner_conn, "select count(*) from intake_overture") == 3
    assert first < _members(owner_conn, latest_list(campaign))


def test_an_excluded_phone_is_left_out_and_counted(campaign, tmp_path, owner_conn):
    _build(campaign, [place(1), place(2), place(3)], tmp_path, exclude=("(818) 555-0002",))
    list_id = latest_list(campaign)
    report = list_report(list_id)
    assert report.excluded_by_owner == 1
    assert report.ready == 2
    with owner_conn.cursor() as cur:
        cur.execute(
            "select c.phone_e164 from list_members m join contacts c on c.id = m.contact_id "
            "where m.list_id = %s order by 1",
            (list_id,),
        )
        assert [r[0] for r in cur.fetchall()] == [phone(1), phone(3)]


def test_what_was_set_aside_is_kept_in_a_file_beside_the_fetched_file(campaign, tmp_path):
    _build(campaign, [place(1), place(2, operating_status=CLOSED), place(3, phones=())], tmp_path)
    (business_folder,) = (tmp_path / "directory").iterdir()
    (folder,) = business_folder.iterdir()
    (aside,) = folder.glob("*.set-aside.csv")
    with open(aside, newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [(r["reason"], r["name"]) for r in rows] == [
        ("closed", "Made Up Plumbing 2"), ("no_phone", "Made Up Plumbing 3"),
    ]
    assert len(list(folder.glob("*.jsonl"))) == 1


def test_the_report_s_parts_sum_to_what_was_found_with_every_reason_at_once(
    campaign, tmp_path, owner_conn
):
    carry_refusals(
        [(phone(20), None, "mail", "asked not to be mailed")], _business(owner_conn, campaign)
    )
    places = [
        place(1, operating_status=CLOSED),
        place(2, phones=()),
        place(3, street=None),
        place(4, postcode="x"),
        place(5, confidence=0.01),
        place(6, brand="Made Up Rooter"),
        place(7), place(8, phones=(phone(7),)),
        place(10),
        place(20),
        place(30), place(31), place(32),
        place(40), place(41), place(42),
    ]
    _build(campaign, places, tmp_path, exclude=(phone(10),))
    list_id = latest_list(campaign)
    with owner_conn.cursor() as cur:
        cur.execute(
            "update intake_overture set deliverability = 'undeliverable', std_verified_at = now() "
            "where phone_e164 = %s", (phone(30),),
        )
        cur.execute(
            "update intake_overture set deliverability = 'deliverable', std_verified_at = now(), "
            "delivery_point = '915051234567' where phone_e164 = any(%s)", ([phone(31), phone(32)],),
        )
    owner_conn.commit()

    report = list_report(list_id)
    assert report.found == 16
    assert report.set_aside == {
        "closed": 1, "no_phone": 1, "no_address": 1, "malformed": 1, "doubtful": 1,
        "chain": 1, "duplicate": 1,
    }
    assert report.excluded_by_owner == 1
    assert report.waiting == 0
    assert report.do_not_mail == 1
    assert report.undeliverable == 1
    assert report.shared_address == 1
    assert report.ready == 5
    assert report.found == (
        sum(report.set_aside.values()) + report.excluded_by_owner + report.waiting
        + report.do_not_mail + report.undeliverable + report.shared_address + report.ready
    )
    assert report.release == "2026-01-01.0"
    assert report.check_declined_at is None


def test_the_report_does_not_count_the_owner_s_own_seed_card(campaign, tmp_path, owner_conn):
    with owner_conn.cursor() as cur:
        cur.execute(
            "insert into contacts (seed_key, business_name, is_seed, segment) "
            "values ('seed-me', 'Me', true, 'seed')"
        )
    owner_conn.commit()
    _build(campaign, [place(1), place(2)], tmp_path)
    assert list_report(latest_list(campaign)).ready == 2


# --- the audience's `list` key ----------------------------------------------------


def test_the_list_key_selects_the_members_of_that_list_only(campaign, tmp_path, owner_conn):
    _build(campaign, [place(1), place(2)], tmp_path)
    list_id = latest_list(campaign)
    with owner_conn.cursor() as cur:
        outsider = new_contact(cur, phone_e164=phone(99))
        owner_conn.commit()
        audience = resolve_audience(cur, {"list": str(list_id)})
    assert set(audience.ids) == _members(owner_conn, list_id)
    assert outsider not in audience.ids


def test_a_member_marked_do_not_mail_is_not_in_the_list_s_audience(campaign, tmp_path, owner_conn):
    _build(campaign, [place(1), place(2)], tmp_path)
    list_id = latest_list(campaign)
    marked = _one(owner_conn, "select id from contacts where phone_e164 = %s", (phone(1),))
    suppress(marked, "mail", "asked not to be mailed")
    with owner_conn.cursor() as cur:
        audience = resolve_audience(cur, {"list": str(list_id)})
    assert marked not in audience.ids and len(audience.ids) == 1
    assert list_report(list_id).do_not_mail == 1


# --- 4.4 the tombstone ------------------------------------------------------------


def test_suppressing_a_directory_contact_writes_a_tombstone_with_its_list_key(
    campaign, tmp_path, owner_conn
):
    _build(campaign, [place(1)], tmp_path)
    contact_id = _one(owner_conn, "select id from contacts")
    suppress(contact_id, "mail", "asked not to be mailed")
    with owner_conn.cursor() as cur:
        cur.execute("select phone_e164, list_key, channel from suppression_tombstones")
        assert cur.fetchall() == [
            (phone(1), "overture-00000000-0000-4000-8000-000000000001", "mail")
        ]


@pytest.mark.parametrize("changed", [{}, {"phones": ("+18185559999",)}], ids=["same", "new-phone"])
def test_a_suppressed_directory_contact_reloaded_after_a_delete_is_still_unmailable(
    campaign, tmp_path, owner_conn, changed
):
    """The same record comes back after the contact is gone. With a new phone it is
    found by its list key alone, which is why the tombstone must carry one."""
    _build(campaign, [place(1)], tmp_path)
    contact_id = _one(owner_conn, "select id from contacts")
    suppress(contact_id, "mail", "asked not to be mailed")

    # A hard delete. No verb does this; raw SQL is the adversarial point.
    with owner_conn.cursor() as cur:
        cur.execute("delete from events where contact_id = %s", (contact_id,))
        cur.execute("delete from list_members where contact_id = %s", (contact_id,))
        cur.execute("delete from intake_overture where contact_id = %s", (contact_id,))
        cur.execute("delete from contacts where id = %s", (contact_id,))
    owner_conn.commit()

    _build(campaign, [place(1, **changed), place(2)], tmp_path, release="2026-02-01.0")
    list_id = latest_list(campaign)
    assert _one(
        owner_conn,
        "select c.do_not_mail from contacts c join intake_overture i on i.contact_id = c.id "
        "where i.list_key = 'overture-00000000-0000-4000-8000-000000000001'",
    ) is True
    report = list_report(list_id)
    assert (report.do_not_mail, report.ready) == (1, 1)


# --- 4.11 earlier refusals --------------------------------------------------------


def test_a_carried_phone_loaded_from_the_directory_is_unmailable_and_counted(
    campaign, tmp_path, owner_conn
):
    assert carry_refusals(
        [(phone(1), "cslb-123456", "mail", "do_not_mail")], _business(owner_conn, campaign)
    ) == 1
    _build(campaign, [place(1), place(2)], tmp_path)
    assert _one(owner_conn, "select do_not_mail from contacts where phone_e164 = %s", (phone(1),))
    report = list_report(latest_list(campaign))
    assert (report.do_not_mail, report.ready) == (1, 1)


def test_carrying_twice_adds_nothing(campaign, owner_conn):
    rows = [
        (phone(1), "cslb-1", "mail", "do_not_mail"),
        (phone(2), None, "voice", "asked"),
        (None, "fbn-ca-9", "mail", "asked"),
        (None, None, "mail", "nothing to key on"),
    ]
    assert carry_refusals(rows) == 3
    assert carry_refusals(rows) == 0
    assert _one(owner_conn, "select count(*) from suppression_tombstones") == 3


def test_a_contact_already_held_under_a_carried_phone_is_marked(campaign, owner_conn):
    with owner_conn.cursor() as cur:
        held = new_contact(cur, phone_e164=phone(1))
        other = new_contact(cur, phone_e164=phone(2))
    owner_conn.commit()
    carry_refusals([(phone(1), None, "mail", "do_not_mail")])
    assert _one(owner_conn, "select do_not_mail from contacts where id = %s", (held,)) is True
    assert _one(owner_conn, "select do_not_mail from contacts where id = %s", (other,)) is False
    assert _one(
        owner_conn,
        "select count(*) from events where contact_id = %s and type = 'contact.suppressed'",
        (held,),
    ) == 1


def test_a_carried_refusal_must_name_a_channel(campaign):
    with pytest.raises(ValidationError) as refused:
        carry_refusals([(phone(1), None, "all", "x")])
    assert refused.value.code == "bad_channel"


# --- refusals ---------------------------------------------------------------------


def test_a_list_needs_a_campaign_and_a_fetch(campaign):
    from uuid import uuid4

    fetch_id = record_fetch("overture", "2026-01-01.0", CRITERIA.as_dict(), 0, "/x")
    with pytest.raises(ValidationError) as refused:
        build_list(uuid4(), fetch_id)
    assert refused.value.code == "no_campaign"
    with pytest.raises(ValidationError) as refused:
        build_list(campaign, uuid4())
    assert refused.value.code == "no_fetch"
    with pytest.raises(ValidationError) as refused:
        list_report(uuid4())
    assert refused.value.code == "no_list"
