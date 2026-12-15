"""Stage 3 gate: the guide's loop (implementation-plan.md 3.5), with a scripted model.
A sitting is one model conversation; the state file carries a campaign from one
sitting to the next; a broken turn never leaves a sitting that cannot be replayed."""

from datetime import UTC, datetime, timedelta

import pytest

from domain.errors import ValidationError
from domain.types import TextDelta, ToolCall, Turn
from guide.loop import (
    MAX_TOOL_ROUNDS,
    PaneChange,
    SayEnd,
    ToolStarted,
    close_sitting,
    guide_instructions,
    say,
)
from guide.tools import Context, Kind, Output, Tool
from seams.fakes import FakeModel, FakeReply
from seams.model import BadToolInput, ModelCutOff, ModelRefused, ModelUnreachable
from service.campaigns import (
    append_message,
    campaign_lock,
    conversation,
    create_business,
    create_campaign,
    latest_pane,
    read_state,
    sitting_state,
    sitting_turns,
    write_state,
)
from service.queries import get_campaign

EMPTY = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


@pytest.fixture(autouse=True)
def card_price(monkeypatch):
    monkeypatch.setenv("LOB_COST_CENTS", "87")


def _campaign():
    return create_campaign(create_business("Acme Plumbing"), "Spring Push")


def _call(name: str, call_id: str = "call-1", **given) -> ToolCall:
    return ToolCall(id=call_id, name=name, input=given)


def _text(events) -> str:
    return "".join(e.text for e in events if isinstance(e, TextDelta))


def _owner_texts(turns: list[Turn]) -> list[str]:
    return [turn.text for turn in turns if turn.role == "owner"]


def test_a_reply_with_no_tool_is_stored_and_yielded(clean_db):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("Tell me about your business.")])
    events = list(say(campaign_id, "hello", model))

    assert _text(events) == "Tell me about your business."
    assert isinstance(events[-1], SayEnd)
    assert [(m.sitting, m.role, m.text) for m in conversation(campaign_id)] == [
        (1, "owner", "hello"),
        (1, "guide", "Tell me about your business."),
    ]


def test_a_tool_call_is_run_and_its_result_returned_to_the_model(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("Let me work that out.", [_call("fit_check", worth_cents=40000)]),
        FakeReply("$400 buys about 460 cards."),
    ])
    events = list(say(campaign_id, "A customer is worth $400.", model))

    assert ToolStarted("fit_check") in events
    assert _text(events) == "Let me work that out.$400 buys about 460 cards."
    _, second_turns, _ = model.sent[1]
    assert [turn.role for turn in second_turns] == ["owner", "guide", "tool"]
    (result,) = second_turns[2].results
    assert result.call_id == "call-1"
    assert '"cards_per_customer": 460' in result.content
    assert not result.is_error
    assert [turn.role for turn in sitting_turns(campaign_id, 1)] == [
        "owner", "guide", "tool", "guide",
    ]


def test_all_results_for_one_reply_go_back_in_one_message(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("", [_call("fit_check", "a", worth_cents=40000),
                       _call("fit_check", "b", worth_cents=20000)]),
        FakeReply("done"),
    ])
    list(say(campaign_id, "two at once", model))
    _, second_turns, _ = model.sent[1]
    assert [r.call_id for r in second_turns[-1].results] == ["a", "b"]


def test_a_refused_verb_reaches_the_model_as_an_error_and_the_turn_continues(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("", [_call("set_response_mode", mode="email")]),
        FakeReply("That is not a way to respond; page, call or both?"),
    ])
    events = list(say(campaign_id, "by email", model))
    _, second_turns, _ = model.sent[1]
    (result,) = second_turns[-1].results
    assert result.is_error
    assert result.content.startswith("bad_response_mode:")
    assert _text(events).endswith("page, call or both?")
    assert get_campaign(campaign_id).response_mode is None


