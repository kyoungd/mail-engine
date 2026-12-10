"""Stage 3 gate: the designer (implementation-plan.md 3.7), with a scripted model.
A card comes back through `submit_card`, is written to the campaign's folder and
checked; a refused card is sent back with its problems, a capped number of times."""

import json

import pytest

from domain.errors import ValidationError
from domain.types import ToolCall
from guide.designer import MAX_TRIES, SUBMIT, design_card, designer_instructions
from guide.tools import Context
from seams.card_renderer import RenderResult
from seams.fakes import FakeModel, FakeRenderer, FakeReply
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    record_fit_check,
    set_response_mode,
)
from service.queries import get_campaign, list_variants


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


def _side(inner: str) -> str:
    return (
        "<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt'>"
        f"{inner}</body></html>"
    )


FRONT = _side("<h1>A leak will not wait.</h1>")
GOOD_BACK = _side("<p>See it: acme.pages.example/{{mailer_code}}</p>")


def _submit(call_id: str = "s1", **overrides) -> ToolCall:
    given = {
        "front_html": FRONT, "back_html": GOOD_BACK, "offer_code": None,
        "qr_x_in": 7.3, "qr_y_in": 0.6, "qr_width_in": 1.3,
        "reasons": "One headline about the leak, the offer on the back.",
        "overrules": [],
    }
    given.update(overrides)
    return ToolCall(id=call_id, name="submit_card", input=given)


def _context(mode: str = "page", question: bool = True, page_name: str | None = "acme") -> Context:
    business_id = create_business("Acme Plumbing", phone="818 555 0142", town="Burbank")
    if page_name:
        claim_page_name(business_id, page_name)
    campaign_id = create_campaign(business_id, "Spring Push")
    if question:
        record_fit_check(campaign_id, 40000, "Does a $49 inspection pay?")
    if mode:
        set_response_mode(campaign_id, mode)
    return Context(campaign_id=campaign_id, business_id=business_id, piece_cents=87)


def _card_folder(campaigns_root, context: Context, card_name: str = "headline-led"):
    return campaigns_root / get_campaign(context.campaign_id).folder / "cards" / card_name


def test_a_clean_first_attempt_is_written_and_returned_with_its_reasons(clean_db, campaigns_root):
    context = _context()
    model = FakeModel([FakeReply("", [_submit()])])
    result = design_card(context, "A headline about leaks.", "headline-led", model)

    assert result.refused is False
    assert result.attempts == 1
    assert result.problems == []
    assert result.reasons == "One headline about the leak, the offer on the back."
    folder = _card_folder(campaigns_root, context)
    assert (folder / "front.html").read_text() == FRONT
    assert (folder / "back.html").read_text() == GOOD_BACK
    meta = json.loads((folder / "variant.json").read_text())
    assert meta["size"] == "6x9"
    assert meta["qr"] == {"side": "back", "width_in": 1.3, "x_in": 7.3, "y_in": 0.6}
    assert "offer_code" not in meta
    assert list_variants() == []


def test_the_designer_is_given_its_rules_the_layouts_the_facts_and_the_brief(clean_db):
    context = _context()
    model = FakeModel([FakeReply("", [_submit()])])
    design_card(context, "A headline about leaks.", "headline-led", model)

    system, turns, tools = model.sent[0]
    assert system == designer_instructions()
    assert "card_design_rules" in system
    assert 'starting_layout name="headline-led"' in system
    assert 'starting_layout name="offer-led"' in system
    assert tools == [SUBMIT]
    (first,) = turns
    assert "<brief>\nA headline about leaks.\n</brief>" in first.text
    assert "acme.pages.example/{{mailer_code}}" in first.text
    assert "+18185550142" in first.text
    assert "Does a $49 inspection pay?" in first.text
    assert "A headline about leaks." not in system


def test_a_refused_first_attempt_is_retried_with_the_problems_quoted(clean_db, campaigns_root):
    context = _context()
    bad = _submit("s1", back_html=_side("<p>Hi {{first_name}}. Call us.</p>"))
    model = FakeModel([FakeReply("", [bad]), FakeReply("", [_submit("s2")])])
    result = design_card(context, "A headline about leaks.", "headline-led", model)

    assert result.refused is False
    assert result.attempts == 2
    _, turns, _ = model.sent[1]
    assert [turn.role for turn in turns] == ["owner", "guide", "tool"]
    (sent_back,) = turns[2].results
    assert sent_back.call_id == "s1"
    assert sent_back.is_error
    assert "unknown_merge_variable" in sent_back.content
    assert "no_mailer_code" in sent_back.content
    assert (_card_folder(campaigns_root, context) / "back.html").read_text() == GOOD_BACK


def test_a_back_that_prints_another_address_is_sent_back(clean_db):
    context = _context()
    wrong = _submit("s1", back_html=_side("<p>othersite.example/{{mailer_code}}</p>"))
    model = FakeModel([FakeReply("", [wrong]), FakeReply("", [_submit("s2")])])
    result = design_card(context, "brief", "headline-led", model)
    assert result.attempts == 2
    assert "wrong_address" in model.sent[1][1][2].results[0].content


