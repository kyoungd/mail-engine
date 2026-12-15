"""Stage 14 gate (implementation-plan.md 14.3 and 14.4): WHAT IS APPROVED IS WHAT PRINTS.

Approving a mailing of a campaign stores exactly the contacts that were shown and the
price for each card. Print sends those contacts, less anyone who may no longer be
mailed, plus the business's own address. Nobody else.

A STANDING INVARIANT: a contact who may not be mailed at the moment of print is never
sent a card, however it came to be so and whenever."""

import pytest

from domain.errors import ValidationError
from seams.fakes import FakePrintApi
from service.campaigns import approve_mailing, plan_cycle
from service.contacts import ensure_seed_contacts, suppress
from service.execution import execute_wave
from service.waves import (
    approve_wave,
    cancel_wave,
    create_variant,
    draft_wave,
    preview_audience,
)
from tests.cycle_helpers import CARD, contact_id, day, ready_campaign
from tests.factories import new_contact

OWNER = "owner@example.test"
SEED = {"name": "Owner", "line1": "1 Acme Way", "city": "Burbank", "state": "CA", "zip": "91505"}


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def ready(clean_db, campaigns_root, tmp_path):
    made = ready_campaign(campaigns_root, tmp_path, places=10)
    ensure_seed_contacts([SEED], made.business_id)
    return made


