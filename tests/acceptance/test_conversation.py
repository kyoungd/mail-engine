"""Stage 3 gate: the conversation table (implementation-plan.md 3.4, migration 0015).
A sitting is one model conversation; its turns are replayed to the model exactly as
stored, and earlier sittings are kept for the owner to read."""

from uuid import uuid4

import pytest

from domain.errors import ValidationError
from domain.types import ToolResult, Turn
from service.campaigns import (
    append_message,
    conversation,
    create_business,
    create_campaign,
    open_sitting,
    sitting_turns,
)

THINKING = {"type": "thinking", "thinking": "", "signature": "sig-abc"}
TEXT = {"type": "text", "text": "Let me work that out."}
TOOL_USE = {"type": "tool_use", "id": "toolu_1", "name": "fit_check",
            "input": {"worth_cents": 40000, "nested": {"a": [1, 2.5, None, True]}}}


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def _campaign(name: str = "Spring Push"):
    return create_campaign(create_business("Acme Plumbing"), name)


def test_the_first_sitting_is_number_one(clean_db):
    assert open_sitting(_campaign()) == 1


def test_a_sitting_with_no_messages_is_not_used_up(clean_db):
    campaign_id = _campaign()
    assert open_sitting(campaign_id) == 1
    assert open_sitting(campaign_id) == 1


def test_the_next_sitting_follows_the_last_one_with_messages(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, open_sitting(campaign_id), "owner", "hello")
    assert open_sitting(campaign_id) == 2


def test_messages_come_back_in_the_order_written(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, 1, "owner", "A customer is worth $400.")
    append_message(campaign_id, 1, "guide", "Let me work that out.",
                   blocks=[THINKING, TEXT, TOOL_USE])
    append_message(campaign_id, 1, "tool", blocks=[
        {"call_id": "toolu_1", "content": "296", "is_error": False},
    ])
    append_message(campaign_id, 1, "guide", "296 cards.",
                   blocks=[{"type": "text", "text": "296 cards."}])

    assert sitting_turns(campaign_id, 1) == [
        Turn(role="owner", text="A customer is worth $400."),
        Turn(role="guide", text="Let me work that out.", blocks=[THINKING, TEXT, TOOL_USE]),
        Turn(role="tool", results=(ToolResult(call_id="toolu_1", content="296"),)),
        Turn(role="guide", text="296 cards.", blocks=[{"type": "text", "text": "296 cards."}]),
    ]


def test_append_message_returns_ids_that_rise(clean_db):
    campaign_id = _campaign()
    first = append_message(campaign_id, 1, "owner", "hello")
    second = append_message(campaign_id, 1, "guide", "hi")
    assert second > first


def test_the_providers_blocks_round_trip_unchanged(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, 1, "guide", "Let me work that out.",
                   blocks=[THINKING, TEXT, TOOL_USE])
    (turn,) = sitting_turns(campaign_id, 1)
    assert turn.blocks == [THINKING, TEXT, TOOL_USE]


def test_an_error_result_keeps_its_mark(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, 1, "tool", blocks=[
        {"call_id": "toolu_1", "content": "no_campaign: no such campaign", "is_error": True},
    ])
    (turn,) = sitting_turns(campaign_id, 1)
    assert turn.results == (
        ToolResult(call_id="toolu_1", content="no_campaign: no such campaign", is_error=True),
    )


def test_two_sittings_are_kept_apart(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, 1, "owner", "first visit")
    append_message(campaign_id, 2, "owner", "second visit")
    assert [turn.text for turn in sitting_turns(campaign_id, 1)] == ["first visit"]
    assert [turn.text for turn in sitting_turns(campaign_id, 2)] == ["second visit"]
    assert sitting_turns(campaign_id, 3) == []


def test_two_campaigns_are_kept_apart(clean_db):
    business_id = create_business("Acme Plumbing")
    spring = create_campaign(business_id, "Spring Push")
    summer = create_campaign(business_id, "Summer Push")
    append_message(spring, 1, "owner", "about spring")
    append_message(summer, 1, "owner", "about summer")
    assert [turn.text for turn in sitting_turns(spring, 1)] == ["about spring"]
    assert [message.text for message in conversation(summer)] == ["about summer"]


def test_the_conversation_is_every_sitting_as_the_owner_saw_it(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, 1, "owner", "first visit")
    append_message(campaign_id, 1, "guide", "Here is your card.", blocks=[TEXT],
                   pane={"show": "card", "card_name": "headline-led"})
    append_message(campaign_id, 1, "tool", blocks=[
        {"call_id": "toolu_1", "content": "296", "is_error": False},
    ])
    append_message(campaign_id, 2, "owner", "second visit")

    messages = conversation(campaign_id)
    assert [(m.sitting, m.role, m.text) for m in messages] == [
        (1, "owner", "first visit"),
        (1, "guide", "Here is your card."),
        (2, "owner", "second visit"),
    ]
    assert messages[1].pane == {"show": "card", "card_name": "headline-led"}
    assert messages[0].pane is None
    assert messages[0].created_at <= messages[2].created_at


def test_a_message_for_an_unknown_campaign_is_refused(clean_db):
    with _refused("no_campaign"):
        append_message(uuid4(), 1, "owner", "hello")
    with _refused("no_campaign"):
        open_sitting(uuid4())


def test_an_unknown_role_is_refused(clean_db, owner_conn):
    campaign_id = _campaign()
    with _refused("bad_role"):
        append_message(campaign_id, 1, "system", "hello")
    with owner_conn.cursor() as cur:
        cur.execute("select count(*) from campaign_messages")
        assert cur.fetchone() == (0,)


def test_the_fit_warning_column_exists_and_starts_empty(clean_db, owner_conn):
    campaign_id = _campaign()
    with owner_conn.cursor() as cur:
        cur.execute("select fit_warning from campaigns where id = %s", (campaign_id,))
        assert cur.fetchone() == (None,)
