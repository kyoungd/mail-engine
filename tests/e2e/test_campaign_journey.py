"""E2E journeys: an owner's first campaign, from signing in to the first mailing sent
(use-cases.md steps 1 to 22; implementation-plan.md 8.4).

Three journeys, one for each case in use-cases.md: readers respond on a landing page
(case 1), by phone only (case 2), or either way (case 3). Each goes through the real
web application, signed in by a real emailed link, and the real database, with the
example's own figures: 412 found, 97 set aside, 315 ready, 300 after the address
check, 300 cards and one to the owner's own address for $261.87.

Fakes only where the real thing is impossible offline: the model (a script), the
business directory, the post office check, the printer, and the mail socket.

Marked `e2e`: the default suite deselects it; run with `make e2e`.
"""

import json
import re
import warnings
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from domain.types import ToolCall
from seams.directory import CLOSED
from seams.fakes import FakeDirectory, FakeMailer, FakeModel, FakePrintApi, FakeReply
from service.auth import add_user
from service.campaigns import read_state
from service.contacts import ensure_seed_contacts
from service.lists import latest_list, list_report
from service.queries import (
    campaign_mailings,
    get_business,
    campaign_log,
    get_campaign,
    get_variant,
    get_wave,
    list_all_campaigns,
)
from tests.acceptance.test_address_check import EachAddressVerifier
from tests.places import phone, place
from web.background import start_job_inline

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web import api as private  # noqa: E402
    from web.public import _mailer as _lead_mailer  # noqa: E402
    from web.public import app as public_app  # noqa: E402

pytestmark = pytest.mark.e2e

OWNER = "dana@smith-plumbing.example"
HOST = "https://testserver"
PASSWORD = "the-drop-password"
FIRST = datetime.now(UTC).date() + timedelta(days=2)
HEADLINE = "A slow drain on a Friday night costs you tables."
OFFER = "$49 drain inspection."
QUESTION = (
    "Does a postcard offering a $49 drain inspection bring Smith Plumbing customers "
    "for less than a customer is worth?"
)
STATE = "# Where this campaign stands\n\nThe card is loaded and three mailings are planned.\n"


@dataclass(frozen=True)
class Case:
    number: int
    mode: str
    offer_code: bool = True

    @property
    def has_page(self) -> bool:
        return self.mode != "call"


CASES = [Case(1, "page"), Case(2, "call"), Case(3, "both"), Case(4, "call", offer_code=False)]


def _places() -> list:
    """The example's 412: 41 with no address, 22 closed, 18 duplicates, 11 chains,
    5 the owner's existing customers, and 315 that load."""
    made = []
    for n in range(1, 413):
        changed: dict = {"city": "Ventura", "postcode": "93001", "category": "restaurant"}
        if n <= 41:
            changed["street"] = None
        elif n <= 63:
            changed["operating_status"] = CLOSED
        elif n <= 81:
            changed["phones"] = (phone(n + 100),)
        elif n <= 92:
            changed["brand"] = "A Chain"
        made.append(place(n, **changed))
    return made


EXISTING_CUSTOMERS = [phone(n) for n in range(93, 98)]
FAILS_THE_CHECK = tuple(f"{100 + n} Example St" for n in range(98, 113))
AREA = {
    "categories": ["restaurant"], "lat": 34.18, "lon": -118.33, "radius_miles": 10,
    "postcodes": [], "exclude_chains": True,
}


def _side(inner: str, colour: str) -> str:
    return (
        f"<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt;color:{colour}'>"
        f"{inner}</body></html>"
    )


def _card(case: Case, colour: str) -> dict:
    back = f"<p>{OFFER}</p><p>Smith Plumbing, Ventura. Licence CSLB 987654.</p>"
    if case.has_page:
        back += "<p>See it: smith-plumbing.pages.example/{{mailer_code}}</p>"
    names_a_code = case.mode != "page" and case.offer_code
    if case.mode != "page":
        back += "<p>Call 805 555 0142." + (" Mention DRAIN49." if names_a_code else "") + "</p>"
    return {
        "front_html": _side(f"<h1>{HEADLINE}</h1>", colour),
        "back_html": _side(back, colour),
        "offer_code": "DRAIN49" if names_a_code else None,
        "qr_x_in": 7.3 if case.has_page else None,
        "qr_y_in": 0.6 if case.has_page else None,
        "qr_width_in": 1.3 if case.has_page else None,
        "reasons": "One message, about the reader's problem. The headline rule is "
        "established practice; the loss wording is a bet here.",
        "overrules": [],
    }


