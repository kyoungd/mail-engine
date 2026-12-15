"""A card in a campaign's folder becomes a variant (implementation-plan.md 2.4, 2.5).

A card is named and lives at `cards/<card-name>/` in its campaign's folder; no verb
takes a path. It is checked with the campaign's response mode, and a refused card
creates nothing. Its stored name is the campaign's folder and the card's name joined
by hyphens: variant names are unique across the whole table, and the folder already
is.

In a campaign answered on a page, the landing address is set here from the business's
page name and LANDING_DOMAIN, never taken from the card: a card that points elsewhere
would print, and its responses would never be counted.

Only loading requires the page (implementation-plan.md 5.1): a campaign answered on a
page takes no card without one, or with a page the checker refuses. Checking a card
never judges its page, so the designer is not refused for a page it does not write.
"""

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any
from uuid import UUID

from db.readonly import readonly_connection
from domain.errors import ValidationError
from seams.card_renderer import CardRenderer
from service.campaigns import log_action, log_once, require_fit_check, write_whole
from service.card_check import BLEED_INCHES, Problem, check_card
from service.page_check import check_page
from service.queries import campaign_made, get_business, get_campaign
from service.waves import create_variant, update_variant

_CARD_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_PRINTED_ADDRESS = re.compile(r"([\w-]+(?:\.[\w-]+)+)[^\s<>\"']*\{\{\s*mailer_code\s*\}\}")
_CARD_FILES = ("front.html", "back.html", "variant.json")
_CARRIED = ("size", "mail_type", "qr", "offer_code")