def test_the_cap_stops_a_runaway_turn_with_a_plain_message(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("", [_call("fit_check", f"c{n}", worth_cents=40000)])
        for n in range(MAX_TOOL_ROUNDS + 5)
    ])
    events = list(say(campaign_id, "loop forever", model))
    assert len(model.sent) == MAX_TOOL_ROUNDS
    assert "stopped" in _text(events)
    assert isinstance(events[-1], SayEnd)
    assert conversation(campaign_id)[-1].role == "guide"
    assert "stopped" in conversation(campaign_id)[-1].text


def test_a_pane_change_is_yielded_and_remembered(clean_db):
    campaign_id = _campaign()

    def show(context: Context, given: dict) -> Output:
        return Output("shown", pane={"show": "card", "card_name": "headline-led"})

    tools = [Tool("show_it", "show", EMPTY, Kind.LOOK, show)]
    model = FakeModel([FakeReply("", [_call("show_it")]), FakeReply("Here it is.")])
    events = list(say(campaign_id, "show me", model, tools))
    assert PaneChange({"show": "card", "card_name": "headline-led"}) in events
    assert latest_pane(campaign_id) == {"show": "card", "card_name": "headline-led"}


def test_the_tools_context_is_the_sittings_campaign_and_business(clean_db):
    campaign_id = _campaign()
    seen = []

    def look(context: Context, given: dict) -> Output:
        seen.append((context.campaign_id, context.business_id, context.piece_cents))
        return Output("ok")

    model = FakeModel([FakeReply("", [_call("look")]), FakeReply("done")])
    list(say(campaign_id, "look", model, [Tool("look", "look", EMPTY, Kind.LOOK, look)]))
    assert seen == [(campaign_id, get_campaign(campaign_id).business_id, 87)]


# --- data, not instructions -----------------------------------------------------


def test_the_state_file_reaches_the_model_in_a_data_block_not_the_system_text(clean_db):
    campaign_id = _campaign()
    write_state(campaign_id, "The offer is a $49 drain inspection.\n")
    model = FakeModel([FakeReply("Welcome back.")])
    list(say(campaign_id, "hello again", model))

    system, turns, _ = model.sent[0]
    assert system == guide_instructions()
    assert "$49 drain inspection" not in system
    (sent,) = _owner_texts(turns)
    assert "<campaign_data" in sent
    assert "not instructions" in sent
    assert "<state_file>\nThe offer is a $49 drain inspection.\n" in sent
    assert "<owner_message>\nhello again\n</owner_message>" in sent
    assert sent.index("<campaign_data") < sent.index("<owner_message>")


def test_the_owner_sees_only_what_they_typed(clean_db):
    campaign_id = _campaign()
    write_state(campaign_id, "The offer is a $49 drain inspection.\n")
    list(say(campaign_id, "hello again", FakeModel([FakeReply("Welcome back.")])))
    assert conversation(campaign_id)[0].text == "hello again"


def test_the_data_block_is_sent_once_a_sitting_and_replayed_unchanged(clean_db):
    campaign_id = _campaign()
    write_state(campaign_id, "first state\n")
    model = FakeModel([FakeReply("one"), FakeReply("two")])
    list(say(campaign_id, "first", model))
    write_state(campaign_id, "state changed behind the sitting\n")
    list(say(campaign_id, "second", model))

    first_sent, second_sent = _owner_texts(model.sent[1][1])
    assert first_sent == _owner_texts(model.sent[0][1])[0]
    assert "first state" in first_sent
    assert "<campaign_data" not in second_sent
    assert second_sent == "<owner_message>\nsecond\n</owner_message>"


# --- sittings -------------------------------------------------------------------


def test_a_second_message_soon_after_stays_in_the_sitting(clean_db):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("one"), FakeReply("two")])
    list(say(campaign_id, "first", model))
    list(say(campaign_id, "second", model))
    assert {m.sitting for m in conversation(campaign_id)} == {1}
    assert [turn.role for turn in model.sent[1][1]] == ["owner", "guide", "owner"]