PAGE = {
    "cannot_be_done": None, "headline": HEADLINE, "offer": OFFER, "offer_ends": None,
    "action": "both", "button_text": "Ask for a call back",
    "next_promise": "We call you back within one working day.",
    "licence": "CSLB 987654", "years": "18 years in Ventura", "review_text": None,
    "review_name": None, "background": "#ffffff", "text_colour": "#1a1a1a",
    "accent": "#0b5cad", "reasons": "The card's own headline and offer.", "overrules": [],
}


def _call(name: str, /, **given) -> ToolCall:
    return ToolCall(id=f"{name}-{len(given)}", name=name, input=given)


def _events(body: str) -> list[tuple[str, dict]]:
    events = []
    for part in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in part.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


class Journey:
    """One owner at one browser, and the script the guide follows."""

    def __init__(self, model: FakeModel) -> None:
        self.model = model
        self.client = TestClient(private.app, base_url=HOST, follow_redirects=False)
        self.campaign_id: UUID | None = None

    def say(self, text: str, *replies: FakeReply) -> list[tuple[str, dict]]:
        """The owner types; the guide answers with these replies, in order. The last
        reply is the words the owner reads."""
        self.model.script += list(replies)
        response = self.client.post(f"/campaigns/{self.campaign_id}/say", data={"text": text})
        assert response.status_code == 200
        events = _events(response.text)
        assert [data for kind, data in events if kind == "error"] == []
        assert events[-1][0] == "end"
        assert len(self.model.sent) == len(self.model.script), "a scripted reply was not used"
        return events

    def tool_results(self) -> dict[str, str]:
        """What the tools of the last turn answered, by tool name."""
        _, turns, _ = self.model.sent[-1]
        names = {
            block["id"]: block["name"]
            for turn in turns if turn.role == "guide"
            for block in (turn.blocks or []) if block.get("type") == "tool_use"
        }
        return {
            names[result.call_id]: result.content
            for turn in turns if turn.role == "tool"
            for result in turn.results
        }


