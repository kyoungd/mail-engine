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
from datetime import date
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import UUID

from derivation.readout import cards_per_customer
from domain.errors import ValidationError
from domain.types import ToolCall, ToolResult, ToolSpec, Usage
from seams.card_renderer import CardRenderer
from seams.directory import Centre, Directory, ListCriteria
from seams.model import ModelClient, ModelFailure
from derivation.campaign_step import campaign_step
from service import campaign_jobs, campaigns, cards, lists, queries, step_rules, waves


_LOG_ROWS_SHOWN = 100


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
    directory: Directory | None = None
    # The one thing the guide may start that runs on after its reply: a list fetch.
    start_fetch: Callable[[ListCriteria, tuple[str, ...]], UUID] | None = None
    asked: list[dict[str, Any]] = field(default_factory=list)
    # What the designer and the page builder cost, for the loop to add to the reply
    # that called them.
    spent: list[Usage] = field(default_factory=list)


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
        # The provider compiles every strict schema together and refuses a set that is
        # too large (met at 19 tools, and again at 23). Strict is kept for the tools
        # that change something; a tool that only reads is checked by the adapter.
        return ToolSpec(
            self.name, self.description, self.input_schema, strict=self.kind is not Kind.LOOK
        )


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


def _strip_step(context: Context) -> str:
    campaign = queries.get_campaign(context.campaign_id)
    return campaign_step(
        campaign, *cards.campaign_progress(context.campaign_id),
        queries.campaign_mailings(context.campaign_id),
    )


def _get_campaign(context: Context, given: dict[str, Any]) -> Output:
    campaign = queries.get_campaign(context.campaign_id)
    has_list, has_card, has_page = queries.campaign_made(context.campaign_id)
    return Output(
        json.dumps(
            {
                "name": campaign.name,
                "status": campaign.status,
                "question": campaign.question,
                "response_mode": campaign.response_mode,
                "customer_worth_cents": campaign.customer_worth_cents,
                "fit_warning": campaign.fit_warning,
                "has_a_list": has_list,
                "has_a_loaded_card": has_card,
                "has_a_loaded_page": has_page,
                "mailings": _mailing_lines(context),
                "step": _strip_step(context),
            }
        )
    )


def _read_log(context: Context, given: dict[str, Any]) -> Output:
    return Output(
        json.dumps(
            [
                {
                    "at": entry.at.isoformat(timespec="seconds"),
                    "who": entry.actor_email or entry.actor,
                    "action": entry.action,
                    "detail": entry.detail,
                }
                for entry in queries.campaign_log(context.campaign_id, limit=_LOG_ROWS_SHOWN)
            ]
        )
    )


def _get_business(context: Context, given: dict[str, Any]) -> Output:
    business = queries.get_business(context.business_id)
    return Output(
        json.dumps(
            {
                "name": business.name,
                "town": business.town,
                "phone": business.phone_e164,
                "web_address": business.web_address,
                "licence": business.licence,
                "page_name": business.page_name,
                "lead_email_is_set": business.lead_email is not None,
            }
        )
    )


def _set_business(context: Context, given: dict[str, Any]) -> Output:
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


def _build_page(context: Context, given: dict[str, Any]) -> Output:
    from guide.page_builder import build_page

    if context.model is None:
        raise ValidationError("no_builder", "no model is available to build a page")
    result = build_page(context, given["card_name"], given["brief"], context.model)
    return Output(
        json.dumps(
            {
                "card_name": result.card_name,
                "written": result.written,
                "cannot_be_done": result.cannot_be_done,
                "refused": result.refused,
                "attempts": result.attempts,
                "reasons": result.reasons,
                "problems": _problem_lines(result.problems),
            }
        ),
        pane={"show": "page", "card_name": result.card_name} if result.written else None,
    )


def _show_page(context: Context, given: dict[str, Any]) -> Output:
    problems = cards.page_problems(context.campaign_id, given["card_name"])
    if any(problem.name == "no_page" for problem in problems):
        raise ValidationError("no_page", f"card {given['card_name']} has no page yet")
    return Output(
        json.dumps({"card_name": given["card_name"], "problems": _problem_lines(problems)}),
        pane={"show": "page", "card_name": given["card_name"]},
    )


_CRITERIA: dict[str, dict[str, Any]] = {
    "categories": {
        "type": "array", "items": {"type": "string"},
        "description": "the directory's own category names, from list_categories",
    },
    "lat": {"type": ["number", "null"], "description": "the centre, from find_place"},
    "lon": {"type": ["number", "null"]},
    "radius_miles": {"type": ["number", "null"]},
    "postcodes": {
        "type": "array", "items": {"type": "string"},
        "description": "five-digit postcodes; empty for none",
    },
    "exclude_chains": {"type": "boolean"},
}