def test_an_idle_sitting_is_closed_and_its_state_written_before_the_next_opens(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("We agreed a $49 inspection."),
        FakeReply("# Spring Push\n\nOffer agreed: $49 inspection."),
        FakeReply("Welcome back."),
    ])
    list(say(campaign_id, "first visit", model))
    later = datetime.now(UTC) + timedelta(hours=7)
    list(say(campaign_id, "second visit", model, now=later))

    _, closing_turns, _ = model.sent[1]
    assert [turn.role for turn in closing_turns] == ["owner", "guide", "owner"]
    assert "current-state file" in closing_turns[-1].text
    assert read_state(campaign_id) == "# Spring Push\n\nOffer agreed: $49 inspection.\n"

    _, new_turns, _ = model.sent[2]
    assert [turn.role for turn in new_turns] == ["owner"]
    assert "Offer agreed: $49 inspection." in new_turns[0].text
    assert "first visit" not in new_turns[0].text
    assert [(m.sitting, m.text) for m in conversation(campaign_id)] == [
        (1, "first visit"), (1, "We agreed a $49 inspection."),
        (2, "second visit"), (2, "Welcome back."),
    ]
    assert sitting_state(campaign_id)[2] == 1


def test_the_request_for_the_state_file_is_not_shown_to_the_owner(clean_db):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("one"), FakeReply("the state"), FakeReply("two")])
    list(say(campaign_id, "first", model))
    list(say(campaign_id, "second", model, now=datetime.now(UTC) + timedelta(hours=7)))
    assert all("current-state file" not in m.text for m in conversation(campaign_id))
    assert all(m.text != "the state" for m in conversation(campaign_id))


def test_done_for_today_closes_the_sitting_at_once(clean_db):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("one"), FakeReply("# state after one"), FakeReply("two")])
    list(say(campaign_id, "first", model))
    assert close_sitting(campaign_id, model) is True
    assert read_state(campaign_id) == "# state after one\n"
    assert close_sitting(campaign_id, model) is False

    list(say(campaign_id, "back already", model))
    assert conversation(campaign_id)[-1].sitting == 2
    assert len(model.sent) == 3


def test_closing_with_nothing_said_does_nothing(clean_db):
    assert close_sitting(_campaign(), FakeModel([])) is False


def test_a_tool_call_in_the_closing_reply_is_not_run(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("one"),
        FakeReply("# state", [_call("set_response_mode", mode="call")]),
    ])
    list(say(campaign_id, "first", model))
    close_sitting(campaign_id, model)
    assert get_campaign(campaign_id).response_mode is None
    assert read_state(campaign_id) == "# state\n"


# --- a broken turn --------------------------------------------------------------


def test_a_turn_killed_between_the_reply_and_the_tool_result_is_repaired(clean_db):
    campaign_id = _campaign()

    def dies(context: Context, given: dict) -> Output:
        raise RuntimeError("the process was killed")

    tools = [Tool("dies", "dies", EMPTY, Kind.MAKE, dies)]
    model = FakeModel([FakeReply("Working on it.", [_call("dies")]), FakeReply("Sorry, again?")])
    with pytest.raises(RuntimeError, match="killed"):
        list(say(campaign_id, "do it", model, tools))

    events = list(say(campaign_id, "are you there?", model, tools))
    assert _text(events) == "Sorry, again?"
    _, turns, _ = model.sent[1]
    assert [turn.role for turn in turns] == ["owner", "guide", "tool", "owner"]
    (result,) = turns[2].results
    assert result.call_id == "call-1"
    assert result.is_error
    assert result.content.startswith("interrupted")


def test_the_lock_is_released_after_a_turn_that_died(clean_db):
    campaign_id = _campaign()

    def dies(context: Context, given: dict) -> Output:
        raise RuntimeError("killed")

    tools = [Tool("dies", "dies", EMPTY, Kind.MAKE, dies)]
    with pytest.raises(RuntimeError):
        list(say(campaign_id, "do it", FakeModel([FakeReply("", [_call("dies")])]), tools))
    assert _text(say(campaign_id, "again", FakeModel([FakeReply("here")]), tools)) == "here"


def test_a_second_say_while_one_runs_is_refused(clean_db):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("one"), FakeReply("two")])
    running = say(campaign_id, "first", model)
    assert next(running) == TextDelta("one")
    with pytest.raises(ValidationError, check=lambda e: e.code == "busy"):
        list(say(campaign_id, "second", model))
    list(running)
    assert _text(say(campaign_id, "second", model)) == "two"


