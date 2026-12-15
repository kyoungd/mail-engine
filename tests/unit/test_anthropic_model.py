"""The Anthropic adapter behind the model seam (implementation-plan.md 3.2). The
library's client is injected; these tests hand it a stand-in and touch no network.
The real two-round run is tests/model/test_anthropic_live.py (make guide-check)."""

from types import SimpleNamespace

import pytest

from domain.types import TextDelta, ToolCall, ToolResult, ToolSpec, Turn, TurnEnd
from seams.anthropic_model import AnthropicModel
from seams.model import BadToolInput, ModelCutOff, ModelRefused

SPEC = ToolSpec(
    name="fit_check",
    description="How many cards one customer must pay for.",
    input_schema={
        "type": "object",
        "properties": {"worth_cents": {"type": "integer"}},
        "required": ["worth_cents"],
        "additionalProperties": False,
    },
)
THINKING = {"type": "thinking", "thinking": "", "signature": "sig-abc"}
TEXT = {"type": "text", "text": "Let me work that out."}
TOOL_USE = {"type": "tool_use", "id": "toolu_1", "name": "fit_check",
            "input": {"worth_cents": 40000}}


def _block(data: dict):
    return SimpleNamespace(**data, to_dict=lambda: dict(data))


def _message(blocks: list[dict], stop_reason: str = "end_turn"):
    return SimpleNamespace(
        content=[_block(b) for b in blocks],
        stop_reason=stop_reason,
        usage=SimpleNamespace(
            input_tokens=120, output_tokens=45,
            cache_read_input_tokens=1000, cache_creation_input_tokens=30,
        ),
    )


class _Stream:
    def __init__(self, texts: list[str], message) -> None:
        self._texts = texts
        self._message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None

    def __iter__(self):
        yield SimpleNamespace(type="message_start")
        for text in self._texts:
            yield SimpleNamespace(type="text", text=text)
        yield SimpleNamespace(type="message_stop")

    def get_final_message(self):
        return self._message


class _Client:
    def __init__(self, texts: list[str], message) -> None:
        self.requests: list[dict] = []
        self.messages = SimpleNamespace(stream=self._stream)
        self._texts = texts
        self._message = message

    def _stream(self, **request):
        self.requests.append(request)
        return _Stream(self._texts, self._message)


def _model(client, **overrides) -> AnthropicModel:
    return AnthropicModel(client, model="the-model-id", **overrides)


def _run(client, turns=None, tools=None, **overrides):
    turns = turns or [Turn(role="owner", text="hello")]
    return list(_model(client, **overrides).run_turn("be a guide", turns, tools or [SPEC]))


# --- the request ----------------------------------------------------------------


def test_the_request_names_the_model_and_streams_with_adaptive_thinking():
    client = _Client(["hi"], _message([TEXT]))
    _run(client)
    (request,) = client.requests
    assert request["model"] == "the-model-id"
    assert request["thinking"] == {"type": "adaptive"}
    assert request["output_config"] == {"effort": "high"}
    assert request["max_tokens"] == 16000


def test_effort_and_the_token_limit_are_settings():
    client = _Client(["hi"], _message([TEXT]))
    _run(client, effort="medium", max_tokens=8000)
    (request,) = client.requests
    assert request["output_config"] == {"effort": "medium"}
    assert request["max_tokens"] == 8000


def test_the_system_text_is_sent_as_one_cached_block():
    client = _Client(["hi"], _message([TEXT]))
    _run(client)
    assert client.requests[0]["system"] == [
        {"type": "text", "text": "be a guide", "cache_control": {"type": "ephemeral"}}
    ]


def test_tools_are_sent_in_name_order_and_strict_when_they_take_input():
    other = ToolSpec(name="a_tool", description="first by name", input_schema={
        "type": "object", "properties": {}, "required": [], "additionalProperties": False,
    })
    client = _Client(["hi"], _message([TEXT]))
    _run(client, tools=[SPEC, other])
    assert client.requests[0]["tools"] == [
        {"name": "a_tool", "description": "first by name",
         "input_schema": other.input_schema},
        {"name": "fit_check", "description": SPEC.description,
         "input_schema": SPEC.input_schema, "strict": True},
    ]


def test_with_no_tools_the_request_carries_none():
    client = _Client(["hi"], _message([TEXT]))
    list(_model(client).run_turn("be a guide", [Turn(role="owner", text="hello")], []))
    assert "tools" not in client.requests[0]


def test_our_turns_map_to_the_messages_the_library_expects():
    client = _Client(["296 cards."], _message([{"type": "text", "text": "296 cards."}]))
    turns = [
        Turn(role="owner", text="A customer is worth $400."),
        Turn(role="guide", text="Let me work that out.", blocks=[THINKING, TEXT, TOOL_USE]),
        Turn(role="tool", results=(
            ToolResult(call_id="toolu_1", content="296"),
            ToolResult(call_id="toolu_2", content="no_campaign: no such campaign", is_error=True),
        )),
    ]
    _run(client, turns=turns)
    assert client.requests[0]["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "A customer is worth $400."}]},
        {"role": "assistant", "content": [THINKING, TEXT, TOOL_USE]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "content": "296"},
            {"type": "tool_result", "tool_use_id": "toolu_2",
             "content": "no_campaign: no such campaign", "is_error": True},
        ]},
    ]