def _directory(context: Context) -> Directory:
    if context.directory is None:
        raise ValidationError("no_directory", "no business directory is set up here")
    return context.directory


def _criteria(given: dict[str, Any]) -> ListCriteria:
    centre = None
    if given["lat"] is not None and given["lon"] is not None:
        centre = Centre(lat=given["lat"], lon=given["lon"])
    return ListCriteria(
        categories=tuple(given["categories"]),
        centre=centre,
        radius_miles=given["radius_miles"],
        postcodes=tuple(given["postcodes"]),
        exclude_chains=given["exclude_chains"],
    )


def _the_list(context: Context) -> UUID:
    list_id = lists.latest_list(context.campaign_id)
    if list_id is None:
        raise ValidationError("no_list", "this campaign has no list yet")
    return list_id


def _list_categories(context: Context, given: dict[str, Any]) -> Output:
    word = given["word"].strip().lower().replace(" ", "_")
    every = _directory(context).categories()
    matching = [category for category in every if word in category]
    return Output(json.dumps({"matching": matching[:80], "categories_in_all": len(every)}))


def _find_place(context: Context, given: dict[str, Any]) -> Output:
    centre = _directory(context).locate(given["town"], given["region"])
    return Output(json.dumps({"lat": centre.lat, "lon": centre.lon}))


def _count_list(context: Context, given: dict[str, Any]) -> Output:
    criteria = _criteria(given)
    return Output(
        json.dumps({"matching": _directory(context).count(criteria)}),
        pane={"show": "list_preview", "criteria": criteria.as_dict()},
    )


def _request_do_not_mail(context: Context, given: dict[str, Any]) -> Output:
    found = queries.find_business_contacts(context.business_id, given["search"])
    if not found:
        raise ValidationError(
            "no_contact", "this business holds no contact with that phone number or name"
        )
    if len(found) > 1:
        return Output(
            json.dumps(
                {
                    "matches": [{"name": name, "town": town} for _, name, town in found],
                    "note": "More than one. Ask the owner which, then search again by "
                    "the full name or the phone number.",
                }
            )
        )
    contact_id = str(found[0][0])
    context.asked.append({"approve": "do_not_mail", "contact_id": contact_id})
    return Output(
        "waiting for the owner: the business and the button to stop mailing it are on "
        "the page now. Nothing is marked until the owner presses it, and the mark "
        "cannot be undone.",
        pane={"show": "do_not_mail", "contact_id": contact_id},
    )


def _record_monthly_amount(context: Context, given: dict[str, Any]) -> Output:
    campaigns.record_monthly_amount(context.campaign_id, given["cards"])
    return Output("recorded")


def _sample_list(context: Context, given: dict[str, Any]) -> Output:
    rows = _directory(context).sample(_criteria(given), 10)
    return Output(
        json.dumps(
            [{"name": row.name, "town": row.city, "category": row.category} for row in rows]
        )
    )


def _fetch_list(context: Context, given: dict[str, Any]) -> Output:
    criteria = _criteria({key: given[key] for key in _CRITERIA})
    matching = _directory(context).count(criteria)
    if context.start_fetch is None:
        raise ValidationError("no_directory", "a list cannot be fetched here")
    lists.agree_fetch(context.campaign_id, _directory(context), criteria)
    job_id = context.start_fetch(criteria, tuple(given["exclude_phones"]))
    return Output(
        json.dumps(
            {
                "started": True,
                "job": str(job_id),
                "matching": matching,
                "note": "The list is being fetched. Its result arrives with the owner's "
                "next message; job_status shows it sooner.",
            }
        )
    )


def _list_report(context: Context, given: dict[str, Any]) -> Output:
    report = lists.list_report(_the_list(context))
    return Output(
        json.dumps(
            {
                "found": report.found,
                "set_aside_before_loading": report.set_aside,
                "left_out_by_the_owner": report.excluded_by_owner,
                "waiting_for_a_later_cycle": report.waiting,
                "do_not_mail": report.do_not_mail,
                "undeliverable": report.undeliverable,
                "sharing_an_address": report.shared_address,
                "ready": report.ready,
                "directory_release": report.release,
                "fetched_on": report.fetched_at.date().isoformat(),
                "address_check_declined": report.check_declined_at is not None,
            }
        )
    )


