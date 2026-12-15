"""Anthropic's models behind the model seam (implementation-plan.md 3.2), through the
official library. The library's client is injected.

- Streaming, adaptive thinking, effort set explicitly.
- The system text carries the cache marker; tools render before it, so one marker
  caches both. Tools are sent in name order so the cached prefix never reorders.
- The reply's content blocks come back in `TurnEnd.blocks` as plain dicts and are sent
  back unchanged on the next turn of the sitting: the model's reasoning blocks are only
  valid in the conversation that produced them (correction C9).
- A tool's input is checked against its schema here as well as by the provider
  (`strict`), so a bad call is a typed error and never reaches a handler. The
  provider refuses a request whose strict schemas compile too large (found 2026-12-11
  at 19 tools, and again at 23), so a tool is sent as strict only when its spec asks
  for it and it takes input. `tests/model/test_guide_tools_live.py` sends the whole
  registry to the real model.
"""

from collections.abc import Iterator
from typing import Any

import anthropic
import httpx2

from domain.types import TextDelta, ToolCall, ToolSpec, Turn, TurnEnd, Usage
from seams.model import (
    BadToolInput,
    ModelCutOff,
    ModelEvent,
    ModelRefused,
    ModelUnreachable,
)

_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "object": (dict,),
    "array": (list,),
}


def _matches(value: Any, json_type: str) -> bool:
    if isinstance(value, bool) and json_type != "boolean":
        return False
    return isinstance(value, _JSON_TYPES[json_type])


def _check_input(call: dict[str, Any], tools: dict[str, ToolSpec]) -> None:
    spec = tools.get(call["name"])
    if spec is None:
        raise BadToolInput(f"the model asked for a tool that does not exist: {call['name']}")
    given = call["input"]
    if not isinstance(given, dict):
        raise BadToolInput(f"{spec.name}: the input is not an object")
    properties = spec.input_schema.get("properties", {})
    missing = [key for key in spec.input_schema.get("required", []) if key not in given]
    if missing:
        raise BadToolInput(f"{spec.name}: missing {', '.join(missing)}")
    unknown = [key for key in given if key not in properties]
    if unknown and spec.input_schema.get("additionalProperties") is False:
        raise BadToolInput(f"{spec.name}: unknown {', '.join(unknown)}")
    for key, value in given.items():
        json_type = properties.get(key, {}).get("type")
        if isinstance(json_type, str) and json_type in _JSON_TYPES:
            if not _matches(value, json_type):
                raise BadToolInput(f"{spec.name}: {key} is not {json_type}")


def _message(turn: Turn) -> dict[str, Any]:
    if turn.role == "tool":
        return {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": result.call_id,
                    "content": result.content,
                    **({"is_error": True} if result.is_error else {}),
                }
                for result in turn.results
            ],
        }
    if turn.role == "guide":
        return {
            "role": "assistant",
            "content": turn.blocks or [{"type": "text", "text": turn.text}],
        }
    return {"role": "user", "content": [{"type": "text", "text": turn.text}]}


class AnthropicModel:
    def __init__(
        self, client: Any, model: str, effort: str = "high", max_tokens: int = 16000
    ) -> None:
        self.client = client
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

    @property
    def name(self) -> str:
        return self.model

    def run_turn(
        self, system: str, turns: list[Turn], tools: list[ToolSpec]
    ) -> Iterator[ModelEvent]:
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": self.effort},
            "system": [
                {"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}
            ],
            "messages": [_message(turn) for turn in turns],
        }
        if tools:
            request["tools"] = [
                {
                    "name": spec.name,
                    "description": spec.description,
                    "input_schema": spec.input_schema,
                    **(
                        {"strict": True}
                        if spec.strict and spec.input_schema.get("properties")
                        else {}
                    ),
                }
                for spec in sorted(tools, key=lambda spec: spec.name)
            ]
        try:
            with self.client.messages.stream(**request) as stream:
                for event in stream:
                    if event.type == "text":
                        yield TextDelta(event.text)
                message = stream.get_final_message()
        except (anthropic.AnthropicError, httpx2.HTTPError) as error:
            raise ModelUnreachable(
                f"the model could not be reached ({type(error).__name__})"
            ) from error

        if message.stop_reason == "refusal":
            raise ModelRefused("the model declined to answer")
        if message.stop_reason == "max_tokens":
            raise ModelCutOff(f"the reply was cut off at {self.max_tokens} tokens")

        blocks = [block.to_dict() for block in message.content]
        by_name = {spec.name: spec for spec in tools}
        calls = [block for block in blocks if block.get("type") == "tool_use"]
        for call in calls:
            _check_input(call, by_name)
        for call in calls:
            yield ToolCall(id=call["id"], name=call["name"], input=call["input"])
        usage = message.usage
        yield TurnEnd(
            stop="tool" if calls else "end",
            blocks=blocks,
            usage=Usage(
                input_tokens=usage.input_tokens or 0,
                output_tokens=usage.output_tokens or 0,
                cache_read_tokens=usage.cache_read_input_tokens or 0,
                cache_write_tokens=usage.cache_creation_input_tokens or 0,
            ),
        )
