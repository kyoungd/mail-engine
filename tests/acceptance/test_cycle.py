"""Stage 6 gate: the cycle (implementation-plan.md 6.1 to 6.3, 6.6). Three mailings
of one card to one list, four weeks apart, each with the day it is read; who is left
out of the second and third; and what may not change once a mailing is approved."""

from datetime import UTC, datetime, timedelta

import pytest

from domain.errors import ValidationError
from seams.fakes import FakePrintApi
from service.campaigns import (
    approve_mailing,
    claim_page_name,
    plan_cycle,
    reschedule_mailing,
    update_business,
)
from service.execution import execute_wave
from service.ingestion import ingest_event
from service.landing import record_tap, record_visit, submit_lead
from service.lists import list_report
from service.queries import campaign_mailings, get_business, get_campaign, get_wave
from service.waves import preview_audience, resolve_audience
from tests.cycle_helpers import (
    CARD,
    contact_id,
    day,
    own_address,
    ready_campaign,
    seed_contact,
)


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def ready(clean_db, campaigns_root, tmp_path):
    return ready_campaign(campaigns_root, tmp_path)


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def _audience(conn, wave_id) -> set:
    with conn.cursor() as cur:
        ids = set(resolve_audience(cur, get_wave(wave_id).audience_rule).ids)
    conn.commit()
    return ids


def _own(conn, business_id) -> set:
    """The business's own address, which `_approve` puts on file: its card rides every
    mailing of that business, and no other business's does."""
    with conn.cursor() as cur:
        cur.execute("select id from contacts where is_seed and business_id = %s", (business_id,))
        own = {row[0] for row in cur.fetchall()}
    conn.commit()
    assert len(own) == 1
    return own


def _approve(campaign_id, wave_id) -> None:
    own_address(get_campaign(campaign_id).business_id)
    approve_mailing(campaign_id, wave_id, "young", preview_audience(wave_id).state_hash)


# --- 6.1 the calendar -----------------------------------------------------------


def test_three_drafts_with_the_right_dates_numbers_and_reading_dates(ready):
    first = day(10)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, first, 100)
    mailings = campaign_mailings(ready.campaign_id)
    assert [m.id for m in mailings] == waves
    assert [(m.number, m.status) for m in mailings] == [(1, "draft"), (2, "draft"), (3, "draft")]
    assert [m.scheduled_for for m in mailings] == [
        first, first + timedelta(weeks=4), first + timedelta(weeks=8),
    ]
    assert [m.read_on for m in mailings] == [
        first + timedelta(weeks=4, days=-1),
        first + timedelta(weeks=8, days=-1),
        first + timedelta(weeks=16),
    ]
    names = [get_wave(wave).name for wave in waves]
    assert len(set(names)) == 3 and [name[-2:] for name in names] == ["-1", "-2", "-3"]
    for wave in waves:
        assert get_wave(wave).variant_split == {str(ready.variant_id): 1.0}
    assert get_wave(waves[0]).audience_rule == {"list": str(ready.list_id), "slice": 1}
    assert get_wave(waves[1]).audience_rule == {
        "list": str(ready.list_id), "slice": 1, "fresh_in_campaign": str(ready.campaign_id),
    }


def test_planning_twice_is_refused(ready):
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    with _refused("cycle_exists"):
        plan_cycle(ready.campaign_id, ready.list_id, CARD, day(20), 100)
    assert len(campaign_mailings(ready.campaign_id)) == 3


@pytest.mark.parametrize("changed, code", [
    ({"first_date": 0}, "not_future"),
    ({"size": 0}, "bad_size"),
    ({"card_name": "no-such-card"}, "card_not_loaded"),
])
def test_a_cycle_that_cannot_be_planned_is_refused_and_drafts_nothing(ready, changed, code):
    given = {"card_name": CARD, "first_date": 10, "size": 100, **changed}
    with _refused(code):
        plan_cycle(
            ready.campaign_id, ready.list_id, given["card_name"], day(given["first_date"]),
            given["size"],
        )
    assert campaign_mailings(ready.campaign_id) == []


def test_another_campaign_s_list_is_refused(ready, campaigns_root, tmp_path):
    other = ready_campaign(
        campaigns_root, tmp_path, name="Summer Push", business_id=ready.business_id,
        first_place=20,
    )
    with _refused("no_list"):
        plan_cycle(ready.campaign_id, other.list_id, CARD, day(10), 100)