def _job_status(context: Context, given: dict[str, Any]) -> Output:
    return Output(
        json.dumps(
            [
                {"kind": job.kind, "status": job.status, "result": job.result,
                 "error": job.error, "started": job.started_at.isoformat(timespec="minutes")}
                for job in campaign_jobs.campaign_jobs(context.campaign_id)
            ]
        )
    )


def _address_check_cost(context: Context, given: dict[str, Any]) -> Output:
    list_id = _the_list(context)
    return Output(
        json.dumps(
            {
                "unchecked_addresses": len(lists.unchecked_members(list_id)),
                "cost_cents": lists.address_check_cost(list_id),
            }
        )
    )


def _request_address_check(context: Context, given: dict[str, Any]) -> Output:
    list_id = _the_list(context)
    context.asked.append({"approve": "address_check", "list_id": str(list_id)})
    return Output(
        "waiting for the owner: the count, the cost and the buttons to approve or decline "
        "are on the page now. Nothing is checked or spent until the owner presses one.",
        pane={"show": "check", "list_id": str(list_id)},
    )


_MAILING = {"type": "integer", "enum": [1, 2, 3], "description": "which mailing of the cycle"}
_DATE = {"type": "string", "description": "a date as YYYY-MM-DD"}


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValidationError("bad_date", f"{text!r} is not a date as YYYY-MM-DD") from None


def _mailing(context: Context, number: int):
    for mailing in queries.campaign_mailings(context.campaign_id):
        if mailing.number == number:
            return mailing
    raise ValidationError(
        "no_mailing", f"this campaign has no mailing {number}; plan the cycle first"
    )


def _mailing_lines(context: Context) -> list[dict[str, Any]]:
    return [
        {
            "mailing": mailing.number,
            "date": mailing.scheduled_for.isoformat() if mailing.scheduled_for else None,
            "read_on": mailing.read_on.isoformat() if mailing.read_on else None,
            "status": mailing.status,
        }
        for mailing in queries.campaign_mailings(context.campaign_id)
    ]


def _plan_cycle(context: Context, given: dict[str, Any]) -> Output:
    campaigns.plan_cycle(
        context.campaign_id, _the_list(context), given["card_name"],
        _date(given["first_date"]), given["size"],
    )
    return Output(json.dumps({"planned": _mailing_lines(context)}))


def _reschedule_mailing(context: Context, given: dict[str, Any]) -> Output:
    campaigns.reschedule_mailing(_mailing(context, given["mailing"]).id, _date(given["new_date"]))
    return Output(json.dumps({"mailings": _mailing_lines(context)}))


def _preview_mailing(context: Context, given: dict[str, Any]) -> Output:
    mailing = _mailing(context, given["mailing"])
    preview = waves.preview_audience(mailing.id)
    return Output(
        json.dumps(
            {
                "mailing": mailing.number,
                "date": mailing.scheduled_for.isoformat() if mailing.scheduled_for else None,
                "read_on": mailing.read_on.isoformat() if mailing.read_on else None,
                "status": mailing.status,
                "cards": preview.count,
                "of_which_the_owner_s_own_sample_cards": preview.seed_count,
                "estimated_cost_cents": preview.estimated_cost_cents,
                "left_out_as_undeliverable": preview.excluded_undeliverable,
                "left_out_as_sharing_an_address": preview.deduped_delivery_point,
            }
        )
    )


def _request_mailing_approval(context: Context, given: dict[str, Any]) -> Output:
    mailing = _mailing(context, given["mailing"])
    step_rules.require_approval_can_be_asked(context.campaign_id, mailing.id)
    context.asked.append({"approve": "mailing", "wave_id": str(mailing.id)})
    return Output(
        "waiting for the owner: the count, a sample, the printer's proof, the cost, the "
        "date and the button to approve are on the page now. Nothing is approved, sent or "
        "spent until the owner presses it.",
        pane={"show": "approval", "wave_id": str(mailing.id)},
    )


