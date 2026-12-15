"""Stage 14 gate (implementation-plan.md 14.2): WHAT THE GUIDE COSTS. Tokens and the
model's name are stored on each guide message; the designer's and the page builder's
are added to the turn that called them. Tokens are stored, not money."""

import pytest

from domain.types import ToolCall, Usage
from guide.loop import SayEnd, say
from seams.fakes import FakeModel, FakeReply
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    record_fit_check,
    set_response_mode,
)
from service.queries import campaign_cost
from tests.acceptance.test_guide_tools import SUBMIT


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


def _campaign():
    business_id = create_business("Acme Plumbing", phone="818 555 0142", town="Burbank")
    claim_page_name(business_id, "acme")
    campaign_id = create_campaign(business_id, "Spring Push")
    record_fit_check(campaign_id, 40000, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "page")
    return campaign_id


def _stored(conn, campaign_id) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(
            "select role, input_tokens, output_tokens, cache_read_tokens, "
            "cache_write_tokens, model from campaign_messages where campaign_id = %s "
            "order by id",
            (campaign_id,),
        )
        rows = cur.fetchall()
    conn.commit()
    return rows


def test_a_turn_stores_its_usage_and_the_model_on_the_guide_s_message(clean_db, owner_conn):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("Hello.", usage=Usage(100, 20, 3000, 40))])
    list(say(campaign_id, "hello", model))
    assert _stored(owner_conn, campaign_id) == [
        ("owner", None, None, None, None, None),
        ("guide", 100, 20, 3000, 40, "fake-model"),
    ]


def test_each_reply_of_a_turn_stores_its_own_usage_and_tool_rows_store_none(
    clean_db, owner_conn
):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("", [ToolCall(id="c1", name="get_campaign", input={})], usage=Usage(10, 1, 0, 0)),
        FakeReply("Here.", usage=Usage(20, 2, 5, 0)),
    ])
    events = list(say(campaign_id, "where are we?", model))
    assert _stored(owner_conn, campaign_id) == [
        ("owner", None, None, None, None, None),
        ("guide", 10, 1, 0, 0, "fake-model"),
        ("tool", None, None, None, None, None),
        ("guide", 20, 2, 5, 0, "fake-model"),
    ]
    assert isinstance(events[-1], SayEnd) and events[-1].usage == Usage(30, 3, 5, 0)


def test_a_turn_that_calls_the_designer_stores_the_sum(clean_db, owner_conn):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply(
            "", [ToolCall(id="c1", name="design_card",
                          input={"card_name": "headline-led", "brief": "One headline."})],
            usage=Usage(100, 10, 1, 2),
        ),
        FakeReply("", [ToolCall(id="d1", name="submit_card", input=SUBMIT)],
                  usage=Usage(1000, 500, 30, 40)),
        FakeReply("Here is the card.", usage=Usage(7, 7, 7, 7)),
    ])
    events = list(say(campaign_id, "design it", model))
    assert _stored(owner_conn, campaign_id) == [
        ("owner", None, None, None, None, None),
        ("guide", 1100, 510, 31, 42, "fake-model"),
        ("tool", None, None, None, None, None),
        ("guide", 7, 7, 7, 7, "fake-model"),
    ]
    assert isinstance(events[-1], SayEnd) and events[-1].usage == Usage(1107, 517, 38, 49)


def test_the_campaign_s_cost_is_the_total_in_tokens_by_model(clean_db):
    campaign_id = _campaign()
    list(say(campaign_id, "one", FakeModel([FakeReply("a", usage=Usage(100, 20, 3000, 40))])))
    list(say(campaign_id, "two", FakeModel([FakeReply("b", usage=Usage(1, 2, 3, 4))])))
    assert campaign_cost(campaign_id) == {
        "fake-model": Usage(101, 22, 3003, 44),
    }


def test_a_campaign_nobody_has_spoken_to_costs_nothing(clean_db):
    assert campaign_cost(_campaign()) == {}


# --- after the stage check ----------------------------------------------------------------


def test_closing_a_sitting_adds_what_the_close_cost(clean_db, owner_conn):
    from guide.loop import close_sitting

    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("Hello.", usage=Usage(100, 20, 0, 0)),
        FakeReply("# state", usage=Usage(1000, 300, 7, 9)),
    ])
    list(say(campaign_id, "hello", model))
    assert close_sitting(campaign_id, model) is True
    assert campaign_cost(campaign_id) == {"fake-model": Usage(1100, 320, 7, 9)}
    assert len(_stored(owner_conn, campaign_id)) == 2


def test_a_turn_that_calls_the_page_builder_stores_the_sum(clean_db, owner_conn, campaigns_root):
    from service.cards import write_card
    from tests.acceptance.test_guide_tools import BACK, FRONT, SUBMIT_PAGE

    campaign_id = _campaign()
    write_card(campaign_id, "headline-led", FRONT, BACK, {"size": "6x9", "offer_code": "ESTIMATE"})
    model = FakeModel([
        FakeReply(
            "", [ToolCall(id="c1", name="build_page",
                          input={"card_name": "headline-led", "brief": "One call button."})],
            usage=Usage(10, 1, 0, 0),
        ),
        FakeReply("", [ToolCall(id="p1", name="submit_page", input=SUBMIT_PAGE)],
                  usage=Usage(200, 50, 3, 4)),
        FakeReply("Here is the page.", usage=Usage(1, 1, 1, 1)),
    ])
    list(say(campaign_id, "build it", model))
    assert _stored(owner_conn, campaign_id)[1] == ("guide", 210, 51, 3, 4, "fake-model")


def test_what_the_designer_spent_is_kept_when_its_next_try_fails(clean_db, owner_conn):
    from seams.model import ModelUnreachable

    campaign_id = _campaign()
    bad = {**SUBMIT, "back_html": "<html><body><p>no address here</p></body></html>"}
    model = FakeModel([
        FakeReply(
            "", [ToolCall(id="c1", name="design_card",
                          input={"card_name": "headline-led", "brief": "One headline."})],
            usage=Usage(10, 1, 0, 0),
        ),
        FakeReply("", [ToolCall(id="d1", name="submit_card", input=bad)], usage=Usage(500, 90, 0, 0)),
        FakeReply("", fails=ModelUnreachable("the model could not be reached")),
    ])
    list(say(campaign_id, "design it", model))
    assert _stored(owner_conn, campaign_id)[1] == ("guide", 510, 91, 0, 0, "fake-model")