def _q(conn, query: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _stored(conn, wave_id) -> set:
    return {r[0] for r in _q(conn, "select contact_id from wave_audience where wave_id = %s", (wave_id,))}


def _sent(conn, wave_id) -> set:
    return {
        r[0] for r in _q(
            conn, "select contact_id from pieces where wave_id = %s and status = 'submitted'",
            (wave_id,),
        )
    }


def _approved(ready, conn):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    approve_mailing(ready.campaign_id, waves[0], OWNER, preview_audience(waves[0]).state_hash)
    return waves[0], _stored(conn, waves[0])


# --- 14.3 approval keeps the audience and the price ---------------------------------------


def test_approving_stores_exactly_the_previewed_contacts_and_the_price(ready, owner_conn):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    shown = preview_audience(waves[0])
    assert _stored(owner_conn, waves[0]) == set()
    approve_mailing(ready.campaign_id, waves[0], OWNER, shown.state_hash)

    stored = _stored(owner_conn, waves[0])
    assert len(stored) == shown.count == 11
    assert stored == {contact_id(owner_conn, n) for n in range(1, 11)} | {
        r[0] for r in _q(owner_conn, "select id from contacts where is_seed")
    }
    assert _q(
        owner_conn, "select approved_audience_count, approved_price_cents from waves where id = %s",
        (waves[0],),
    ) == [(11, 87)]
    assert _stored(owner_conn, waves[1]) == set()


def test_the_fingerprint_differs_when_only_the_price_differs(ready, owner_conn, monkeypatch):
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    shown = preview_audience(waves[0])
    monkeypatch.setenv("LOB_COST_CENTS", "95")
    dearer = preview_audience(waves[0])
    assert dearer.count == shown.count and dearer.state_hash != shown.state_hash

    with pytest.raises(ValidationError, check=lambda e: e.code == "stale_preview"):
        approve_mailing(ready.campaign_id, waves[0], OWNER, shown.state_hash)
    assert _stored(owner_conn, waves[0]) == set()
    approve_mailing(ready.campaign_id, waves[0], OWNER, dearer.state_hash)
    assert _q(
        owner_conn, "select approved_price_cents from waves where id = %s", (waves[0],)
    ) == [(95,)]


def test_a_cancelled_mailing_keeps_no_stored_audience(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    assert stored
    cancel_wave(wave_id)
    assert _stored(owner_conn, wave_id) == set()


def test_a_wave_with_no_campaign_stores_no_audience(clean_db, owner_conn):
    with owner_conn.cursor() as cur:
        for _ in range(3):
            new_contact(cur)
    owner_conn.commit()
    variant_id = create_variant("v", "hypothesis", {"copy": "A"})
    wave_id = draft_wave("w", 1, {"trade": ["plumber"]}, {str(variant_id): 1.0}, day(5))
    approve_wave(wave_id, "young")
    assert _stored(owner_conn, wave_id) == set()
    assert execute_wave(wave_id, FakePrintApi()).pieces_submitted == 3


# --- 14.4 print sends only who was approved -------------------------------------------------


def test_with_nothing_changed_print_sends_exactly_the_approved_audience(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    report = execute_wave(wave_id, FakePrintApi())
    assert _sent(owner_conn, wave_id) == stored
    assert (report.halted, report.approved_count, report.resolved_count, report.left) == (
        False, 11, 11, {},
    )
    assert report.seeds_added == 0


def test_a_contact_who_opts_out_after_approval_is_not_sent(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    gone = contact_id(owner_conn, 3)
    suppress(gone, "mail", "asked to stop after the approval")
    report = execute_wave(wave_id, FakePrintApi())
    assert _sent(owner_conn, wave_id) == stored - {gone}
    assert (report.approved_count, report.resolved_count, report.left) == (
        11, 10, {"do_not_mail": 1},
    )


def test_a_contact_added_to_the_list_after_approval_is_not_sent(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    with owner_conn.cursor() as cur:
        late = new_contact(cur, business_id=ready.business_id, segment="plumbing")
        cur.execute(
            "insert into list_members (list_id, contact_id) values (%s, %s)",
            (ready.list_id, late),
        )
    owner_conn.commit()
    assert preview_audience(wave_id).count == 12
    execute_wave(wave_id, FakePrintApi())
    assert _sent(owner_conn, wave_id) == stored


def test_a_contact_who_left_the_rule_with_no_mark_is_still_sent(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    left_the_list = contact_id(owner_conn, 4)
    _q(
        owner_conn, "delete from list_members where contact_id = %s returning 1", (left_the_list,)
    )
    assert preview_audience(wave_id).count == 10
    report = execute_wave(wave_id, FakePrintApi())
    assert _sent(owner_conn, wave_id) == stored
    assert report.left == {}


def test_a_third_of_the_audience_leaving_does_not_halt_the_mailing(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    gone = {contact_id(owner_conn, n) for n in (1, 2, 3, 4)}
    for contact in gone:
        suppress(contact, "mail", "asked to stop")
    report = execute_wave(wave_id, FakePrintApi())
    assert report.halted is False
    assert _sent(owner_conn, wave_id) == stored - gone
    assert report.left == {"do_not_mail": 4}


def test_a_killed_drop_resumes_to_the_same_set(ready, owner_conn):
    wave_id, stored = _approved(ready, owner_conn)
    printer = FakePrintApi(fail_after=4)
    with pytest.raises(RuntimeError):
        execute_wave(wave_id, printer)
    assert len(_sent(owner_conn, wave_id)) == 4

    with owner_conn.cursor() as cur:
        late = new_contact(cur, business_id=ready.business_id, segment="plumbing")
        cur.execute(
            "insert into list_members (list_id, contact_id) values (%s, %s)",
            (ready.list_id, late),
        )
    owner_conn.commit()
    printer.fail_after = None
    execute_wave(wave_id, printer)
    assert _sent(owner_conn, wave_id) == stored
    assert printer.submit_calls == 11


def test_the_business_s_own_address_added_after_approval_is_sent_and_reported(
    ready, owner_conn
):
    wave_id, stored = _approved(ready, owner_conn)
    ensure_seed_contacts(
        [SEED, {**SEED, "name": "Partner", "line1": "2 Acme Way"}], ready.business_id
    )
    seeds = {r[0] for r in _q(owner_conn, "select id from contacts where is_seed")}
    assert len(seeds) == 2
    report = execute_wave(wave_id, FakePrintApi())
    assert _sent(owner_conn, wave_id) == stored | seeds
    assert (report.approved_count, report.resolved_count, report.seeds_added) == (11, 12, 1)


def test_another_business_s_seed_is_never_added(ready, owner_conn):
    from tests.landing_helpers import new_business

    wave_id, stored = _approved(ready, owner_conn)
    ensure_seed_contacts([SEED], new_business("Bolt Electric", "bolt"))
    execute_wave(wave_id, FakePrintApi())
    assert _sent(owner_conn, wave_id) == stored


MARKS = {
    "do_not_mail": "update contacts set do_not_mail = true where id = %s",
    "address_undeliverable": "update contacts set address_undeliverable = true where id = %s",
    "suppressed": "update contacts set stage_snapshot = 'suppressed' where id = %s",
    "undeliverable": (
        "update intake_overture set deliverability = 'undeliverable', "
        "std_verified_at = now() where contact_id = %s"
    ),
}


@pytest.mark.parametrize("when", ["before the approval", "after the approval", "during the drop"])
@pytest.mark.parametrize("mark", MARKS)
def test_a_contact_who_may_not_be_mailed_is_never_sent(ready, owner_conn, mark, when):
    marked = contact_id(owner_conn, 5)

    def apply():
        _q(owner_conn, MARKS[mark] + " returning 1", (marked,))

    if when == "before the approval":
        apply()
    wave_id, stored = _approved(ready, owner_conn)
    printer = FakePrintApi()
    if when == "after the approval":
        apply()
    if when == "during the drop":
        with owner_conn.cursor() as cur:
            cur.execute(
                "select contact_id from wave_audience where wave_id = %s order by contact_id",
                (wave_id,),
            )
            order = [r[0] for r in cur.fetchall()]
        owner_conn.commit()
        printer.fail_after = min(2, order.index(marked))
        with pytest.raises(RuntimeError):
            execute_wave(wave_id, printer)
        printer.fail_after = None
        if marked in _sent(owner_conn, wave_id):
            pytest.skip("the marked contact's card had already gone when the drop died")
        apply()
    report = execute_wave(wave_id, printer)
    assert marked not in _sent(owner_conn, wave_id)
    assert _sent(owner_conn, wave_id) == stored - {marked}
    if when != "before the approval":
        assert report.left == {mark: 1}
