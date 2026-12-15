"""Stage 2 gate: a card in a campaign's folder becomes a variant
(implementation-plan.md 2.4, 2.5). A card is named, never addressed by a path; it is
checked with the campaign's response mode; a refused card creates nothing."""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from domain.errors import ValidationError
from seams.card_renderer import RenderResult
from seams.fakes import FakeRenderer
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    set_customer_worth,
    set_question,
    set_response_mode,
)
from service.cards import card_problems, load_card, page_problems
from service.queries import get_campaign, get_variant, list_variants
from service.waves import approve_wave, draft_wave, preview_audience
from tests.factories import new_contact

QUESTION = "Does a free estimate beat $50 off?"
QR = {"side": "back", "width_in": 1.2, "x_in": 0.6, "y_in": 4.4}


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def _side(inner: str) -> str:
    return (
        "<html><body style='margin:0;width:9.25in;height:6.25in;"
        f"font-family:Helvetica,Arial,sans-serif;font-size:18pt'>{inner}</body></html>"
    )


PAGE_BACK = _side("<p>See it: acme.pages.example/{{mailer_code}}</p>")
CALL_BACK = _side("<p>Call (555) 555-0100 and mention code ESTIMATE.</p>")


def _campaign(mode: str = "page", business: str = "Acme Plumbing", name: str = "Spring Push",
              page_name: str | None = "acme"):
    business_id = create_business(business, phone="818 555 0142")
    if page_name:
        claim_page_name(business_id, page_name)
    campaign_id = create_campaign(business_id, name)
    set_question(campaign_id, QUESTION)
    set_response_mode(campaign_id, mode)
    set_customer_worth(campaign_id, 40000)
    return campaign_id


PAGE = {
    "headline": "A leak will not wait.",
    "offer": "A leak will not wait.",
    "offer_ends": None,
    "action": "call",
    "button_text": "Call now",
    "next_promise": "We answer from 8 to 5 on weekdays.",
    "proof": {"licence": "C36 123456"},
    "colours": {"background": "#ffffff", "text": "#1a1a1a", "accent": "#0b5cad"},
}
NO_PAGE = {}


def _write_card(campaigns_root: Path, campaign_id, card_name: str = "headline-led", *,
                front: str | None = None, back: str = PAGE_BACK, meta: dict | None = None,
                page: dict | None = None) -> Path:
    folder = campaigns_root / get_campaign(campaign_id).folder / "cards" / card_name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "front.html").write_text(front or _side("<h1>A leak will not wait.</h1>"))
    (folder / "back.html").write_text(back)
    (folder / "variant.json").write_text(json.dumps(
        {"size": "6x9", "mail_type": "usps_first_class", "qr": QR} if meta is None else meta
    ))
    if page is None and get_campaign(campaign_id).response_mode in ("page", "both"):
        words = " ".join(re.sub(r"<[^>]+>", " ", front or PAGE["headline"]).split())
        page = {**PAGE, "headline": words, "offer": words}
    if page:
        (folder / "page.json").write_text(json.dumps(page))
    return folder


# --- a clean card ---------------------------------------------------------------


def test_a_clean_card_becomes_a_variant_in_the_campaign(clean_db, campaigns_root, owner_conn):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)

    assert card_problems(campaign_id, "headline-led") == []
    variant_id = load_card(campaign_id, "headline-led")

    variant = get_variant(variant_id)
    assert variant.creative["front"] == _side("<h1>A leak will not wait.</h1>")
    assert variant.creative["back"] == PAGE_BACK
    assert variant.creative["size"] == "6x9"
    assert variant.creative["mail_type"] == "usps_first_class"
    assert variant.creative["qr"] == QR
    with owner_conn.cursor() as cur:
        cur.execute("select campaign_id from variants where id = %s", (variant_id,))
        assert cur.fetchone() == (campaign_id,)