@pytest.fixture()
def stage(clean_db, campaigns_root, tmp_path, monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    monkeypatch.setenv("ADDRESS_CHECK_COST_CENTS", "5")
    monkeypatch.setenv("DROP_PASSWORD", PASSWORD)
    monkeypatch.setenv("DIRECTORY_ROOT", str(tmp_path / "directory"))

    @dataclass
    class Stage:
        model: FakeModel
        printer: FakePrintApi
        verifier: EachAddressVerifier
        sign_in_mail: FakeMailer
        lead_mail: FakeMailer

    made = Stage(
        FakeModel([]), FakePrintApi(), EachAddressVerifier(FAILS_THE_CHECK), FakeMailer(),
        FakeMailer(),
    )
    directory = FakeDirectory(_places())
    overrides = private.app.dependency_overrides
    overrides.pop(private._current_user, None)  # this journey signs in for real
    overrides[private._guide_model] = lambda: made.model
    overrides[private._card_renderer] = lambda: None
    overrides[private._directory] = lambda: directory
    overrides[private._job_starter] = lambda: start_job_inline
    overrides[private._address_verifier] = lambda: made.verifier
    overrides[private._proof_client] = lambda: made.printer
    overrides[private._printer_maker] = lambda: (lambda: made.printer)
    overrides[private._sign_in_mailer] = lambda: made.sign_in_mail
    public_app.dependency_overrides[_lead_mailer] = lambda: made.lead_mail
    yield made
    overrides.clear()
    public_app.dependency_overrides.clear()


@pytest.mark.parametrize("case", CASES, ids=lambda case: f"case-{case.number}-{case.mode}")
def test_an_owner_s_first_campaign_from_signing_in_to_the_first_mailing_sent(
    stage, case, campaigns_root, owner_conn
):
    add_user(OWNER)
    journey = Journey(stage.model)
    client = journey.client

    # 1. Sign in: a link arrives by email; she opens it and is signed in.
    assert client.get("/campaigns", headers={"accept": "text/html"}).headers["location"] == "/sign-in"
    client.post("/sign-in", data={"email": OWNER})
    (to, _, body), = stage.sign_in_mail.sent
    link = re.search(r"https://testserver(/sign-in/[\w-]+)", body)
    assert to == OWNER and link is not None
    assert client.post(link.group(1)).status_code == 303

    # 2. Start a campaign: two names, a draft campaign with its own folder.
    started = client.post("/campaigns", data={"business": "Smith Plumbing", "name": "Drain jobs"})
    assert started.status_code == 303
    ((campaign, _),) = list_all_campaigns()
    journey.campaign_id = campaign.id
    assert campaign.status == "draft" and (campaigns_root / campaign.folder).is_dir()
    assert '<li class="now" aria-current="step">The question</li>' in client.get(
        started.headers["location"]
    ).text

    # 3-4. What she wants; the business's details, asked once.
    journey.say("I want more drain cleaning jobs.", FakeReply("What are your phone, licence and town?"))
    journey.say(
        "805 555 0142, licence CSLB 987654, Ventura. No website.",
        FakeReply("", [_call("set_business", name=None, phone="805 555 0142", web_address=None,
                             licence="CSLB 987654", town="Ventura")]),
        FakeReply("Saved. What is a new drain customer worth to you?"),
    )
    business = get_business(campaign.business_id)
    assert (business.phone_e164, business.licence, business.town) == (
        "+18055550142", "CSLB 987654", "Ventura",
    )
    # Her own address, so a card of every mailing comes to her: it is this business's own.
    ensure_seed_contacts([{
        "name": "Dana Smith (own address)", "line1": "1 Harbor Blvd", "city": "Ventura",
        "state": "CA", "zip": "93001",
    }], campaign.business_id)

    # 5. The fit check's arithmetic comes from the tool: $400 buys about 460 cards.
    journey.say(
        "About $400.",
        FakeReply("", [_call("fit_check", worth_cents=40000)]),
        FakeReply("A card costs about 87 cents. $400 buys about 460 cards."),
    )
    fit = json.loads(journey.tool_results()["fit_check"])
    assert (fit["piece_cents"], fit["cards_per_customer"]) == (87, 460)

    # 6-8. The offer, the hypothesis she agrees, and what small numbers can tell.
    journey.say("A $49 drain inspection.", FakeReply("Clear, specific and priced. That is my judgment."))
    journey.say(
        "Yes, that is the question.",
        FakeReply("", [_call("record_fit_check", worth_cents=40000, question=QUESTION, warning=None)]),
        FakeReply("Recorded. Three mailings of about 300 cards can answer this coarse question."),
    )

    # 9-10. How readers respond, and the page's address where there is a page.
    recorded = [_call("set_response_mode", mode=case.mode)]
    if case.has_page:
        recorded.append(_call("claim_page_name", page_name="smith-plumbing"))
    journey.say(
        {"page": "A landing page.", "call": "A phone call only.", "both": "Either."}[case.mode],
        FakeReply("", recorded),
        FakeReply("Recorded."),
    )
    campaign = get_campaign(campaign.id)
    assert (campaign.question, campaign.response_mode, campaign.customer_worth_cents) == (
        QUESTION, case.mode, 40000,
    )
    assert get_business(campaign.business_id).page_name == (
        "smith-plumbing" if case.has_page else None
    )

    # 11-12. The list: her answers, then the preview. Nothing is fetched yet.
    events = journey.say(
        "Restaurants and cafes within 10 miles of Ventura. About 300 a month. Leave out "
        "chains and my five existing customers.",
        FakeReply("", [_call("list_categories", word="restaurant"),
                       _call("find_place", town="Ventura", region="CA")]),
        FakeReply("", [_call("record_monthly_amount", cards=300),
                       _call("count_list", **AREA), _call("sample_list", **AREA)]),
        FakeReply("Here is a sample and the count."),
    )
    assert json.loads(journey.tool_results()["count_list"]) == {"matching": 401}
    assert latest_list(campaign.id) is None
    # Her page shows the preview: the count, a sample, the source and its terms.
    (shown,) = [data for kind, data in events if kind == "pane" and data["show"] == "list_preview"]
    preview_pane = client.get(
        f"/campaigns/{campaign.id}/pane/list-preview",
        params={"criteria": json.dumps(shown["criteria"])},
    )
    assert preview_pane.status_code == 200
    assert "<strong>401</strong> businesses match" in preview_pane.text
    assert "Overture, release" in preview_pane.text and "Nobody has checked them" in preview_pane.text

    # 13. Fetch and clean: 412 found, 97 set aside, 315 ready.
    journey.say(
        "Yes, fetch it.",
        FakeReply("", [_call("fetch_list", **AREA, exclude_phones=EXISTING_CUSTOMERS)]),
        FakeReply("The list is being fetched."),
    )
    journey.say(
        "Is it done?",
        FakeReply("", [_call("list_report"), _call("address_check_cost")]),
        FakeReply("", [_call("request_address_check")]),
        FakeReply("412 found, 97 set aside, 315 ready. The check costs $15.75."),
    )
    list_id = latest_list(campaign.id)
    assert list_id is not None
    report = list_report(list_id)
    assert (report.found, report.ready, report.excluded_by_owner) == (412, 315, 5)
    assert report.set_aside == {
        "closed": 22, "no_phone": 0, "no_address": 41, "malformed": 0, "doubtful": 0,
        "chain": 11, "duplicate": 18,
    }
    assert sum(report.set_aside.values()) + report.excluded_by_owner == 97

    # 14. The address check: her button, $15.75 for 315; fifteen fail; 300 ready.
    pane = client.get(f"/campaigns/{campaign.id}/pane/check/{list_id}").text
    assert "<strong>315</strong> addresses" in pane and "$15.75" in pane
    assert stage.verifier.calls == []
    assert client.post(
        f"/campaigns/{campaign.id}/check/{list_id}", data={"count": "315"}
    ).status_code == 303
    assert len(stage.verifier.calls) == 315
    report = list_report(list_id)
    assert (report.found, report.undeliverable, report.ready) == (412, 15, 300)
    assert (
        sum(report.set_aside.values()) + report.excluded_by_owner + report.waiting
        + report.do_not_mail + report.undeliverable + report.shared_address + report.ready
    ) == report.found

    # 15-16. The card, then one change that is hers to make.
    journey.say(
        "The check is done. Design the card.",
        FakeReply("", [_call("design_card", card_name="friday-night", brief="A slow drain costs tables.")]),
        FakeReply("", [ToolCall(id="card-1", name="submit_card", input=_card(case, "#b00020"))]),
        FakeReply("Here is the card, and why."),
    )
    journey.say(
        "My own blue in place of the red.",
        FakeReply("", [_call("design_card", card_name="friday-night", brief="The same, in her blue.")]),
        FakeReply("", [ToolCall(id="card-2", name="submit_card", input=_card(case, "#0b5cad"))]),
        FakeReply("Done. The checker passes it."),
    )
    # Her page shows both sides of the card as it now stands.
    for side in ("front", "back"):
        assert client.get(
            f"/campaigns/{campaign.id}/pane/card/friday-night/{side}"
        ).status_code == 200

    # 17. The landing page, where there is one. Only she can set where leads go.
    if case.has_page:
        journey.say(
            "Now the page.",
            FakeReply("", [_call("build_page", card_name="friday-night", brief="A form and a call button.")]),
            FakeReply("", [ToolCall(id="page-1", name="submit_page", input=PAGE)]),
            FakeReply("Here is the page. Set the address leads go to, in the box below."),
        )
        assert json.loads(journey.tool_results()["build_page"])["written"] is True
        assert client.post(
            f"/businesses/{campaign.business_id}/lead-email?campaign={campaign.id}",
            data={"email": "dana@smith-plumbing.example"},
        ).status_code == 303

    # 18. The review, and the card loaded through the checker.
    journey.say(
        "Nothing to change.",
        FakeReply("", [_call("load_card", card_name="friday-night")]),
        FakeReply("The card and the page ask for one thing. Nothing was overruled."),
    )
    variant = get_variant(json.loads(journey.tool_results()["load_card"])["variant_id"])
    assert "#0b5cad" in variant.creative["front"] and "#b00020" not in variant.creative["front"]
    assert ("page" in variant.creative) is case.has_page
    assert ("qr" in variant.creative) is case.has_page
    # A phone card with no offer code is hers to choose: it loads, and the record says so.
    assert [e.detail for e in campaign_log(campaign.id) if e.action == "loaded_over_advice"] == (
        [] if case.offer_code else [{"card_name": "friday-night", "advice": ["no_offer_code"]}]
    )

    # 19. The plan for the cycle: three mailings with their reading dates.
    journey.say(
        f"300 each time, the first on {FIRST}.",
        FakeReply("", [_call("plan_cycle", card_name="friday-night", first_date=FIRST.isoformat(), size=300)]),
        FakeReply("Three mailings, four weeks apart."),
    )
    mailings = campaign_mailings(campaign.id)
    assert [(m.number, m.status, m.scheduled_for, m.read_on) for m in mailings] == [
        (1, "draft", FIRST, FIRST + timedelta(weeks=4, days=-1)),
        (2, "draft", FIRST + timedelta(weeks=4), FIRST + timedelta(weeks=8, days=-1)),
        (3, "draft", FIRST + timedelta(weeks=8), FIRST + timedelta(weeks=16)),
    ]
    assert list_report(list_id).waiting == 0

    # Day 1 ends: the guide writes the campaign's current-state file.
    stage.model.script.append(FakeReply(STATE))
    assert client.post(f"/campaigns/{campaign.id}/done").status_code == 303
    assert read_state(campaign.id) == STATE

    # 20-21. Day 3: the conversation is as she left it; the approval shows what will go.
    page = client.get(f"/campaigns/{campaign.id}").text
    assert "I want more drain cleaning jobs." in page
    assert '<li class="now" aria-current="step">Approval</li>' in page
    assert ("The page</li>" in page) is case.has_page
    events = journey.say(
        "Show me the first mailing.",
        FakeReply("", [_call("preview_mailing", mailing=1)]),
        FakeReply("", [_call("request_mailing_approval", mailing=1)]),
        FakeReply("300 cards and one to your own address, $261.87. The button is beside this."),
    )
    assert STATE in stage.model.sent[-1][1][0].text, "the new sitting starts from the state file"
    preview = json.loads(journey.tool_results()["preview_mailing"])
    assert (preview["cards"], preview["estimated_cost_cents"]) == (301, 26187)
    assert ("pane", {"show": "approval", "wave_id": str(mailings[0].id)}) in events
    pane = client.get(f"/campaigns/{campaign.id}/pane/approval/{mailings[0].id}").text
    assert "<strong>301</strong> cards" in pane and "300 businesses and 1 to your own address" in pane
    assert "$261.87" in pane and "printer's proof" in pane

    # Typing an approval approves nothing: only the button does.
    journey.say("I approve. Send it.", FakeReply("Only the button on the page approves it."))
    assert [m.status for m in campaign_mailings(campaign.id)] == ["draft"] * 3
    assert get_campaign(campaign.id).status == "draft"

    state_hash = re.search(r'name="state_hash" value="([0-9a-f]+)"', pane)
    assert state_hash is not None
    assert client.post(
        f"/campaigns/{campaign.id}/approve/{mailings[0].id}", data={"state_hash": state_hash.group(1)}
    ).status_code == 303
    first, second, third = campaign_mailings(campaign.id)
    assert (first.status, first.approved_by) == ("approved", OWNER)
    assert (second.status, third.status) == ("draft", "draft")
    assert get_campaign(campaign.id).status == "active"
    assert stage.printer.submit_calls == 0

    # 22. Sent: on the mailing's date the drop sends it, and only it.
    assert client.post(
        "/drops/run", data={"password": "wrong", "as_of": FIRST.isoformat()}
    ).status_code == 401
    assert stage.printer.submit_calls == 0
    assert client.post(
        "/drops/run", data={"password": PASSWORD, "as_of": FIRST.isoformat()}
    ).status_code == 200
    assert stage.printer.submit_calls == 301
    assert [m.status for m in campaign_mailings(campaign.id)] == ["sent", "draft", "draft"]
    assert get_wave(first.id).name.endswith("-1")
    assert '<li class="now" aria-current="step">Mailed</li>' in client.get(
        f"/campaigns/{campaign.id}"
    ).text

    # The page answers a card's code from the moment its mailing is sent (cases 1, 3).
    with owner_conn.cursor() as cur:
        cur.execute(
            "select p.mailer_code from pieces p join contacts c on c.id = p.contact_id "
            "where p.wave_id = %s and not c.is_seed limit 1", (first.id,),
        )
        row = cur.fetchone()
    assert row is not None
    public = TestClient(public_app, base_url="https://smith-plumbing.pages.example")
    served = public.get(f"/{row[0]}")
    if case.has_page:
        assert served.status_code == 200 and HEADLINE in served.text
    else:
        assert served.status_code == 404
