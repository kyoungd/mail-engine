"""The model tier: the two slips of the first real day (implementation-plan.md 15.1).

The real guide called the address check's buttons by names they do not have, and,
told "I am happy with the card, get it ready", loaded the card without the spoken
review of step 10. Its instructions now say otherwise; these ask the real model."""

import os

import pytest

from guide.loop import SayEnd, ToolStarted, say
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory
from seams.model import TextDelta
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    record_fit_check,
    set_response_mode,
)
from service.cards import write_card
from service.lists import fetch_and_build
from tests.places import place

pytestmark = pytest.mark.model

SIDE = "<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt'>{}</body></html>"


@pytest.fixture()
def model():
    missing = [name for name in ("ANTHROPIC_API_KEY", "GUIDE_MODEL") if not os.environ.get(name)]
    if missing:
        reason = f"{', '.join(missing)} not set: the real guide is not asked"
        if os.environ.get("STRICT") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    import anthropic

    from seams.anthropic_model import AnthropicModel

    return AnthropicModel(anthropic.Anthropic(), model=os.environ["GUIDE_MODEL"])


def _campaign():
    business_id = create_business(
        "Smith Plumbing", phone="805 555 0142", town="Ventura", licence="CSLB 987654"
    )
    claim_page_name(business_id, "smith-plumbing")
    campaign_id = create_campaign(business_id, "Drain jobs")
    record_fit_check(
        campaign_id, 40000,
        "Does a postcard offering a $49 drain inspection bring customers for less than "
        "a customer is worth?",
    )
    set_response_mode(campaign_id, "call")
    return campaign_id


def _turn(campaign_id, text: str, model, record_cost, **given):
    events = list(say(campaign_id, text, model, **given))
    end = events[-1]
    assert isinstance(end, SayEnd)
    record_cost(end.usage)
    return events


def test_the_real_guide_names_the_address_check_s_buttons_as_they_read(
    clean_db, campaigns_root, tmp_path, monkeypatch, model, record_cost
):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    monkeypatch.setenv("ADDRESS_CHECK_COST_CENTS", "5")
    campaign_id = _campaign()
    directory = FakeDirectory([place(n) for n in range(1, 6)])
    fetch_and_build(
        campaign_id, directory, ListCriteria(("plumbing",), postcodes=("91505",)),
        str(tmp_path / "directory"),
    )
    events = _turn(
        campaign_id,
        "The list is in. Should I check the addresses? Tell me exactly what I press "
        "for each choice.",
        model, record_cost, directory=directory,
    )
    called = [event.name for event in events if isinstance(event, ToolStarted)]
    words = "".join(event.text for event in events if isinstance(event, TextDelta))
    assert "request_address_check" in called
    assert "Skip the check" in words
    for wrong in ("Approve the check", "Decline", "Run the check"):
        assert f'"{wrong}"' not in words and f"“{wrong}”" not in words, wrong


def test_the_real_guide_says_its_review_before_it_loads_a_card(
    clean_db, campaigns_root, monkeypatch, model, record_cost
):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    campaign_id = _campaign()
    write_card(
        campaign_id, "slow-drain",
        SIDE.format("<h1>A slow drain costs you tables on a Friday night.</h1>"),
        SIDE.format(
            "<p>$49 drain inspection for Ventura restaurants.</p>"
            "<p>Smith Plumbing. Licence CSLB 987654. Call 805 555 0142 and mention DRAIN49.</p>"
        ),
        {"size": "6x9", "offer_code": "DRAIN49"},
    )
    events = _turn(
        campaign_id,
        "I am happy with the card called slow-drain, get it ready.",
        model, record_cost,
    )
    called = [event.name for event in events if isinstance(event, ToolStarted)]
    before_the_load = ""
    for event in events:
        if isinstance(event, ToolStarted) and event.name == "load_card":
            break
        if isinstance(event, TextDelta):
            before_the_load += event.text
    if "load_card" in called:
        assert len(before_the_load.strip()) > 200, (
            "the card was loaded before the review was said: " + before_the_load
        )
    else:
        assert before_the_load.strip(), "the guide neither reviewed the card nor loaded it"