def test_a_guide_turn_with_no_blocks_is_sent_as_its_text():
    client = _Client(["hi"], _message([TEXT]))
    _run(client, turns=[
        Turn(role="owner", text="hello"),
        Turn(role="guide", text="Welcome back."),
        Turn(role="owner", text="thanks"),
    ])
    assert client.requests[0]["messages"][1] == {
        "role": "assistant", "content": [{"type": "text", "text": "Welcome back."}],
    }


# --- the reply ------------------------------------------------------------------


def test_text_comes_back_as_deltas_then_an_end():
    client = _Client(["Tell me ", "about it."], _message([{"type": "text", "text": "x"}]))
    events = _run(client)
    assert events[:2] == [TextDelta("Tell me "), TextDelta("about it.")]
    end = events[-1]
    assert isinstance(end, TurnEnd)
    assert end.stop == "end"
    assert len(events) == 3


def test_a_tool_call_comes_back_as_our_event_and_the_turn_stops_for_it():
    client = _Client(["Let me work that out."],
                     _message([THINKING, TEXT, TOOL_USE], stop_reason="tool_use"))
    events = _run(client)
    assert events[0] == TextDelta("Let me work that out.")
    assert events[1] == ToolCall(id="toolu_1", name="fit_check", input={"worth_cents": 40000})
    assert isinstance(events[2], TurnEnd)
    assert events[2].stop == "tool"


def test_the_providers_blocks_round_trip_unchanged():
    client = _Client(["Let me work that out."],
                     _message([THINKING, TEXT, TOOL_USE], stop_reason="tool_use"))
    end = _run(client)[-1]
    assert isinstance(end, TurnEnd)
    assert end.blocks == [THINKING, TEXT, TOOL_USE]

    again = _Client(["296 cards."], _message([{"type": "text", "text": "296 cards."}]))
    _run(again, turns=[
        Turn(role="owner", text="hello"),
        Turn(role="guide", text="Let me work that out.", blocks=end.blocks),
        Turn(role="tool", results=(ToolResult(call_id="toolu_1", content="296"),)),
    ])
    assert again.requests[0]["messages"][1]["content"] == [THINKING, TEXT, TOOL_USE]


def test_usage_is_reported_in_our_own_terms():
    client = _Client(["hi"], _message([TEXT]))
    end = _run(client)[-1]
    assert isinstance(end, TurnEnd)
    assert end.usage.input_tokens == 120
    assert end.usage.output_tokens == 45
    assert end.usage.cache_read_tokens == 1000
    assert end.usage.cache_write_tokens == 30


# --- the three errors -----------------------------------------------------------


def test_a_refusal_is_a_typed_error_not_text():
    client = _Client([], _message([], stop_reason="refusal"))
    with pytest.raises(ModelRefused):
        _run(client)


def test_a_cut_off_at_the_token_limit_is_a_typed_error():
    client = _Client(["Tell me "], _message([TEXT], stop_reason="max_tokens"))
    with pytest.raises(ModelCutOff):
        _run(client)


@pytest.mark.parametrize(
    "tool_use",
    [
        {**TOOL_USE, "input": {}},
        {**TOOL_USE, "input": {"worth_cents": 40000, "extra": 1}},
        {**TOOL_USE, "input": {"worth_cents": "a lot"}},
        {**TOOL_USE, "input": ["not", "an", "object"]},
        {**TOOL_USE, "name": "no_such_tool"},
    ],
)
def test_a_tool_input_that_does_not_match_its_schema_is_a_typed_error(tool_use):
    client = _Client([], _message([tool_use], stop_reason="tool_use"))
    with pytest.raises(BadToolInput):
        _run(client)


def test_a_tool_whose_spec_does_not_ask_for_strict_is_not_sent_strict():
    relaxed = ToolSpec(SPEC.name, SPEC.description, SPEC.input_schema, strict=False)
    client = _Client(["hi"], _message([TEXT]))
    _run(client, tools=[relaxed])
    assert "strict" not in client.requests[0]["tools"][0]


def test_an_error_from_the_providers_library_is_our_own_unreachable():
    import anthropic
    import httpx2

    from seams.model import ModelUnreachable

    def stream(**request):
        raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.test"))

    client = _Client([], _message([TEXT]))
    client.messages = SimpleNamespace(stream=stream)
    with pytest.raises(ModelUnreachable) as raised:
        _run(client)
    assert "anthropic" not in str(raised.value).lower()


def test_any_error_of_the_providers_library_is_our_own_unreachable():
    import anthropic

    from seams.model import ModelUnreachable

    def stream(**request):
        raise anthropic.AnthropicError("the credentials could not be read")

    client = _Client([], _message([TEXT]))
    client.messages = SimpleNamespace(stream=stream)
    with pytest.raises(ModelUnreachable):
        _run(client)


def test_a_connection_dropped_in_the_middle_of_a_reply_is_our_own_unreachable():
    import httpx2

    from seams.model import ModelUnreachable

    class _Dropped(_Stream):
        def __iter__(self):
            yield SimpleNamespace(type="text", text="Tell me ")
            raise httpx2.ReadError("the connection was closed")

    client = _Client([], _message([TEXT]))
    client.messages = SimpleNamespace(stream=lambda **request: _Dropped([], _message([TEXT])))
    with pytest.raises(ModelUnreachable) as raised:
        _run(client)
    assert "httpx" not in str(raised.value).lower()


def test_the_four_failures_are_one_family():
    from seams.model import (
        BadToolInput,
        ModelCutOff,
        ModelFailure,
        ModelRefused,
        ModelUnreachable,
    )

    for kind in (BadToolInput, ModelCutOff, ModelRefused, ModelUnreachable):
        assert issubclass(kind, ModelFailure)
