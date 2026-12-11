"""The model tier: the real provider accepts the guide's whole tool registry. A fake
model takes any tool list; the provider compiles the strict schemas together and
refuses a set that is too large. Found in the browser on 2026-12-11, at 19 tools."""

import os

import pytest

from domain.types import Turn, TurnEnd
from guide.tools import registry

pytestmark = pytest.mark.model


def test_the_real_model_accepts_every_tool_the_guide_has(record_cost):
    missing = [name for name in ("ANTHROPIC_API_KEY", "GUIDE_MODEL") if not os.environ.get(name)]
    if missing:
        reason = f"{', '.join(missing)} not set: the tool registry is not sent to the real model"
        if os.environ.get("STRICT") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    import anthropic

    from seams.anthropic_model import AnthropicModel

    model = AnthropicModel(anthropic.Anthropic(), model=os.environ["GUIDE_MODEL"])
    events = list(model.run_turn(
        "Reply with the one word: ready.",
        [Turn(role="owner", text="Are you there?")],
        [tool.spec for tool in registry()],
    ))
    end = events[-1]
    assert isinstance(end, TurnEnd)
    record_cost(end.usage)
