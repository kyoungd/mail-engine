"""Stage 5 gate: the page builder (implementation-plan.md 5.6), with a scripted model.
A page comes back through `submit_page`, is written beside its card and checked; a
refused page is sent back with its problems, a capped number of times; a request the
standard page does not have is answered as "cannot be done" and nothing is written."""

import json

import pytest

from domain.errors import ValidationError
from domain.types import ToolCall
from guide.page_builder import MAX_TRIES, SUBMIT, build_page, builder_instructions
from guide.tools import Context, registry, run_tool
from seams.fakes import FakeModel, FakeReply
from service.campaigns import create_campaign, set_question, set_response_mode
from service.queries import get_campaign, list_variants
from tests.landing_helpers import HEADLINE, OFFER, new_business, write_card


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


def _submit(call_id: str = "p1", **overrides) -> ToolCall:
    given = {
        "cannot_be_done": None, "headline": HEADLINE, "offer": OFFER, "offer_ends": "2027-06-30",
        "action": "both", "button_text": "Ask for a call back",
        "next_promise": "We call you back within one working day.",
        "licence": "C36 123456", "years": "22 years in Burbank",
        "review_text": "Fixed the same day.", "review_name": "Dana R.",
        "background": "#ffffff", "text_colour": "#1a1a1a", "accent": "#0b5cad",
        "reasons": "The card's headline, one form, one call button.", "overrules": [],
    }
    given.update(overrides)
    return ToolCall(id=call_id, name="submit_page", input=given)


def _context(campaigns_root, mode: str = "page", card: bool = True) -> Context:
    business_id = new_business()
    campaign_id = create_campaign(business_id, "Spring Push")
    set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, mode)
    if card:
        write_card(campaigns_root, campaign_id, "acme.pages.example", None)
    return Context(campaign_id=campaign_id, business_id=business_id, piece_cents=87)


def _page_file(campaigns_root, context: Context):
    folder = campaigns_root / get_campaign(context.campaign_id).folder
    return folder / "cards" / "headline-led" / "page.json"


def test_a_clean_page_is_written_beside_its_card(clean_db, campaigns_root):
    context = _context(campaigns_root)
    result = build_page(context, "headline-led", "A form and a call.", FakeModel([FakeReply("", [_submit()])]))

    assert (result.written, result.refused, result.attempts, result.problems) == (True, False, 1, [])
    assert result.cannot_be_done is None
    assert result.reasons == "The card's headline, one form, one call button."
    assert json.loads(_page_file(campaigns_root, context).read_text()) == {
        "headline": HEADLINE, "offer": OFFER, "offer_ends": "2027-06-30", "action": "both",
        "button_text": "Ask for a call back",
        "next_promise": "We call you back within one working day.",
        "proof": {"licence": "C36 123456", "years": "22 years in Burbank",
                  "review": {"text": "Fixed the same day.", "name": "Dana R."}},
        "colours": {"background": "#ffffff", "text": "#1a1a1a", "accent": "#0b5cad"},
        "reasons": "The card's headline, one form, one call button.",
    }
    assert list_variants() == []


def test_the_builder_is_given_its_rules_the_card_the_facts_and_the_brief(clean_db, campaigns_root):
    context = _context(campaigns_root)
    model = FakeModel([FakeReply("", [_submit()])])
    build_page(context, "headline-led", "Promise a call back within a day.", model)
    system, turns, tools = model.sent[0]
    assert system == builder_instructions()
    assert "The page continues the card." in system and "cannot_be_done" in system
    assert tools == [SUBMIT]
    text = turns[0].text or ""
    assert HEADLINE in text and OFFER in text
    assert "phone: +18185550142" in text and "business: Acme Plumbing" in text
    assert "Promise a call back within a day." in text


def test_a_refused_page_is_sent_back_with_its_problems_and_retried(clean_db, campaigns_root):
    context = _context(campaigns_root)
    model = FakeModel([
        FakeReply("", [_submit("p1", headline="Burst pipe?", accent="blue")]),
        FakeReply("", [_submit("p2")]),
    ])
    result = build_page(context, "headline-led", "brief", model)
    assert (result.refused, result.attempts, result.problems) == (False, 2, [])
    _, turns, _ = model.sent[1]
    (sent_back,) = turns[-1].results
    assert sent_back.call_id == "p1" and sent_back.is_error
    assert "not_on_card" in sent_back.content and "bad_colour" in sent_back.content
    assert json.loads(_page_file(campaigns_root, context).read_text())["headline"] == HEADLINE