def test_a_list_over_the_size_is_kept_as_slices_and_all_three_hold_the_same_businesses(
    ready, owner_conn
):
    assert list_report(ready.list_id).ready == 6
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 4)
    report = list_report(ready.list_id)
    assert (report.ready, report.waiting) == (4, 2)
    assert report.found == 6
    audiences = [_audience(owner_conn, wave) for wave in waves]
    assert len(audiences[0]) == 4 and audiences[0] == audiences[1] == audiences[2]


def test_a_list_within_the_size_is_one_slice_with_nobody_waiting(ready):
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 6)
    report = list_report(ready.list_id)
    assert (report.ready, report.waiting) == (6, 0)


def test_a_draft_is_moved_and_the_later_ones_follow(ready):
    first = day(10)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, first, 100)
    reschedule_mailing(waves[1], first + timedelta(weeks=4, days=3))
    mailings = campaign_mailings(ready.campaign_id)
    assert [m.scheduled_for for m in mailings] == [
        first, first + timedelta(weeks=4, days=3), first + timedelta(weeks=8, days=3),
    ]
    assert [m.read_on for m in mailings] == [
        first + timedelta(weeks=4, days=-1),
        first + timedelta(weeks=8, days=2),
        first + timedelta(weeks=16, days=3),
    ]


def test_an_approved_mailing_cannot_be_moved_and_does_not_follow(ready):
    first = day(10)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, first, 100)
    _approve(ready.campaign_id, waves[1])
    with _refused("not_draft"):
        reschedule_mailing(waves[1], day(50))
    reschedule_mailing(waves[0], first + timedelta(days=1))
    assert [m.scheduled_for for m in campaign_mailings(ready.campaign_id)] == [
        first + timedelta(days=1), first + timedelta(weeks=4), first + timedelta(weeks=8, days=1),
    ]


def test_a_mailing_cannot_be_moved_into_the_past(ready):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    with _refused("not_future"):
        reschedule_mailing(waves[0], day(0))


# --- 6.2 who is left out of the second and third -----------------------------------


@pytest.fixture()
def sent(ready, owner_conn):
    """The first mailing has gone to all six; the codes by place number."""
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    _approve(ready.campaign_id, waves[0])
    execute_wave(waves[0], FakePrintApi())
    with owner_conn.cursor() as cur:
        cur.execute(
            "select c.phone_e164, p.mailer_code, p.id from pieces p "
            "join contacts c on c.id = p.contact_id where p.wave_id = %s and not c.is_seed",
            (waves[0],),
        )
        codes = {int(phone[-4:]): (code, piece) for phone, code, piece in cur.fetchall()}
    owner_conn.commit()
    return waves, codes


def test_each_of_the_three_reasons_removes_a_contact_from_the_second_mailing(
    ready, sent, owner_conn
):
    waves, codes = sent
    submit_lead(codes[1][0], "Dana", "818 555 0100", "", "", None)
    record_tap(codes[2][0])
    ingest_event(
        "lob", "piece.returned", datetime.now(UTC), {}, contact_id=contact_id(owner_conn, 3),
        piece_id=codes[3][1],
    )
    record_visit(codes[4][0], "Mozilla/5.0")

    everyone = {contact_id(owner_conn, n) for n in range(1, 7)}
    left_out = {contact_id(owner_conn, n) for n in (1, 2, 3)}
    own = _own(owner_conn, ready.business_id)
    assert _audience(owner_conn, waves[0]) == everyone | own
    assert _audience(owner_conn, waves[1]) == (everyone - left_out) | own
    assert _audience(owner_conn, waves[2]) == (everyone - left_out) | own


def test_a_visit_alone_does_not_stop_the_second_card(ready, sent, owner_conn):
    waves, codes = sent
    record_visit(codes[4][0], "Mozilla/5.0")
    assert contact_id(owner_conn, 4) in _audience(owner_conn, waves[1])
    assert len(_audience(owner_conn, waves[1]) - _own(owner_conn, ready.business_id)) == 6
    assert len(_audience(owner_conn, waves[1])) == 6 + 1