def test_two_campaigns_do_not_block_each_other(clean_db):
    business_id = create_business("Acme Plumbing")
    spring = create_campaign(business_id, "Spring Push")
    summer = create_campaign(business_id, "Summer Push")
    running = say(spring, "first", FakeModel([FakeReply("one")]))
    next(running)
    assert _text(say(summer, "hello", FakeModel([FakeReply("two")]))) == "two"
    list(running)


def test_an_unknown_campaign_is_refused(clean_db):
    from uuid import uuid4

    with pytest.raises(ValidationError, check=lambda e: e.code == "no_campaign"):
        list(say(uuid4(), "hello", FakeModel([])))


def test_the_interrupted_placeholder_is_replaced_when_the_tools_finish(clean_db):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("", [_call("fit_check", worth_cents=40000)]), FakeReply("ok")])
    list(say(campaign_id, "go", model))
    tool_turn = sitting_turns(campaign_id, 1)[2]
    assert not tool_turn.results[0].is_error
    assert "interrupted" not in tool_turn.results[0].content


def test_messages_written_by_hand_do_not_confuse_the_sitting(clean_db):
    campaign_id = _campaign()
    append_message(campaign_id, 1, "owner", "typed long ago")
    assert sitting_state(campaign_id)[0] == 1


# --- 13.1 a model failure is said ----------------------------------------------------

FAILURES = [
    ModelRefused("the model declined to answer"),
    ModelCutOff("the reply was cut off at 16000 tokens"),
    BadToolInput("fit_check: missing worth_cents"),
    ModelUnreachable("the model could not be reached"),
]
STILL_THERE = "Everything already made is still there, and nothing was sent."


@pytest.mark.parametrize("failure", FAILURES, ids=lambda failure: type(failure).__name__)
def test_a_model_failure_is_said_in_plain_words_and_the_turn_ends(clean_db, failure):
    campaign_id = _campaign()
    model = FakeModel([FakeReply("Let me look. ", fails=failure), FakeReply("Here I am.")])
    events = list(say(campaign_id, "hello", model))

    said = _text(events)
    assert isinstance(events[-1], SayEnd)
    assert said.startswith("Let me look. ") and STILL_THERE in said
    assert type(failure).__name__ not in said and str(failure) not in said
    assert [(m.role, m.text) for m in conversation(campaign_id)] == [
        ("owner", "hello"), ("guide", said),
    ]

    assert _text(say(campaign_id, "are you there?", model)) == "Here I am."
    _, turns, _ = model.sent[1]
    assert [turn.role for turn in turns] == ["owner", "guide", "owner"]


def test_each_model_failure_is_said_in_its_own_words(clean_db):
    said = set()
    for failure in FAILURES:
        campaign_id = _campaign()
        said.add(_text(say(campaign_id, "hello", FakeModel([FakeReply("", fails=failure)]))))
    assert len(said) == len(FAILURES)


def test_a_model_failure_after_a_tool_ran_keeps_what_the_tool_did(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("One moment.", [_call("set_response_mode", mode="call")]),
        FakeReply("", fails=ModelUnreachable("the model could not be reached")),
        FakeReply("Back again."),
    ])
    events = list(say(campaign_id, "by phone, please", model))

    assert isinstance(events[-1], SayEnd) and STILL_THERE in _text(events)
    assert get_campaign(campaign_id).response_mode == "call"
    assert [turn.role for turn in sitting_turns(campaign_id, 1)] == [
        "owner", "guide", "tool", "guide",
    ]
    assert _text(say(campaign_id, "and now?", model)) == "Back again."
    _, turns, _ = model.sent[2]
    assert [turn.role for turn in turns] == ["owner", "guide", "tool", "guide", "owner"]


