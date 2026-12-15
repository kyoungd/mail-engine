"""The model seam (PRD SR-6; implementation-plan.md 3.1). The guide talks to a model
through this Protocol and our own types; the provider's data model, errors and
payload shapes never leak above its adapter.

`Turn.blocks` and `TurnEnd.blocks` are the provider's own content. They are stored and
sent back unchanged within one sitting, and nothing but the adapter reads them.
"""

from collections.abc import Iterator
from typing import Protocol

from domain.types import TextDelta, ToolCall, ToolSpec, Turn, TurnEnd

ModelEvent = TextDelta | ToolCall | TurnEnd


class ModelFailure(RuntimeError):
    """A reply that did not arrive whole. Its four kinds are below."""


class ModelRefused(ModelFailure):
    """The model declined to answer."""


class ModelCutOff(ModelFailure):
    """The reply hit the token limit before it was finished."""


class BadToolInput(ModelFailure):
    """The model asked for a tool that does not exist, or with input that does not
    match the tool's schema."""


class ModelUnreachable(ModelFailure):
    """The provider could not be reached or answered with an error of its own."""


class ModelClient(Protocol):
    @property
    def name(self) -> str:
        """The model's name, as it is stored beside what a reply cost."""
        ...

    def run_turn(
        self, system: str, turns: list[Turn], tools: list[ToolSpec]
    ) -> Iterator[ModelEvent]:
        """Send one sitting's turns and yield the reply: text as it is written, each
        tool call, and one TurnEnd last. Raises ModelRefused, ModelCutOff or
        BadToolInput; never returns one of those as text."""
        ...