def registry() -> list[Tool]:
    return [
        Tool(
            "read_log",
            "Read the campaign's record: every step you took and whether it was refused, "
            "and every sign-off of the owner, oldest first. It cannot be changed. Use it "
            "to answer what was done, when, and by whom.",
            _schema(),
            Kind.LOOK,
            _read_log,
        ),
        Tool(
            "list_categories",
            "Search the business directory's own category names for a word (for "
            "example 'plumb' or 'restaurant'). A list can only be asked for by these "
            "names. Propose the categories to the owner; do not pick silently.",
            _schema(word={"type": "string"}),
            Kind.LOOK,
            _list_categories,
        ),
        Tool(
            "find_place",
            "Find the middle of a town in the directory, as a latitude and longitude to "
            "measure a radius from. The region is the two-letter state. Slow the first "
            "time a town is asked for.",
            _schema(town={"type": "string"}, region={"type": "string"}),
            Kind.LOOK,
            _find_place,
        ),
        Tool(
            "count_list",
            "Count the businesses that match: the categories, and either a centre with "
            "a radius in miles, or postcodes, or both. Free and repeatable. It "
            "also puts the preview in front of the owner: the count, ten of the "
            "businesses, and where the list comes from and on what terms. A list can be "
            "fetched only for criteria whose preview was shown. Tell the owner the count.",
            _schema(**_CRITERIA),
            Kind.LOOK,
            _count_list,
        ),
        Tool(
            "sample_list",
            "Ten of the businesses that match, to show the owner what kind of business "
            "the list would hold.",
            _schema(**_CRITERIA),
            Kind.LOOK,
            _sample_list,
        ),
        Tool(
            "fetch_list",
            "Fetch the matching businesses and build this campaign's list from them. "
            "Public data: free, nothing is spent and nothing is sent. Only after the "
            "owner has agreed the categories, the area and the count. It is refused "
            "(list_not_agreed) until count_list has shown the preview of exactly these "
            "criteria and record_monthly_amount has been called. exclude_phones "
            "is the owner's existing customers' phone numbers to leave out; empty for "
            "none. It runs on after your reply.",
            _schema(
                **_CRITERIA,
                exclude_phones={"type": "array", "items": {"type": "string"}},
            ),
            Kind.MAKE,
            _fetch_list,
        ),
        Tool(
            "list_report",
            "This campaign's list in counts: found, set aside and why, and ready to "
            "mail. The parts sum to what was found.",
            _schema(),
            Kind.LOOK,
            _list_report,
        ),
        Tool(
            "job_status",
            "The campaign's recent long jobs (a list fetch, an address check) and how "
            "each ended.",
            _schema(),
            Kind.LOOK,
            _job_status,
        ),
        Tool(
            "address_check_cost",
            "How many of the list's addresses the post office has not been asked "
            "about, and what checking them would cost.",
            _schema(),
            Kind.LOOK,
            _address_check_cost,
        ),
        Tool(
            "request_address_check",
            "Put the address check in front of the owner to approve or decline. It "
            "costs money, so only the owner's button starts it. Call this after "
            "telling the owner the cost and what skipping the check is likely to waste.",
            _schema(),
            Kind.ASK,
            _request_address_check,
        ),
        Tool(
            "request_do_not_mail",
            "When someone has asked the business not to be mailed: find them among this "
            "business's own contacts, by phone number or by part of the name, and put "
            "them in front of the owner with the button that stops their mail for good. "
            "You cannot mark anyone; only the owner's button does, and it cannot be "
            "undone.",
            _schema(search={"type": "string", "description": "a phone number, or part of a name"}),
            Kind.ASK,
            _request_do_not_mail,
        ),
        Tool(
            "record_monthly_amount",
            "Record how many cards the owner has agreed to mail each time, once they "
            "have said the number. A list cannot be fetched before this is recorded, and "
            "the campaign's mailings are planned at this size. Record it again if the "
            "owner changes it.",
            _schema(cards={"type": "integer", "description": "cards for each mailing"}),
            Kind.MAKE,
            _record_monthly_amount,
        ),
        Tool(
            "plan_cycle",
            "Plan the campaign's mailings: three mailings of one loaded card to this "
            "campaign's list, four weeks apart. `size` is how many businesses the owner "
            "wants to mail each time; a list with more ready businesses is divided into "
            "slices of that size once, all three go to the first slice, and the rest are "
            "kept waiting for a later cycle. Nothing is approved, sent "
            "or spent: each mailing still needs the owner's own approval. Only after "
            "the owner has agreed the first date and the size.",
            _schema(
                card_name=_NAME, first_date=_DATE,
                size={
                    "type": ["integer", "null"],
                    "description": "businesses per mailing; null for the recorded monthly amount",
                },
            ),
            Kind.MAKE,
            _plan_cycle,
        ),
        Tool(
            "reschedule_mailing",
            "Move a mailing that has not been approved to another date. Later "
            "unapproved mailings of the cycle move by the same number of days.",
            _schema(mailing=_MAILING, new_date=_DATE),
            Kind.MAKE,
            _reschedule_mailing,
        ),
        Tool(
            "preview_mailing",
            "One mailing as it stands now: its date, the day it will be read, how many "
            "cards would be sent, and the estimated cost. State these to the owner "
            "before asking for approval.",
            _schema(mailing=_MAILING),
            Kind.LOOK,
            _preview_mailing,
        ),
        Tool(
            "request_mailing_approval",
            "Put a mailing in front of the owner to approve: the count, a sample, the "
            "printer's proof, the cost and the date, with the approve button. It costs "
            "money and cannot be undone once sent, so only the owner's button approves "
            "it. Call this after telling the owner the count and the cost. It is refused "
            "until the way of answering is recorded (no_response_mode), the address "
            "check has been run or declined by the owner (check_not_decided), and the "
            "card as it is loaded now has been shown with show_card (proof_not_shown).",
            _schema(mailing=_MAILING),
            Kind.ASK,
            _request_mailing_approval,
        ),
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
            "get_campaign",
            "This campaign as it stands now: its question, how readers respond, what "
            "has been made, its mailings and the step it is on.",
            _schema(),
            Kind.LOOK,
            _get_campaign,
        ),
        Tool(
            "get_business",
            "The business's record as it stands now, and whether the address that "
            "leads are emailed to has been set.",
            _schema(),
            Kind.LOOK,
            _get_business,
        ),
        Tool(
            "set_business",
            "Record the business's name, phone, web address, licence number and town, "
            "as the owner gives them. Pass null for one the owner has not given or "
            "that is not changing. The address leads are emailed to is not set here: "
            "only the owner can set it, on the page.",
            _schema(
                name=_OPTIONAL_TEXT,
                phone=_OPTIONAL_TEXT,
                web_address=_OPTIONAL_TEXT,
                licence=_OPTIONAL_TEXT,
                town=_OPTIONAL_TEXT,
            ),
            Kind.MAKE,
            _set_business,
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
            "build_page",
            "Have the page builder fill the landing page for a card that exists, and "
            "write it beside the card. The brief is what the builder cannot read off "
            "the card: call, form or both; what the owner promises happens next; any "
            "proof the owner gave (years in the town, one review and who said it); "
            "when the offer ends. It returns the builder's reasons and any problems "
            "the checker found, or what cannot be done on a standard page. A page the "
            "card already has is replaced.",
            _schema(card_name=_NAME, brief={"type": "string"}),
            Kind.MAKE,
            _build_page,
        ),
        Tool(
            "show_page",
            "Show a card's landing page in the pane, as a phone shows it, and return "
            "what the checker says about it.",
            _schema(card_name=_NAME),
            Kind.LOOK,
            _show_page,
        ),
        Tool(
            "load_card",
            "Make a checked card ready to be mailed by this campaign. Nothing is sent "
            "or spent. Do this once the owner is happy with the card and, for a "
            "campaign answered on a page, with its page: a card with no page, or with "
            "a form and no address to email a lead to, is refused.",
            _schema(card_name=_NAME),
            Kind.MAKE,
            _load_card,
        ),
    ]


