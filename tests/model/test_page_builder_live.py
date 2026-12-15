"""The model tier: the real page builder (implementation-plan.md 5.6). Given a card,
the real model hands back a page the checker passes. Asserts the contract, never the
wording."""

import os

import pytest

from guide.page_builder import build_page
from guide.tools import Context
from service.campaigns import create_campaign, set_question, set_response_mode
from service.cards import page_problems
from tests.landing_helpers import new_business, write_card

pytestmark = pytest.mark.model


@pytest.fixture(scope="module")
def model():
    missing = [name for name in ("ANTHROPIC_API_KEY", "GUIDE_MODEL") if not os.environ.get(name)]
    if missing:
        reason = f"{', '.join(missing)} not set: the real page builder is not exercised"
        if os.environ.get("STRICT") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    import anthropic

    from seams.anthropic_model import AnthropicModel

    return AnthropicModel(anthropic.Anthropic(), model=os.environ["GUIDE_MODEL"])


class _Counting:
    def __init__(self, inner, record) -> None:
        self.inner, self.record = inner, record
        self.name = inner.name

    def run_turn(self, system, turns, tools):
        for event in self.inner.run_turn(system, turns, tools):
            if hasattr(event, "usage"):
                self.record(event.usage)
            yield event


def test_the_real_builder_returns_a_page_the_checker_passes(
    clean_db, campaigns_root, monkeypatch, model, record_cost
):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    business_id = new_business()
    campaign_id = create_campaign(business_id, "Spring Push")
    set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "page")
    write_card(campaigns_root, campaign_id, "acme.pages.example", None)
    context = Context(campaign_id=campaign_id, business_id=business_id, piece_cents=87)

    result = build_page(
        context, "headline-led",
        "Readers may call or fill in the form. The owner promises a call back within "
        "one working day. The business has been in Burbank for 22 years. No review yet.",
        _Counting(model, record_cost),
    )

    assert result.cannot_be_done is None
    assert result.written and not result.refused
    assert [p for p in page_problems(campaign_id, "headline-led") if p.refuses] == []
    assert result.reasons.strip()