def test_checking_a_card_writes_nothing(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    card_problems(campaign_id, "headline-led")
    assert list_variants() == []


def test_the_hypothesis_is_the_cards_own_or_the_campaigns_question(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id, "plain")
    _write_card(campaigns_root, campaign_id, "own", meta={
        "size": "6x9", "qr": QR, "hypothesis": "A headline about leaks beats one about price.",
    })
    assert get_variant(load_card(campaign_id, "plain")).hypothesis == QUESTION
    assert get_variant(load_card(campaign_id, "own")).hypothesis == (
        "A headline about leaks beats one about price."
    )


def test_the_landing_address_is_set_from_the_business_not_the_card(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id, meta={
        "size": "6x9", "qr": QR, "landing_url": "https://elsewhere.example/{{mailer_code}}",
    })
    creative = get_variant(load_card(campaign_id, "headline-led")).creative
    assert creative["landing_url"] == "https://acme.pages.example/{{mailer_code}}"


def test_a_page_file_is_carried_with_the_card(clean_db, campaigns_root):
    campaign_id = _campaign()
    page = {**PAGE, "button_text": "Book a free estimate"}
    _write_card(campaigns_root, campaign_id, page=page)
    creative = get_variant(load_card(campaign_id, "headline-led")).creative
    assert creative["page"] == page


def test_a_call_card_needs_no_page_name_and_gets_no_landing_address(clean_db, campaigns_root):
    campaign_id = _campaign("call", page_name=None)
    _write_card(campaigns_root, campaign_id, back=CALL_BACK,
                meta={"size": "6x9", "offer_code": "ESTIMATE"})
    creative = get_variant(load_card(campaign_id, "headline-led")).creative
    assert creative["offer_code"] == "ESTIMATE"
    assert "landing_url" not in creative


# --- refusals -------------------------------------------------------------------


def test_a_refused_card_creates_nothing_and_names_every_problem(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(
        campaigns_root, campaign_id,
        front=_side("<script>a()</script><h1>A leak will not wait.</h1>"),
        back=_side("<p>Hi {{first_name}}. Call us.</p>"),
    )
    with pytest.raises(ValidationError) as refusal:
        load_card(campaign_id, "headline-led")
    assert refusal.value.code == "card_refused"
    for name in ("active_content", "unknown_merge_variable", "no_mailer_code"):
        assert name in str(refusal.value)
    assert list_variants() == []


def test_the_card_is_checked_with_the_campaigns_response_mode(clean_db, campaigns_root):
    campaign_id = _campaign("call", page_name=None)
    _write_card(campaigns_root, campaign_id, back=PAGE_BACK, meta={"size": "6x9"})
    assert [(p.name, p.refuses) for p in card_problems(campaign_id, "headline-led")] == [
        ("no_offer_code", False)
    ]
    assert load_card(campaign_id, "headline-led") is not None


def test_advice_is_returned_and_does_not_block(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id, back=_side(
        "<p>acme.pages.example/{{mailer_code}}</p><p style='font-size:9pt'>Lic. 000000</p>"
    ))
    problems = card_problems(campaign_id, "headline-led")
    assert [(p.name, p.refuses) for p in problems] == [("type_too_small", False)]
    assert load_card(campaign_id, "headline-led") is not None


@pytest.mark.parametrize("missing", ["front.html", "back.html", "variant.json"])
def test_a_missing_file_is_refused(clean_db, campaigns_root, missing):
    campaign_id = _campaign()
    (_write_card(campaigns_root, campaign_id) / missing).unlink()
    with _refused("missing_file"):
        card_problems(campaign_id, "headline-led")
    with _refused("missing_file"):
        load_card(campaign_id, "headline-led")
    assert list_variants() == []


def test_a_card_that_does_not_exist_is_refused(clean_db):
    with _refused("no_card"):
        load_card(_campaign(), "headline-led")


@pytest.mark.parametrize("card_name", ["../x", "a/b", "", "Headline Led", ".hidden"])
def test_a_card_name_that_is_not_a_plain_name_is_refused(clean_db, campaigns_root, card_name):
    campaign_id = _campaign()
    outside = campaigns_root / get_campaign(campaign_id).folder / "x"
    outside.mkdir()
    for file in ("front.html", "back.html"):
        (outside / file).write_text(PAGE_BACK)
    (outside / "variant.json").write_text(json.dumps({"size": "6x9", "qr": QR}))
    with _refused("bad_card_name"):
        card_problems(campaign_id, card_name)
    with _refused("bad_card_name"):
        load_card(campaign_id, card_name)
    assert list_variants() == []


@pytest.mark.parametrize("mode", ["page", "both"])
def test_a_page_campaign_needs_the_business_to_hold_a_page_name(clean_db, campaigns_root, mode):
    campaign_id = _campaign(mode, page_name=None)
    _write_card(campaigns_root, campaign_id,
                back=_side("<p>acme.pages.example/{{mailer_code}} code ESTIMATE</p>"),
                meta={"size": "6x9", "qr": QR, "offer_code": "ESTIMATE"})
    with _refused("no_page_name"):
        load_card(campaign_id, "headline-led")
    assert list_variants() == []


@pytest.mark.parametrize(
    "printed",
    [
        "othersite.example/{{mailer_code}}",
        "acme.pages.example.evil.example/{{mailer_code}}",
        "other.pages.example/{{mailer_code}}",
        "pages.example/{{mailer_code}}",
    ],
)
def test_a_back_printed_with_another_sites_address_is_refused(clean_db, campaigns_root, printed):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id, back=_side(f"<p>See it: {printed}</p>"))
    with _refused("wrong_address"):
        load_card(campaign_id, "headline-led")
    assert list_variants() == []


def test_an_unset_landing_domain_is_an_error_not_a_default(clean_db, campaigns_root, monkeypatch):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    monkeypatch.delenv("LANDING_DOMAIN")
    with pytest.raises(RuntimeError, match="LANDING_DOMAIN"):
        load_card(campaign_id, "headline-led")
    assert list_variants() == []


def test_an_unknown_campaign_is_refused(clean_db):
    from uuid import uuid4

    with _refused("no_campaign"):
        card_problems(uuid4(), "headline-led")
    with _refused("no_campaign"):
        load_card(uuid4(), "headline-led")


def test_a_campaign_with_no_question_takes_no_card(clean_db, campaigns_root):
    business_id = create_business("Acme Plumbing")
    claim_page_name(business_id, "acme")
    campaign_id = create_campaign(business_id, "Spring Push")
    set_response_mode(campaign_id, "page")
    _write_card(campaigns_root, campaign_id)
    with _refused("no_hypothesis"):
        load_card(campaign_id, "headline-led")


# --- loading again --------------------------------------------------------------


def test_a_second_load_replaces_the_first(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    first = load_card(campaign_id, "headline-led")
    _write_card(campaigns_root, campaign_id, front=_side("<h1>Stop the drip today.</h1>"))
    second = load_card(campaign_id, "headline-led")
    assert second == first
    assert len(list_variants()) == 1
    assert get_variant(first).creative["front"] == _side("<h1>Stop the drip today.</h1>")


def test_a_load_after_approval_is_refused_and_changes_nothing(clean_db, campaigns_root, owner_conn):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    variant_id = load_card(campaign_id, "headline-led")
    with owner_conn.cursor() as cur:
        cur.execute("select business_id from campaigns where id = %s", (campaign_id,))
        (business_id,) = cur.fetchone()
        for _ in range(3):
            new_contact(cur, trade="plumber", segment="plumber-CA", business_id=business_id)
    owner_conn.commit()
    wave_id = draft_wave(
        "spring-1", 1, {"trade": ["plumber"]}, {str(variant_id): 1.0},
        datetime.now(UTC).date() + timedelta(days=5), campaign_id=campaign_id,
    )
    approve_wave(wave_id, "young", preview_audience(wave_id).state_hash)

    _write_card(campaigns_root, campaign_id, front=_side("<h1>Stop the drip today.</h1>"))
    with _refused("card_frozen"):
        load_card(campaign_id, "headline-led")
    assert get_variant(variant_id).creative["front"] == _side("<h1>A leak will not wait.</h1>")


def test_two_campaigns_may_each_hold_a_card_of_the_same_name(clean_db, campaigns_root):
    spring = _campaign(name="Spring Push")
    business_id = get_campaign(spring).business_id
    summer = create_campaign(business_id, "Summer Push")
    set_question(summer, QUESTION)
    set_response_mode(summer, "page")
    set_customer_worth(summer, 40000)
    _write_card(campaigns_root, spring)
    _write_card(campaigns_root, summer)
    assert load_card(spring, "headline-led") != load_card(summer, "headline-led")


def test_two_businesses_with_the_same_campaign_and_card_names_do_not_collide(
    clean_db, campaigns_root
):
    first = _campaign(business="Acme Plumbing", page_name="acme")
    second = _campaign(business="Acme Plumbing", page_name="acme-two")
    _write_card(campaigns_root, first)
    _write_card(campaigns_root, second,
                back=_side("<p>See it: acme-two.pages.example/{{mailer_code}}</p>"))
    first_variant = get_variant(load_card(first, "headline-led"))
    second_variant = get_variant(load_card(second, "headline-led"))
    assert first_variant.id != second_variant.id
    assert first_variant.name != second_variant.name
    assert first_variant.name.endswith("-spring-push-headline-led")


# --- 2.5 a rendered card --------------------------------------------------------


def test_an_overflowing_side_is_advice_and_names_the_side(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    renderer = FakeRenderer({
        _side("<h1>A leak will not wait.</h1>"): RenderResult(png=b"front", overflows=False),
        PAGE_BACK: RenderResult(png=b"back", overflows=True),
    })
    problems = card_problems(campaign_id, "headline-led", renderer)
    assert [(p.name, p.side, p.refuses) for p in problems] == [("overflow", "back", False)]
    assert [(width, height) for _, width, height in renderer.calls] == [(9.25, 6.25)] * 2
    assert load_card(campaign_id, "headline-led", renderer) is not None


def test_a_refused_card_is_never_handed_to_the_renderer(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id,
                front=_side("<script>a()</script><h1>A leak will not wait.</h1>"))
    renderer = FakeRenderer({})
    assert any(p.refuses for p in card_problems(campaign_id, "headline-led", renderer))
    with _refused("card_refused"):
        load_card(campaign_id, "headline-led", renderer)
    assert renderer.calls == []


def test_without_a_renderer_nothing_is_rendered_and_overflow_is_not_judged(
    clean_db, campaigns_root
):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    assert "overflow" not in [p.name for p in card_problems(campaign_id, "headline-led")]


@pytest.mark.parametrize("mode", ["page", "both"])
def test_a_page_campaign_s_card_with_no_page_is_refused_at_load_and_not_at_design(
    clean_db, campaigns_root, mode
):
    campaign_id = _campaign(mode)
    _write_card(
        campaigns_root, campaign_id, page=NO_PAGE,
        back=_side("<p>See it: acme.pages.example/{{mailer_code}} code ESTIMATE</p>"),
        meta={"size": "6x9", "qr": QR, "offer_code": "ESTIMATE"},
    )
    assert card_problems(campaign_id, "headline-led") == []
    with _refused("no_page"):
        load_card(campaign_id, "headline-led")
    assert list_variants() == []


def test_a_page_the_checker_refuses_is_refused_at_load_with_its_problems(
    clean_db, campaigns_root
):
    campaign_id = _campaign()
    page = {**PAGE, "headline": "Burst pipe? Call 818-555-0199", "colours": {}}
    assert PAGE["offer"] == PAGE["headline"]
    _write_card(campaigns_root, campaign_id, page=page)
    assert card_problems(campaign_id, "headline-led") == []
    assert {p.name for p in page_problems(campaign_id, "headline-led") if p.refuses} == {
        "not_on_card", "wrong_phone", "bad_colour",
    }
    with pytest.raises(ValidationError) as refusal:
        load_card(campaign_id, "headline-led")
    assert refusal.value.code == "page_refused"
    for name in ("not_on_card", "wrong_phone", "bad_colour"):
        assert name in str(refusal.value)
    assert list_variants() == []


def test_a_page_campaign_s_card_with_a_clean_page_loads(clean_db, campaigns_root):
    campaign_id = _campaign()
    _write_card(campaigns_root, campaign_id)
    assert page_problems(campaign_id, "headline-led") == []
    page = get_variant(load_card(campaign_id, "headline-led")).creative["page"]
    assert page == {**PAGE, "offer": "A leak will not wait."}