def run_tool(tools: list[Tool], context: Context, call: ToolCall) -> tuple[ToolResult, Output | None]:
    """Run one call and write it to the campaign's record. A refusal by a verb goes
    back to the model as an error result with the code and the detail. A failure of the
    model a tool itself calls is recorded and raised for the loop to say; any other
    exception stops the turn."""
    given = dict(call.input) if isinstance(call.input, dict) else {"input": call.input}
    if isinstance(given.get("exclude_phones"), list):
        # The log is never edited, so a number written to it could never be removed.
        given["exclude_phones"] = {"count": len(given["exclude_phones"])}
    if call.name == "request_do_not_mail" and "search" in given:
        given["search"] = "(not kept)"
    tool = next((tool for tool in tools if tool.name == call.name), None)
    refusal: ValidationError | None = None
    output: Output | None = None
    if tool is None:
        refusal = ValidationError("no_tool", f"there is no tool named {call.name}")
    else:
        try:
            output = tool.handler(context, call.input)
        except ValidationError as refused:
            refusal = refused
        except ModelFailure:
            campaigns.log_action(
                context.campaign_id, "guide", call.name,
                {"input": given, "refused": True, "code": "model_failed",
                 "why": "the model this step needs did not answer"},
            )
            raise
        except Exception as crash:
            campaigns.log_action(
                context.campaign_id, "guide", call.name,
                {"input": given, "refused": True, "code": "crashed",
                 "why": f"the step stopped on an error ({type(crash).__name__})"},
            )
            raise
    campaigns.log_action(
        context.campaign_id, "guide", call.name,
        {"input": given, "refused": False} if refusal is None
        else {"input": given, "refused": True, "code": refusal.code, "why": str(refusal)},
    )
    if refusal is not None or output is None:
        assert refusal is not None
        return ToolResult(call.id, f"{refusal.code}: {refusal}", True), None
    return ToolResult(call.id, output.content), output