def test_an_answer_to_another_campaign_s_card_removes_nobody(
    ready, sent, owner_conn, campaigns_root, tmp_path
):
    waves, _ = sent
    other = ready_campaign(
        campaigns_root, tmp_path, name="Summer Push", business_id=ready.business_id
    )
    other_waves = plan_cycle(other.campaign_id, other.list_id, CARD, day(12), 100)
    _approve(other.campaign_id, other_waves[0])
    execute_wave(other_waves[0], FakePrintApi())
    with owner_conn.cursor() as cur:
        cur.execute(
            "select p.mailer_code from pieces p join contacts c on c.id = p.contact_id "
            "where p.wave_id = %s and not c.is_seed limit 1", (other_waves[0],),
        )
        row = cur.fetchone()
    owner_conn.commit()
    assert row is not None
    record_tap(row[0])
    own = _own(owner_conn, ready.business_id)
    assert len(_audience(owner_conn, waves[1]) - own) == 6
    assert len(_audience(owner_conn, other_waves[1]) - own) == 5
    assert own <= _audience(owner_conn, waves[1]) and own <= _audience(owner_conn, other_waves[1])


# --- 6.3 what may not change after an approval -------------------------------------


def test_the_page_name_and_the_phone_may_change_before_an_approval(ready):
    plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    update_business(ready.business_id, phone="818 555 0143")
    assert get_business(ready.business_id).phone_e164 == "+18185550143"
    claim_page_name(ready.business_id, "acme-two")
    assert get_business(ready.business_id).page_name == "acme-two"


def test_the_page_name_and_the_phone_are_frozen_by_an_approved_mailing(ready):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    _approve(ready.campaign_id, waves[0])
    with _refused("frozen_by_mailing"):
        claim_page_name(ready.business_id, "acme-two")
    with _refused("frozen_by_mailing"):
        update_business(ready.business_id, phone="818 555 0143")
    update_business(ready.business_id, phone="818 555 0142", town="Glendale")
    business = get_business(ready.business_id)
    assert (business.page_name, business.phone_e164, business.town) == (
        "acme", "+18185550142", "Glendale",
    )


# --- 6.6 the owner's own card ------------------------------------------------------


def test_the_owner_s_own_card_rides_every_mailing_outside_the_count_and_the_size(
    ready, owner_conn
):
    seed = seed_contact(owner_conn, ready.business_id)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 4)
    assert list_report(ready.list_id).ready == 4
    for wave in waves:
        audience = _audience(owner_conn, wave)
        assert seed in audience and len(audience) == 5
    preview = preview_audience(waves[0])
    assert (preview.count, preview.seed_count) == (5, 1)
    assert preview.estimated_cost_cents == 5 * 87


# --- 13.4 and 13.5 the name and the way of answering, after an approval -----------------


def test_the_business_s_name_is_frozen_by_an_approved_mailing(ready):
    from fastapi.testclient import TestClient

    from web.public import app as public_app

    name = get_business(ready.business_id).name
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    _approve(ready.campaign_id, waves[0])
    execute_wave(waves[0], FakePrintApi())
    with _refused("frozen_by_mailing"):
        update_business(ready.business_id, name="Another Name Entirely")
    assert get_business(ready.business_id).name == name
    shown = TestClient(public_app).get("/", headers={"host": "acme.pages.example"})
    assert shown.status_code == 200
    assert name in shown.text and "Another Name Entirely" not in shown.text

    update_business(ready.business_id, name=name, town="Glendale")
    assert get_business(ready.business_id).town == "Glendale"


def test_the_way_of_answering_is_frozen_by_an_approved_mailing(ready):
    from service.campaigns import set_response_mode
    from service.queries import get_campaign

    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    set_response_mode(ready.campaign_id, "both")
    set_response_mode(ready.campaign_id, "page")
    _approve(ready.campaign_id, waves[0])
    for mode in ("call", "both"):
        with _refused("frozen_by_mailing"):
            set_response_mode(ready.campaign_id, mode)
    set_response_mode(ready.campaign_id, "page")
    assert get_campaign(ready.campaign_id).response_mode == "page"


def test_another_campaign_s_approval_does_not_freeze_this_one_s_way_of_answering(
    ready, campaigns_root, tmp_path
):
    from service.campaigns import set_response_mode
    from service.queries import get_campaign

    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    _approve(ready.campaign_id, waves[0])
    later = ready_campaign(
        campaigns_root, tmp_path, name="Summer Push", business_id=ready.business_id,
        first_place=7,
    )
    set_response_mode(later.campaign_id, "both")
    assert get_campaign(later.campaign_id).response_mode == "both"