def test_the_tries_are_capped_and_the_folder_holds_the_last_attempt(clean_db, campaigns_root):
    context = _context()
    backs = [_side(f"<p>attempt {n}, no address</p>") for n in range(MAX_TRIES)]
    model = FakeModel([
        FakeReply("", [_submit(f"s{n}", back_html=back)]) for n, back in enumerate(backs)
    ])
    result = design_card(context, "brief", "headline-led", model)

    assert result.refused is True
    assert result.attempts == MAX_TRIES
    assert len(model.sent) == MAX_TRIES
    assert any(p.name == "no_mailer_code" for p in result.problems)
    assert (_card_folder(campaigns_root, context) / "back.html").read_text() == backs[-1]


def test_advice_is_passed_up_and_causes_no_retry(clean_db):
    context = _context()
    small = _submit(back_html=_side(
        "<p>acme.pages.example/{{mailer_code}}</p><p style='font-size:9pt'>Lic. 000000</p>"
    ))
    model = FakeModel([FakeReply("", [small])])
    result = design_card(context, "brief", "headline-led", model)
    assert result.refused is False
    assert result.attempts == 1
    assert [(p.name, p.refuses) for p in result.problems] == [("type_too_small", False)]


def test_an_overflow_is_advice_from_the_renderer(clean_db):
    context = _context()
    renderer = FakeRenderer({GOOD_BACK: RenderResult(png=b"", overflows=True)})
    model = FakeModel([FakeReply("", [_submit()])])
    result = design_card(context, "brief", "headline-led", model, renderer)
    assert [(p.name, p.side) for p in result.problems] == [("overflow", "back")]
    assert result.refused is False


def test_an_overrule_in_the_brief_is_written_into_the_cards_record(clean_db, campaigns_root):
    context = _context()
    model = FakeModel([FakeReply("", [_submit(overrules=["Two offers, as the owner insisted."])])])
    design_card(context, "Put both offers on it, I insist.", "headline-led", model)
    meta = json.loads((_card_folder(campaigns_root, context) / "variant.json").read_text())
    assert meta["overrules"] == ["Two offers, as the owner insisted."]


def test_a_call_card_carries_its_offer_code_and_no_qr(clean_db, campaigns_root):
    context = _context("call", page_name=None)
    call_card = _submit(
        back_html=_side("<p>Call (818) 555-0142 and mention code DRAIN.</p>"),
        offer_code="DRAIN", qr_x_in=None, qr_y_in=None, qr_width_in=None,
    )
    model = FakeModel([FakeReply("", [call_card])])
    result = design_card(context, "brief", "headline-led", model)
    assert result.refused is False
    meta = json.loads((_card_folder(campaigns_root, context) / "variant.json").read_text())
    assert meta["offer_code"] == "DRAIN"
    assert "qr" not in meta
    assert "answered by phone" in model.sent[0][1][0].text


def test_a_reply_with_no_card_is_asked_again(clean_db):
    context = _context()
    model = FakeModel([FakeReply("Here is my thinking."), FakeReply("", [_submit()])])
    result = design_card(context, "brief", "headline-led", model)
    assert result.refused is False
    assert result.attempts == 2
    assert "submit_card" in model.sent[1][1][-1].text


def test_a_designer_that_never_hands_back_a_card_fails(clean_db):
    context = _context()
    model = FakeModel([FakeReply("thinking") for _ in range(MAX_TRIES)])
    with pytest.raises(ValidationError, check=lambda e: e.code == "design_failed"):
        design_card(context, "brief", "headline-led", model)


def test_no_question_no_design(clean_db):
    context = _context(question=False)
    model = FakeModel([])
    with pytest.raises(ValidationError, check=lambda e: e.code == "no_hypothesis"):
        design_card(context, "brief", "headline-led", model)
    assert model.sent == []


def test_no_response_mode_no_design(clean_db):
    context = _context(mode="")
    with pytest.raises(ValidationError, check=lambda e: e.code == "no_response_mode"):
        design_card(context, "brief", "headline-led", FakeModel([]))


def test_a_page_campaign_with_no_page_name_gets_no_design(clean_db):
    context = _context(page_name=None)
    with pytest.raises(ValidationError, check=lambda e: e.code == "no_page_name"):
        design_card(context, "brief", "headline-led", FakeModel([]))


def test_a_bad_card_name_writes_nothing(clean_db, campaigns_root):
    context = _context()
    model = FakeModel([FakeReply("", [_submit()])])
    with pytest.raises(ValidationError, check=lambda e: e.code == "bad_card_name"):
        design_card(context, "brief", "../x", model)
    campaign_folder = campaigns_root / get_campaign(context.campaign_id).folder
    assert sorted(p.name for p in campaign_folder.iterdir()) == [
        "cards", "current-state.md", "reports",
    ]
    assert list((campaign_folder / "cards").iterdir()) == []


def test_the_submit_schema_is_closed_and_every_field_is_required():
    schema = SUBMIT.input_schema
    assert schema["additionalProperties"] is False
    assert sorted(schema["required"]) == sorted(schema["properties"])
