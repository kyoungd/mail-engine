"""The model tier (implementation-plan.md 3.2): the real adapter against the real
model. Deselected by default; run with `make guide-check`. It spends a little money.

Skipped, with a printed reason, when ANTHROPIC_API_KEY or GUIDE_MODEL is unset;
STRICT=1 makes a skip a failure. Every assertion is on the CONTRACT (the reply
parses, the tool call matches its schema, the second round is accepted), never on the
wording."""

import os

import pytest

from domain.types import TextDelta, ToolCall, ToolResult, ToolSpec, Turn, TurnEnd

pytestmark = pytest.mark.model

SPEC = ToolSpec(
    name="cards_per_customer",
    description=(
        "Returns how many cards must be mailed for one new customer to pay for the "
        "mailing. Call this whenever the owner states what a customer is worth."
    ),
    input_schema={
        "type": "object",
        "properties": {"worth_cents": {"type": "integer"}},
        "required": ["worth_cents"],
        "additionalProperties": False,
    },
)
SYSTEM = (
    "You help a small-business owner plan a postcard mailing. When the owner says what "
    "a customer is worth, call cards_per_customer, then state the number it returns."
)


@pytest.fixture(scope="module")
def model():
    missing = [name for name in ("ANTHROPIC_API_KEY", "GUIDE_MODEL") if not os.environ.get(name)]
    if missing:
        reason = f"{', '.join(missing)} not set: the real model is not exercised"
        if os.environ.get("STRICT") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    import anthropic

    from seams.anthropic_model import AnthropicModel

    return AnthropicModel(anthropic.Anthropic(), model=os.environ["GUIDE_MODEL"])


def test_two_rounds_a_tool_call_then_its_result_with_the_first_rounds_blocks(model, record_cost):
    turns = [Turn(role="owner", text="A new customer is worth about $400 to me.")]

    first = list(model.run_turn(SYSTEM, turns, [SPEC]))
    end = first[-1]
    assert isinstance(end, TurnEnd)
    record_cost(end.usage)
    calls = [event for event in first if isinstance(event, ToolCall)]
    assert end.stop == "tool"
    assert len(calls) == 1
    assert calls[0].name == "cards_per_customer"
    assert isinstance(calls[0].input["worth_cents"], int)
    assert end.blocks

    said = "".join(event.text for event in first if isinstance(event, TextDelta))
    turns += [
        Turn(role="guide", text=said, blocks=end.blocks),
        Turn(role="tool", results=(ToolResult(call_id=calls[0].id, content="296"),)),
    ]
    second = list(model.run_turn(SYSTEM, turns, [SPEC]))
    end = second[-1]
    assert isinstance(end, TurnEnd)
    record_cost(end.usage)
    assert end.stop == "end"
    assert "".join(event.text for event in second if isinstance(event, TextDelta)).strip()
