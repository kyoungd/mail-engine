"""The model tier: the real guide, given an owner's first-day opening, calls tools
whose inputs match their schemas (implementation-plan.md 8.2). The adapter checks every
tool input against its schema and raises on a mismatch, so a turn that ends is a turn
whose calls were well formed. The instructions are the real `guide.md`."""

import os

import pytest

from guide.loop import SayEnd, ToolStarted, say
from guide.tools import registry
from service.campaigns import start_campaign
from service.queries import get_business, get_campaign

pytestmark = pytest.mark.model

OPENING = (
    "Hi. I run Smith Plumbing in Ventura. My phone is 805 555 0142, my licence is "
    "CSLB 987654, and I have no website. I want more drain cleaning jobs."
)


def test_the_real_guide_s_first_calls_match_their_schemas(clean_db, record_cost):
    missing = [name for name in ("ANTHROPIC_API_KEY", "GUIDE_MODEL") if not os.environ.get(name)]
    if missing:
        reason = f"{', '.join(missing)} not set: the first-day opening is not sent to the real model"
        if os.environ.get("STRICT") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    import anthropic

    from seams.anthropic_model import AnthropicModel

    model = AnthropicModel(anthropic.Anthropic(), model=os.environ["GUIDE_MODEL"])
    campaign_id = start_campaign("Smith Plumbing", "Drain jobs")
    events = list(say(campaign_id, OPENING, model))

    end = events[-1]
    assert isinstance(end, SayEnd)
    record_cost(end.usage)
    called = [event.name for event in events if isinstance(event, ToolStarted)]
    assert "set_business" in called
    assert set(called) <= {tool.name for tool in registry()}
    business = get_business(get_campaign(campaign_id).business_id)
    assert (business.phone_e164, business.town, business.licence) == (
        "+18055550142", "Ventura", "CSLB 987654",
    )