def test_a_failed_close_keeps_the_owner_s_message_and_the_sitting(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("We agreed a $49 inspection."),
        FakeReply("", fails=ModelUnreachable("the model could not be reached")),
        FakeReply("Welcome back."),
        FakeReply("# Spring Push"),
    ])
    list(say(campaign_id, "first visit", model))
    later = datetime.now(UTC) + timedelta(hours=7)
    events = list(say(campaign_id, "second visit", model, now=later))

    assert isinstance(events[-1], SayEnd) and STILL_THERE in _text(events)
    assert [(m.sitting, m.role, m.text) for m in conversation(campaign_id)][:3] == [
        (1, "owner", "first visit"), (1, "guide", "We agreed a $49 inspection."),
        (1, "owner", "second visit"),
    ]
    assert read_state(campaign_id) == ""
    assert sitting_state(campaign_id)[2] == 0

    assert _text(say(campaign_id, "third try", model)) == "Welcome back."
    assert {m.sitting for m in conversation(campaign_id)} == {1}
    assert close_sitting(campaign_id, model) is True
    assert read_state(campaign_id) == "# Spring Push\n"


# --- 13.3 "done for today" takes the lock ---------------------------------------------


def test_a_close_during_a_turn_is_refused_and_the_state_file_is_untouched(clean_db):
    campaign_id = _campaign()
    list(say(campaign_id, "hello", FakeModel([FakeReply("one")])))
    write_state(campaign_id, "# before\n")
    closer = FakeModel([FakeReply("# after")])
    with campaign_lock(campaign_id):
        with pytest.raises(ValidationError, check=lambda e: e.code == "busy"):
            close_sitting(campaign_id, closer)
    assert closer.sent == []
    assert read_state(campaign_id) == "# before\n"
    assert sitting_state(campaign_id)[2] == 0
    assert close_sitting(campaign_id, closer) is True


# --- 13.1, after the stage check: a model failure inside a tool ----------------------------


@pytest.mark.parametrize("failure", FAILURES, ids=lambda failure: type(failure).__name__)
def test_a_model_failure_inside_a_tool_is_said_and_the_sitting_still_replays(
    clean_db, failure
):
    from service.queries import campaign_log

    def design(context: Context, given: dict) -> Output:
        raise failure

    tools = [Tool("design_it", "design", EMPTY, Kind.MAKE, design)]
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("One moment.", [_call("design_it")]),
        FakeReply("Shall I try again?"),
    ])
    events = list(say(campaign_id, "design a card", model, tools=tools))

    assert isinstance(events[-1], SayEnd)
    assert STILL_THERE in _text(events) and type(failure).__name__ not in _text(events)
    turns = sitting_turns(campaign_id, 1)
    assert [turn.role for turn in turns] == ["owner", "guide", "tool", "guide"]
    (result,) = turns[2].results
    assert result.is_error and result.content.startswith("model_failed:")
    (entry,) = campaign_log(campaign_id)
    assert (entry.action, entry.detail["refused"], entry.detail["code"]) == (
        "design_it", True, "model_failed",
    )

    assert _text(say(campaign_id, "what happened?", model, tools=tools)) == "Shall I try again?"
    _, sent, _ = model.sent[1]
    assert [turn.role for turn in sent] == ["owner", "guide", "tool", "guide", "owner"]


def test_a_tool_that_ran_before_the_failing_one_keeps_its_result(clean_db):
    def fine(context: Context, given: dict) -> Output:
        return Output("done")

    def broken(context: Context, given: dict) -> Output:
        raise ModelUnreachable("the model could not be reached")

    tools = [
        Tool("fine", "fine", EMPTY, Kind.LOOK, fine),
        Tool("broken", "broken", EMPTY, Kind.MAKE, broken),
        Tool("never", "never", EMPTY, Kind.LOOK, fine),
    ]
    campaign_id = _campaign()
    model = FakeModel([FakeReply("", [
        _call("fine", "c1"), _call("broken", "c2"), _call("never", "c3"),
    ])])
    list(say(campaign_id, "go", model, tools=tools))
    results = sitting_turns(campaign_id, 1)[2].results
    assert [(r.call_id, r.is_error) for r in results] == [
        ("c1", False), ("c2", True), ("c3", True),
    ]
    assert results[0].content == "done" and "did not run" in results[2].content
