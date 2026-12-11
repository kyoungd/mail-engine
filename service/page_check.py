"""What the page builder supplied, checked before the owner sees it and again before
a card is loaded (landing-flow.md step 4; implementation-plan.md 5.1).

The page is a standard page that is filled, not written: its fields are words and a
few choices, shown by one template. So what can go wrong is small, and all of it is
checked here. A refusal means the page would mislead the reader or is not plain text;
advice is the owner's to overrule.
"""

import re
from datetime import date
from typing import Any

from domain.phone import to_e164
from domain.types import Business
from service.card_check import Problem, visible_text

ACTIONS = ("call", "form", "both")
COLOURS = ("background", "text", "accent")
LONG_PAGE_WORDS = 120
_REQUIRED = ("headline", "offer", "button_text", "next_promise")
_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
_PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
_MARKUP = re.compile(r"[<>]|\{\{|&[#\w]+;")


def _problem(name: str, refuses: bool, detail: str) -> Problem:
    return Problem(name, "page", refuses, detail)


def _plain(text: str) -> str:
    text = text.lower().replace("\u2019", "'").replace("\u2018", "'")
    return " ".join(re.sub(r"[^\w$%' ]+", " ", text).split())


def text_fields(page: dict[str, Any]) -> dict[str, str]:
    """Every field of a page that is shown as words, by name."""
    proof = page.get("proof") or {}
    review = proof.get("review") or {}
    fields = {name: page.get(name) for name in _REQUIRED}
    fields.update(
        {
            "proof.licence": proof.get("licence"),
            "proof.years": proof.get("years"),
            "proof.review.text": review.get("text"),
            "proof.review.name": review.get("name"),
        }
    )
    return {name: value for name, value in fields.items() if isinstance(value, str)}


def check_page(creative: dict[str, Any], business: Business) -> list[Problem]:
    page = creative.get("page")
    if not isinstance(page, dict):
        return [_problem("no_page", True, "the card has no page")]
    problems: list[Problem] = []
    fields = text_fields(page)

    for name in _REQUIRED:
        if not fields.get(name, "").strip():
            problems.append(_problem("missing_section", True, f"the page has no {name}"))
    if page.get("action") not in ACTIONS:
        problems.append(
            _problem("missing_section", True, f"the action must be one of {', '.join(ACTIONS)}")
        )
    elif page["action"] in ("call", "both") and not business.phone_e164:
        problems.append(
            _problem("no_phone", True, "a call button needs the business's phone number")
        )

    card = _plain(
        visible_text(creative.get("front") or "") + " " + visible_text(creative.get("back") or "")
    )
    for name in ("headline", "offer"):
        words = _plain(fields.get(name, ""))
        if words and words not in card:
            problems.append(
                _problem("not_on_card", True, f"the {name} is not the card's own words")
            )

    for name, value in fields.items():
        if _MARKUP.search(value):
            problems.append(
                _problem("markup", True, f"{name} holds markup; a page's fields are plain text")
            )
        if name == "proof.licence":
            continue
        for number in _PHONE.findall(value):
            if to_e164(number) != business.phone_e164:
                problems.append(
                    _problem(
                        "wrong_phone", True,
                        f"{name} gives the number {number.strip()}, which is not the business's",
                    )
                )

    ends = page.get("offer_ends")
    if ends is not None:
        try:
            date.fromisoformat(ends)
        except (TypeError, ValueError):
            problems.append(
                _problem("bad_date", True, "offer_ends must be a date as YYYY-MM-DD, or absent")
            )

    colours = page.get("colours") or {}
    for name in COLOURS:
        value = colours.get(name)
        if not isinstance(value, str) or not _HEX.fullmatch(value):
            problems.append(
                _problem("bad_colour", True, f"the {name} colour must be a plain hex value")
            )

    proof = page.get("proof") or {}
    if not any(proof.get(key) for key in ("licence", "years", "review")):
        problems.append(
            _problem("no_proof", False, "the page shows nothing that proves the business is real")
        )
    words = sum(len(value.split()) for value in fields.values())
    if words > LONG_PAGE_WORDS:
        problems.append(
            _problem(
                "long_page", False,
                f"the page runs to {words} words; a reader from a card needs under "
                f"{LONG_PAGE_WORDS}",
            )
        )
    return problems
