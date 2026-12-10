"""The guide's tools (chat-flow.md section 2; implementation-plan.md 3.3).

Every tool is one of three kinds, fixed here in code:

- LOOK reads. MAKE drafts: nothing leaves the building and nothing is spent.
- ASK is for anything that spends or cannot be undone. An ASK tool has NO effect of
  its own: its handler records that an approval is wanted and returns "waiting for
  the owner". The verb that spends is called only by the web route behind the
  button, so the guide has no path to it.

A handler is called with a Context that carries the campaign and the business of the
sitting. No tool takes a campaign or a business as input, so a model cannot be talked
into reaching another one.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import UUID

from derivation.readout import cards_per_customer
from domain.errors import ValidationError
from domain.types import ToolCall, ToolResult, ToolSpec
from seams.card_renderer import CardRenderer
from seams.model import ModelClient
from service import campaigns, cards


class Kind(StrEnum):
    LOOK = "look"
    MAKE = "make"
    ASK = "ask"


@dataclass
class Context:
    campaign_id: UUID
    business_id: UUID
    piece_cents: int
    model: ModelClient | None = None
    renderer: CardRenderer | None = None
    asked: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class Output:
    content: str
    pane: dict[str, Any] | None = None


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    kind: Kind
    handler: Callable[[Context, dict[str, Any]], Output]

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.input_schema)


def _schema(**properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_NAME = {"type": "string", "description": "lowercase letters, digits and hyphens"}
_OPTIONAL_TEXT = {"type": ["string", "null"]}


def _problem_lines(problems: list[cards.Problem]) -> list[str]:
    return [
        f"{'REFUSED' if p.refuses else 'advice'} {p.name}"
        f"{f' ({p.side})' if p.side else ''}: {p.detail}"
        for p in problems
    ]


def _fit_check(context: Context, given: dict[str, Any]) -> Output:
    worth = given["worth_cents"]
    if worth <= 0:
        raise ValidationError("bad_worth", "a customer's worth must be more than zero")
    count = cards_per_customer(worth, context.piece_cents)
    return Output(
        json.dumps(
            {
                "piece_cents": context.piece_cents,
                "worth_cents": worth,
                "cards_per_customer": count,
                "meaning": (
                    f"Mail pays if one customer comes from every {count} cards or fewer. "
                    "This is a calculation, not a judgment."
                ),
            }
        )
    )


def _record_fit_check(context: Context, given: dict[str, Any]) -> Output:
    campaigns.record_fit_check(
        context.campaign_id, given["worth_cents"], given["question"], given["warning"]
    )
    return Output("recorded")


def _set_response_mode(context: Context, given: dict[str, Any]) -> Output:
    campaigns.set_response_mode(context.campaign_id, given["mode"])
    return Output("recorded")


def _set_business_details(context: Context, given: dict[str, Any]) -> Output:
    fields = {key: value for key, value in given.items() if value is not None}
    if fields:
        campaigns.update_business(context.business_id, **fields)
    return Output("recorded")


def _claim_page_name(context: Context, given: dict[str, Any]) -> Output:
    campaigns.claim_page_name(context.business_id, given["page_name"])
    return Output("recorded")


def _design_card(context: Context, given: dict[str, Any]) -> Output:
    from guide.designer import design_card

    if context.model is None:
        raise ValidationError("no_designer", "no model is available to design a card")
    result = design_card(
        context, given["brief"], given["card_name"], context.model, context.renderer
    )
    return Output(
        json.dumps(
            {
                "card_name": result.card_name,
                "written": True,
                "refused": result.refused,
                "attempts": result.attempts,
                "reasons": result.reasons,
                "problems": _problem_lines(result.problems),
            }
        ),
        pane={"show": "card", "card_name": result.card_name},
    )


def _load_card(context: Context, given: dict[str, Any]) -> Output:
    variant_id = cards.load_card(context.campaign_id, given["card_name"], context.renderer)
    return Output(
        json.dumps({"loaded": True, "variant_id": str(variant_id)}),
        pane={"show": "card", "card_name": given["card_name"]},
    )


def _show_card(context: Context, given: dict[str, Any]) -> Output:
    problems = cards.card_problems(context.campaign_id, given["card_name"], context.renderer)
    return Output(
        json.dumps({"card_name": given["card_name"], "problems": _problem_lines(problems)}),
        pane={"show": "card", "card_name": given["card_name"]},
    )


def registry() -> list[Tool]:
    return [
        Tool(
            "fit_check",
            "Work out how many cards one customer's worth pays for. Call this whenever "
            "the owner says what a new customer is worth; state the number it returns "
            "and say that it is a calculation. Never do this arithmetic yourself.",
            _schema(worth_cents={"type": "integer", "description": "in cents"}),
            Kind.LOOK,
            _fit_check,
        ),
        Tool(
            "record_fit_check",
            "Record the outcome of the fit check once the owner has agreed the "
            "campaign's question: what a customer is worth, the question in the "
            "owner's words, and a warning if you advised that mail may not pay and the "
            "owner chose to go on (null if there was none). Required before any card.",
            _schema(
                worth_cents={"type": "integer", "description": "in cents"},
                question={"type": "string"},
                warning=_OPTIONAL_TEXT,
            ),
            Kind.MAKE,
            _record_fit_check,
        ),
        Tool(
            "set_response_mode",
            "Record how readers of the card respond: on a landing page, by phone call, "
            "or both. Ask the owner; do not assume.",
            _schema(mode={"type": "string", "enum": ["page", "call", "both"]}),
            Kind.MAKE,
            _set_response_mode,
        ),
        Tool(
            "set_business_details",
            "Record the business's phone, web address, licence number and town, as the "
            "owner gives them. Pass null for one the owner has not given.",
            _schema(
                phone=_OPTIONAL_TEXT,
                web_address=_OPTIONAL_TEXT,
                licence=_OPTIONAL_TEXT,
                town=_OPTIONAL_TEXT,
            ),
            Kind.MAKE,
            _set_business_details,
        ),
        Tool(
            "claim_page_name",
            "Claim the short name in the business's landing address. Needed before a "
            "card for a campaign answered on a page. Agree the name with the owner.",
            _schema(page_name=_NAME),
            Kind.MAKE,
            _claim_page_name,
        ),
        Tool(
            "design_card",
            "Have the designer draft a card and write it to the campaign's folder. The "
            "brief is everything the designer needs: the offer, the reader, the "
            "headline idea, and anything the owner insisted on. It returns the "
            "designer's reasons and any problems the checker found. A card name the "
            "campaign already has is replaced.",
            _schema(card_name=_NAME, brief={"type": "string"}),
            Kind.MAKE,
            _design_card,
        ),
        Tool(
            "show_card",
            "Show a card in the pane and return what the checker says about it.",
            _schema(card_name=_NAME),
            Kind.LOOK,
            _show_card,
        ),
        Tool(
            "load_card",
            "Make a checked card ready to be mailed by this campaign. Nothing is sent "
            "or spent. Do this once the owner is happy with the card.",
            _schema(card_name=_NAME),
            Kind.MAKE,
            _load_card,
        ),
    ]


def run_tool(tools: list[Tool], context: Context, call: ToolCall) -> tuple[ToolResult, Output | None]:
    """Run one call. A refusal by a verb goes back to the model as an error result
    with the code and the detail; any other exception stops the turn."""
    tool = next((tool for tool in tools if tool.name == call.name), None)
    if tool is None:
        return ToolResult(call.id, f"no_tool: there is no tool named {call.name}", True), None
    try:
        output = tool.handler(context, call.input)
    except ValidationError as refusal:
        return ToolResult(call.id, f"{refusal.code}: {refusal}", True), None
    return ToolResult(call.id, output.content), output
