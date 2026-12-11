"""The page checker (implementation-plan.md 5.1): each refusal, each advice, a clean
page. No database."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from domain.types import Business
from service.page_check import check_page
from tests.landing_helpers import HEADLINE, OFFER, page, side

BUSINESS = Business(
    id=uuid4(), name="Acme Plumbing", page_name="acme", phone_e164="+18185550142",
    web_address=None, licence="C36 123456", town="Burbank", created_at=datetime.now(UTC),
)


def _creative(the_page) -> dict:
    return {
        "front": side("<h1>A leak<br>will not wait.</h1>"),
        "back": side(f"<p>{OFFER}</p><p>acme.pages.example/{{{{mailer_code}}}}</p>"),
        "page": the_page,
    }


def _names(the_page, business: Business = BUSINESS) -> list[tuple[str, bool]]:
    return [(p.name, p.refuses) for p in check_page(_creative(the_page), business)]


def test_a_clean_page_has_no_problems():
    assert _names(page()) == []
    assert HEADLINE == "A leak will not wait."


def test_a_card_with_no_page_is_refused():
    assert _names(None) == [("no_page", True)]


@pytest.mark.parametrize("field", ["headline", "offer", "button_text", "next_promise"])
def test_an_empty_required_section_is_refused(field):
    assert ("missing_section", True) in _names(page(**{field: "  "}))


def test_an_action_that_is_not_one_of_the_three_is_refused():
    assert _names(page(action="book")) == [("missing_section", True)]


def test_a_call_button_needs_the_business_to_have_a_phone():
    no_phone = Business(**{**BUSINESS.__dict__, "phone_e164": None})
    assert _names(page(action="call"), no_phone) == [("no_phone", True)]
    assert _names(page(action="form"), no_phone) == []


@pytest.mark.parametrize("field, words", [
    ("headline", "Burst pipe? Call now."),
    ("offer", "$29 inspection this month."),
])
def test_a_headline_or_offer_that_is_not_the_cards_is_refused(field, words):
    assert _names(page(**{field: words})) == [("not_on_card", True)]


def test_the_cards_words_are_matched_without_regard_to_case_or_spacing():
    assert _names(page(headline="a leak  will not wait")) == []


def test_another_phone_number_is_refused_and_the_business_s_own_is_not():
    assert _names(page(next_promise="Or call 818-555-0199.")) == [("wrong_phone", True)]
    assert _names(page(next_promise="Or call (818) 555-0142.")) == []


@pytest.mark.parametrize("words", ["<b>Now</b>", "{{mailer_code}}", "Tom &amp; Son"])
def test_markup_in_a_text_field_is_refused(words):
    assert ("markup", True) in _names(page(button_text=words))
    review = {"text": words, "name": "Dana R."}
    assert ("markup", True) in _names(page(proof={"review": review}))


@pytest.mark.parametrize("colour", ["red", "#12345", "url(https://x.example)", "#fff;}", None])
def test_a_colour_that_is_not_a_plain_hex_value_is_refused(colour):
    colours = {"background": "#fff", "text": "#000000", "accent": colour}
    assert _names(page(colours=colours)) == [("bad_colour", True)]


def test_an_end_date_that_is_not_a_date_is_refused():
    assert _names(page(offer_ends="end of June")) == [("bad_date", True)]
    assert _names(page(offer_ends="2027-06-30")) == []


def test_no_proof_at_all_is_advice():
    assert _names(page(proof={})) == [("no_proof", False)]


def test_a_long_page_is_advice():
    assert _names(page(next_promise="We call you back. " * 40)) == [("long_page", False)]