def _campaign(campaign_id: UUID) -> tuple[str, str | None, str | None, str | None]:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select c.folder, c.response_mode, c.question, b.page_name "
                "from campaigns c join businesses b on b.id = c.business_id "
                "where c.id = %s",
                (campaign_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")
    return row[0], row[1], row[2], row[3]


def _card_folder(folder: str, card_name: str) -> Path:
    if not _CARD_NAME.fullmatch(card_name):
        raise ValidationError(
            "bad_card_name",
            f"{card_name!r} is not a card name: lowercase letters, digits and hyphens",
        )
    root = os.environ.get("CAMPAIGNS_ROOT")
    if not root:
        raise RuntimeError("CAMPAIGNS_ROOT is not set")
    return Path(root) / folder / "cards" / card_name


def campaign_progress(campaign_id: UUID) -> tuple[bool, bool, bool]:
    """What the strip is decided from: whether the campaign has a list, a designed card
    in its folder, and a designed card with its page."""
    folder, _, _, _ = _campaign(campaign_id)
    cards = _card_folder(folder, "x").parent
    designed = [
        card for card in (cards.iterdir() if cards.is_dir() else ())
        if all((card / name).is_file() for name in _CARD_FILES)
    ]
    return (
        campaign_made(campaign_id)[0],
        bool(designed),
        any((card / "page.json").is_file() for card in designed),
    )


def landing_host(campaign_id: UUID) -> str | None:
    """The host a page campaign's cards must print, or None for a call-only campaign.
    Refuses (`no_page_name`) when a page is wanted and the business holds no name."""
    _, response_mode, _, page_name = _campaign(campaign_id)
    if response_mode == "call":
        return None
    if not page_name:
        raise ValidationError(
            "no_page_name",
            "the business has no page name, so the card's web address leads nowhere",
        )
    domain = os.environ.get("LANDING_DOMAIN")
    if not domain:
        raise RuntimeError("LANDING_DOMAIN is not set")
    return f"{page_name}.{domain}"


def address_problem(campaign_id: UUID, card_name: str) -> Problem | None:
    """The refusal `load_card` would give for a back that prints another site's
    address, as a Problem, so a card can be told before it is loaded."""
    host = landing_host(campaign_id)
    if host is None:
        return None
    back = read_card_side(campaign_id, card_name, "back")
    printed = {h.lower() for h in _PRINTED_ADDRESS.findall(back)}
    if printed == {host}:
        return None
    return Problem(
        "wrong_address",
        "back",
        True,
        f"the back must print {host}/{{{{mailer_code}}}}; it prints "
        f"{', '.join(sorted(printed)) or 'no address carrying the code'}",
    )


def write_card(
    campaign_id: UUID, card_name: str, front: str, back: str, meta: dict[str, Any]
) -> None:
    """Write a card's three files into the campaign's folder, replacing any there."""
    folder, _, _, _ = _campaign(campaign_id)
    card = _card_folder(folder, card_name)
    card.mkdir(parents=True, exist_ok=True)
    write_whole(card / "front.html", front)
    write_whole(card / "back.html", back)
    write_whole(card / "variant.json", json.dumps(meta, indent=2) + "\n")


def write_page(campaign_id: UUID, card_name: str, page: dict[str, Any]) -> None:
    """Write a card's page beside it, replacing any there."""
    folder, _, _, _ = _campaign(campaign_id)
    card = _card_folder(folder, card_name)
    if not card.is_dir():
        raise ValidationError("no_card", f"the campaign has no card named {card_name}")
    write_whole(card / "page.json", json.dumps(page, indent=2) + "\n")


def read_card(campaign_id: UUID, card_name: str) -> dict[str, Any]:
    """The card's creative as its files give it, with its page if it has one."""
    folder, _, _, _ = _campaign(campaign_id)
    return _read_card(folder, card_name)[0]


def page_problems(campaign_id: UUID, card_name: str) -> list[Problem]:
    """What the page checker says of a card's page. The card itself is not judged."""
    business = get_business(get_campaign(campaign_id).business_id)
    return check_page(read_card(campaign_id, card_name), business)


def read_card_side(campaign_id: UUID, card_name: str, side: str) -> str:
    if side not in ("front", "back"):
        raise ValidationError("bad_side", "side must be 'front' or 'back'")
    folder, _, _, _ = _campaign(campaign_id)
    path = _card_folder(folder, card_name) / f"{side}.html"
    if not path.is_file():
        raise ValidationError("no_card", f"the campaign has no card named {card_name}")
    return path.read_text()


def side_checksum(html: str) -> str:
    return hashlib.sha256(html.encode()).hexdigest()[:16]


def show_card_side(campaign_id: UUID, card_name: str, side: str) -> str:
    """One side of a card for the pane, and a row in the record that it was shown as
    it stands (PRD section 6, rule 3: the owner sees the card before approval is asked)."""
    html = read_card_side(campaign_id, card_name, side)
    log_once(
        campaign_id, "system", "card_shown",
        {"card_name": card_name, "side": side, "checksum": side_checksum(html)},
    )
    return html


def _read_card(folder: str, card_name: str) -> tuple[dict[str, Any], str | None]:
    """The card's creative as its files give it, and its own hypothesis if it has one."""
    card = _card_folder(folder, card_name)
    if not card.is_dir():
        raise ValidationError("no_card", f"the campaign has no card named {card_name}")
    missing = [name for name in _CARD_FILES if not (card / name).is_file()]
    if missing:
        raise ValidationError(
            "missing_file", f"card {card_name} is missing: {', '.join(missing)}"
        )
    meta = json.loads((card / "variant.json").read_text())
    creative: dict[str, Any] = {
        "front": (card / "front.html").read_text(),
        "back": (card / "back.html").read_text(),
        **{key: meta[key] for key in _CARRIED if key in meta},
    }
    creative.setdefault("mail_type", "usps_first_class")
    if (card / "page.json").is_file():
        creative["page"] = json.loads((card / "page.json").read_text())
    return creative, meta.get("hypothesis")


def _problems(
    creative: dict[str, Any], response_mode: str | None, renderer: CardRenderer | None
) -> list[Problem]:
    problems = check_card(creative, response_mode or "page")
    if renderer is None or any(problem.refuses for problem in problems):
        return problems
    width, height = BLEED_INCHES[creative["size"]]
    for side in ("front", "back"):
        if renderer.render(creative[side], width, height).overflows:
            problems.append(
                Problem("overflow", side, False, f"the {side}'s content runs off the card")
            )
    return problems


def card_problems(
    campaign_id: UUID, card_name: str, renderer: CardRenderer | None = None
) -> list[Problem]:
    folder, response_mode, _, _ = _campaign(campaign_id)
    creative, _ = _read_card(folder, card_name)
    return _problems(creative, response_mode, renderer)


def load_card(
    campaign_id: UUID, card_name: str, renderer: CardRenderer | None = None
) -> UUID:
    folder, response_mode, question, page_name = _campaign(campaign_id)
    creative, own_hypothesis = _read_card(folder, card_name)

    found = _problems(creative, response_mode, renderer)
    advice = [p.name for p in found if not p.refuses]
    refusing = [p for p in found if p.refuses]
    if refusing:
        raise ValidationError(
            "card_refused",
            f"card {card_name} is refused: "
            + "; ".join(
                f"{p.name}{f' ({p.side})' if p.side else ''}: {p.detail}" for p in refusing
            ),
        )
    if question is None:
        raise ValidationError("no_hypothesis", f"campaign {campaign_id} has no question yet")
    require_fit_check(campaign_id)

    if response_mode in ("page", "both"):
        host = landing_host(campaign_id)
        printed = {h.lower() for h in _PRINTED_ADDRESS.findall(creative["back"])}
        if printed != {host}:
            raise ValidationError(
                "wrong_address",
                f"the back must print {host}/{{{{mailer_code}}}}; "
                f"it prints {', '.join(sorted(printed))}",
            )
        creative["landing_url"] = f"https://{host}/{{{{mailer_code}}}}"

        if "page" not in creative:
            raise ValidationError(
                "no_page", f"card {card_name} has no page, and this campaign is answered on one"
            )
        business = get_business(get_campaign(campaign_id).business_id)
        found = check_page(creative, business)
        advice += [p.name for p in found if not p.refuses]
        refusing = [p for p in found if p.refuses]
        if refusing:
            raise ValidationError(
                "page_refused",
                f"card {card_name}'s page is refused: "
                + "; ".join(f"{p.name}: {p.detail}" for p in refusing),
            )
        if creative["page"]["action"] in ("form", "both") and not business.lead_email:
            raise ValidationError(
                "no_lead_email",
                "the page has a form, and the business has no address to send a lead to",
            )

    name = f"{folder.replace('/', '-')}-{card_name}"
    hypothesis = own_hypothesis or question
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id from variants where name = %s and campaign_id = %s",
                (name, campaign_id),
            )
            existing = cur.fetchone()
    if existing is None:
        variant_id = create_variant(name, hypothesis, creative, campaign_id=campaign_id)
    else:
        try:
            update_variant(existing[0], name, hypothesis, creative)
        except ValidationError as refusal:
            if refusal.code != "frozen":
                raise
            raise ValidationError(
                "card_frozen",
                f"card {card_name} is in an approved mailing; a revision needs a new card name",
            ) from None
        variant_id = existing[0]
    if advice:
        log_action(
            campaign_id, "guide", "loaded_over_advice",
            {"card_name": card_name, "advice": advice},
        )
    return variant_id