def test_a_page_still_refused_at_the_cap_is_reported_as_refused(clean_db, campaigns_root):
    context = _context(campaigns_root)
    model = FakeModel([
        FakeReply("", [_submit(f"p{n}", headline="Burst pipe?")]) for n in range(MAX_TRIES)
    ])
    result = build_page(context, "headline-led", "brief", model)
    assert (result.refused, result.attempts) == (True, MAX_TRIES)
    assert [p.name for p in result.problems if p.refuses] == ["not_on_card"]


def test_a_request_for_a_second_form_cannot_be_done_and_nothing_is_written(
    clean_db, campaigns_root
):
    context = _context(campaigns_root)
    model = FakeModel([FakeReply("", [_submit(
        cannot_be_done="The standard page has one form; a second form cannot be added.",
        reasons="Nothing was built.",
    )])])
    result = build_page(context, "headline-led", "Add a second form for commercial jobs.", model)
    assert result.cannot_be_done == "The standard page has one form; a second form cannot be added."
    assert (result.written, result.refused, result.attempts) == (False, False, 1)
    assert not _page_file(campaigns_root, context).exists()


def test_a_reply_with_no_page_is_asked_again_and_then_fails(clean_db, campaigns_root):
    context = _context(campaigns_root)
    model = FakeModel([FakeReply("Here is your page.") for _ in range(MAX_TRIES)])
    with pytest.raises(ValidationError, check=lambda e: e.code == "build_failed"):
        build_page(context, "headline-led", "brief", model)
    assert not _page_file(campaigns_root, context).exists()


def test_no_page_is_built_for_a_card_that_does_not_exist_or_a_campaign_answered_by_phone(
    clean_db, campaigns_root
):
    model = FakeModel([])
    with pytest.raises(ValidationError, check=lambda e: e.code == "no_card"):
        build_page(_context(campaigns_root, card=False), "headline-led", "brief", model)


def test_a_campaign_answered_by_phone_has_no_page(clean_db, campaigns_root):
    context = _context(campaigns_root, mode="call")
    with pytest.raises(ValidationError, check=lambda e: e.code == "no_page_wanted"):
        build_page(context, "headline-led", "brief", FakeModel([]))


def test_the_guide_s_tools_build_and_show_the_page_in_the_pane(clean_db, campaigns_root):
    context = _context(campaigns_root)
    context.model = FakeModel([FakeReply("", [_submit()])])

    def call(name: str, **given):
        return run_tool(registry(), context, ToolCall(id="c", name=name, input=given))

    before, _ = call("show_page", card_name="headline-led")
    assert before.is_error and before.content.startswith("no_page")
    built, output = call("build_page", card_name="headline-led", brief="A form and a call.")
    assert not built.is_error and json.loads(built.content)["written"] is True
    assert output is not None and output.pane == {"show": "page", "card_name": "headline-led"}
    shown, output = call("show_page", card_name="headline-led")
    assert json.loads(shown.content) == {"card_name": "headline-led", "problems": []}
    assert output is not None and output.pane == {"show": "page", "card_name": "headline-led"}


def test_the_pane_shows_the_page_through_the_public_template_sandboxed(clean_db, campaigns_root):
    import warnings

    from fastapi.testclient import TestClient

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from web.api import app

    context = _context(campaigns_root)
    client = TestClient(app)
    missing = client.get(f"/campaigns/{context.campaign_id}/pane/page/headline-led")
    assert missing.status_code == 409 and missing.json()["code"] == "no_page"
    build_page(context, "headline-led", "brief", FakeModel([FakeReply("", [_submit()])]))
    response = client.get(f"/campaigns/{context.campaign_id}/pane/page/headline-led")
    assert response.status_code == 200
    assert response.headers["content-security-policy"] == "sandbox"
    assert HEADLINE in response.text and 'action="/sample7x29q/lead"' in response.text
    assert "Offer ends 2027-06-30." in response.text
