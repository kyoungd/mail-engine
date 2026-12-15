"""Stage 15 gate (implementation-plan.md 15.2; PRD FR-6): THE OFFER CODE IS ADVICE.

A card answered by phone with no offer code can still be mailed: the owner is told
once what is lost, and the choice is in the record. What still cannot be done is a
card whose response could not reach its page."""

import pytest

from domain.errors import ValidationError
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    record_fit_check,
    set_response_mode,
)
from service.card_check import check_card
from service.cards import card_problems, load_card, write_card
from service.landing import set_lead_email
from service.queries import campaign_log
from tests.landing_helpers import page, side
from tests.landing_helpers import write_card as write_page_card

FRONT = side("<h1>A leak will not wait.</h1>")


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


def _campaign(mode: str):
    business_id = create_business("Acme Plumbing", phone="818 555 0142", town="Burbank")
    claim_page_name(business_id, "acme")
    set_lead_email(business_id, "leads@example.test")
    campaign_id = create_campaign(business_id, "Spring Push")
    record_fit_check(campaign_id, 40000, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, mode)
    return campaign_id


def test_a_phone_card_with_no_offer_code_loads_and_the_choice_is_in_the_record(
    clean_db, campaigns_root
):
    campaign_id = _campaign("call")
    write_card(
        campaign_id, "no-code", FRONT, side("<p>Call (818) 555-0142 today.</p>"), {"size": "6x9"}
    )
    (problem,) = card_problems(campaign_id, "no-code")
    assert (problem.name, problem.refuses) == ("no_offer_code", False)
    assert "cannot be told" in problem.detail

    assert load_card(campaign_id, "no-code") is not None
    (entry,) = campaign_log(campaign_id)
    assert (entry.action, entry.detail) == (
        "loaded_over_advice", {"card_name": "no-code", "advice": ["no_offer_code"]},
    )


def test_a_phone_card_with_its_offer_code_loads_with_nothing_in_the_record(
    clean_db, campaigns_root
):
    campaign_id = _campaign("call")
    write_card(
        campaign_id, "with-code", FRONT,
        side("<p>Call (818) 555-0142 and mention LEAK49.</p>"),
        {"size": "6x9", "offer_code": "LEAK49"},
    )
    assert card_problems(campaign_id, "with-code") == []
    load_card(campaign_id, "with-code")
    assert campaign_log(campaign_id) == []


def test_an_offer_code_that_is_named_and_not_printed_is_still_refused(clean_db, campaigns_root):
    """That is a broken card, not the owner's choice: it claims a code nobody can read."""
    campaign_id = _campaign("call")
    write_card(
        campaign_id, "unprinted", FRONT, side("<p>Call (818) 555-0142 today.</p>"),
        {"size": "6x9", "offer_code": "LEAK49"},
    )
    with pytest.raises(ValidationError, check=lambda e: e.code == "card_refused"):
        load_card(campaign_id, "unprinted")


def test_a_card_answered_either_way_with_no_offer_code_loads_over_the_advice(
    clean_db, campaigns_root
):
    campaign_id = _campaign("both")
    write_page_card(campaigns_root, campaign_id, "acme.pages.example", page())
    load_card(campaign_id, "headline-led")
    assert [e.detail["advice"] for e in campaign_log(campaign_id)] == [["no_offer_code"]]


@pytest.mark.parametrize("mode", ["page", "both"])
def test_a_page_card_whose_back_does_not_carry_the_code_is_still_refused(
    clean_db, campaigns_root, mode
):
    campaign_id = _campaign(mode)
    write_card(
        campaign_id, "no-address", FRONT, side("<p>See acme.pages.example</p>"),
        {"size": "6x9", "qr": {"side": "back", "width_in": 1.2, "x_in": 0.6, "y_in": 4.4}},
    )
    refusing = {p.name for p in card_problems(campaign_id, "no-address") if p.refuses}
    assert "no_mailer_code" in refusing
    with pytest.raises(ValidationError, check=lambda e: e.code == "card_refused"):
        load_card(campaign_id, "no-address")


def test_the_checker_reports_the_missing_code_as_advice_for_phone_and_either():
    card = {"front": FRONT, "back": side("<p>Call us.</p>"), "size": "6x9"}
    for mode in ("call", "both"):
        found = {p.name: p.refuses for p in check_card(card, mode)}
        assert found.get("no_offer_code") is False
    assert "no_offer_code" not in {p.name for p in check_card(card, "page")}
