"""Stage 5 gate: what a landing page records (implementation-plan.md 5.4). Every verb
looks its code up in the pieces of a sent mailing; an unknown code writes nothing. The
stop request is a public way to write a do-not-contact mark, so it is proved here to
work only with a card's code, and to survive deletion of the contact."""

import pytest
from fastapi.testclient import TestClient

from config.params import LEADS_PER_CODE
from domain.errors import ValidationError
from seams.fakes import FakeMailer
from service.cards import load_card
from service.landing import (
    STOP_REASON,
    record_tap,
    record_visit,
    request_stop,
    set_lead_email,
    submit_lead,
)
from service.queries import get_business, list_orphans
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    set_customer_worth,
    set_question,
    set_response_mode,
)
from service.waves import resolve_audience
from tests.landing_helpers import mail_a_campaign, page, write_card


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def mailed(clean_db, campaigns_root, owner_conn):
    return mail_a_campaign(campaigns_root, owner_conn)


def _rows(conn, query: str, params: tuple = ()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _landing_events(conn) -> list[tuple]:
    return _rows(
        conn,
        "select e.type, e.contact_id, p.mailer_code from events e "
        "join pieces p on p.id = e.piece_id where e.source = 'landing' order by e.id",
    )


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def test_the_form_on_the_private_site_sets_the_lead_email(clean_db):
    from web.api import app

    business_id = create_business("Acme Plumbing")
    response = TestClient(app).post(
        f"/businesses/{business_id}/lead-email", data={"email": " owner@acme.example "},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_business(business_id).lead_email == "owner@acme.example"
    with _refused("bad_email"):
        set_lead_email(business_id, "not an address")


def test_a_page_with_a_form_is_refused_at_load_until_there_is_a_lead_email(
    clean_db, campaigns_root
):
    business_id = create_business("Acme Plumbing", phone="818 555 0142")
    claim_page_name(business_id, "acme")
    campaign_id = create_campaign(business_id, "Spring Push")
    set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "page")
    set_customer_worth(campaign_id, 40000)
    write_card(campaigns_root, campaign_id, "acme.pages.example", page(action="form"))
    with _refused("no_lead_email"):
        load_card(campaign_id, "headline-led")
    set_lead_email(business_id, "owner@acme.example")
    assert load_card(campaign_id, "headline-led") is not None


def test_a_visit_and_a_tap_are_events_on_the_right_piece_and_contact(mailed, owner_conn):
    record_visit(mailed.codes[1], "Mozilla/5.0")
    record_tap(mailed.codes[1].upper())
    assert _landing_events(owner_conn) == [
        ("page.visit", mailed.contact_ids[1], mailed.codes[1]),
        ("page.cta_click", mailed.contact_ids[1], mailed.codes[1]),
    ]
    assert list_orphans() == []


def test_an_unknown_code_writes_nothing(mailed, owner_conn):
    mailer = FakeMailer()
    record_visit("nosuchcode", "Mozilla/5.0")
    record_tap("nosuchcode")
    submit_lead("nosuchcode", "Dana", "818 555 0100", "", "", mailer)
    request_stop("nosuchcode")
    assert _rows(owner_conn, "select count(*) from events where source = 'landing'") == [(0,)]
    assert _rows(owner_conn, "select count(*) from leads") == [(0,)]
    assert _rows(owner_conn, "select count(*) from contacts where do_not_mail") == [(0,)]
    assert _rows(owner_conn, "select count(*) from suppression_tombstones") == [(0,)]
    assert mailer.sent == []
    assert list_orphans() == []


def test_a_lead_makes_a_row_an_event_and_one_email(mailed, owner_conn):
    mailer = FakeMailer()
    submit_lead(mailed.codes[0], " Dana R. ", "818 555 0100", "Kitchen tap drips", "", mailer)
    assert _rows(
        owner_conn,
        "select contact_id, campaign_id, business_id, name, phone, message, "
        "emailed_at is not null from leads",
    ) == [(
        mailed.contact_ids[0], mailed.campaign_id, mailed.business_id, "Dana R.",
        "818 555 0100", "Kitchen tap drips", True,
    )]
    assert _landing_events(owner_conn) == [
        ("page.form_submitted", mailed.contact_ids[0], mailed.codes[0])
    ]
    ((to, subject, body),) = mailer.sent
    assert to == "leads@acme.example"
    assert "Dana R." in subject and "Acme Plumbing" in subject
    assert "818 555 0100" in body and "Kitchen tap drips" in body


def test_a_lead_needs_a_name_and_a_phone(mailed, owner_conn):
    with _refused("bad_lead"):
        submit_lead(mailed.codes[0], "Dana", "  ", "", "", FakeMailer())
    assert _rows(owner_conn, "select count(*) from leads") == [(0,)]


def test_a_trapped_lead_makes_nothing(mailed, owner_conn):
    mailer = FakeMailer()
    submit_lead(mailed.codes[0], "Dana", "818 555 0100", "", "http://spam.example", mailer)
    assert _rows(owner_conn, "select count(*) from leads") == [(0,)]
    assert _landing_events(owner_conn) == []
    assert mailer.sent == []


def test_the_sixth_lead_from_one_code_is_dropped(mailed, owner_conn):
    mailer = FakeMailer()
    for n in range(LEADS_PER_CODE + 1):
        submit_lead(mailed.codes[0], f"Dana {n}", "818 555 0100", "", "", mailer)
    submit_lead(mailed.codes[1], "Lee", "818 555 0101", "", "", mailer)
    assert LEADS_PER_CODE == 5
    assert _rows(owner_conn, "select count(*) from leads") == [(6,)]
    assert len(mailer.sent) == 6
    assert len(_landing_events(owner_conn)) == 6


def test_a_failed_email_leaves_the_lead_in_place_and_not_marked_emailed(mailed, owner_conn):
    submit_lead(mailed.codes[0], "Dana", "818 555 0100", "", "", FakeMailer(fail=True))
    submit_lead(mailed.codes[1], "Lee", "818 555 0101", "", "", None)
    assert _rows(owner_conn, "select name, emailed_at from leads order by name") == [
        ("Dana", None), ("Lee", None),
    ]


def test_a_stop_marks_the_business_do_not_mail_and_leaves_it_out_of_the_next_audience(
    mailed, owner_conn
):
    request_stop(mailed.codes[0])
    assert _rows(
        owner_conn, "select id from contacts where do_not_mail order by id"
    ) == [(mailed.contact_ids[0],)]
    assert _rows(
        owner_conn,
        "select payload->>'reason' from events where type = 'contact.suppressed'",
    ) == [(STOP_REASON,)]
    with owner_conn.cursor() as cur:
        audience = resolve_audience(cur, {"trade": ["plumber"]}, mailed.business_id)
    owner_conn.commit()
    assert audience.ids == [mailed.contact_ids[1]]


def test_the_mark_survives_deletion_of_the_contact(mailed, owner_conn):
    (phone,) = _rows(
        owner_conn, "update contacts set phone_e164 = '+18185550177' where id = %s "
        "returning phone_e164", (mailed.contact_ids[0],),
    )[0]
    request_stop(mailed.codes[0])
    contact = mailed.contact_ids[0]
    for table in ("leads", "events", "pieces", "wave_audience", "intake_cslb_ca"):
        _rows(owner_conn, f"delete from {table} where contact_id = %s returning 1", (contact,))
    _rows(owner_conn, "delete from contacts where id = %s returning 1", (contact,))
    assert _rows(
        owner_conn,
        "select channel from suppression_tombstones where phone_e164 = %s", (phone,),
    ) == [("mail",)]
