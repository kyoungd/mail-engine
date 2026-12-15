"""The thin window over the service verbs (FastAPI). No logic lives here — every route
calls exactly one verb and returns or renders its result. The approval-hash guard lives
in the verbs, not here; execution verbs (execute_wave, recompute_state, run_nightly,
sync) are deliberately NOT routed, with ONE exception: /drops/run triggers the same
run_drops job the CLI/cron uses, gated by DROP_PASSWORD (decided 2026-07-12 — a
password-gated button beats SSH for a two-founder team; fail-closed when unset).

Run in the existing Docker/VPS pattern with `uvicorn web.api:app` (or `make run`).
"""

import hmac
import json
import os
import tempfile
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from derivation.campaign_step import LABELS, campaign_step, steps_for
from domain.errors import ValidationError
from domain.types import TextDelta, User
from seams.mailer import Mailer, SmtpMailer
from service.auth import end_session, redeem_link, request_link, session_user
from guide.loop import PaneChange, SayEnd, ToolStarted, close_sitting, say
from jobs.verify_addresses import verify_addresses
from seams.address_verifier import AddressVerifier
from seams.directory import Directory, ListCriteria
from seams.lob_address import LobAddressVerifier
from seams.overture import OvertureDirectory
from service.campaign_jobs import campaign_jobs, fail_abandoned
from service.lists import (
    approve_address_check,
    check_preview,
    decline_check,
    fetch_and_build,
    show_list_preview,
)
from web.background import start_job
from seams.anthropic_model import AnthropicModel
from seams.card_renderer import CardRenderer, ChromeRenderer, find_chrome
from seams.model import ModelClient, ModelFailure
from service.campaigns import (
    approve_mailing,
    conversation,
    latest_pane,
    record_do_not_mail,
    start_campaign,
)
from service.cards import campaign_progress, read_card, show_card_side
from service.landing import LandingView, set_lead_email
from web.public import render_landing
from jobs.drop import run_drops
from service.contacts import (
    load_list,
    record_outcome,
    retire_seed,
    set_next_action,
    suppress,
    update_contact_address,
)
from seams.lob import BadWebhookSignature, LobPrintApi
from service.ingestion import ingest_event, record_note, resolve_orphans
from service.queries import (
    business_contact,
    get_activation_board,
    get_approval_queue,
    get_contact_timeline,
    get_pipeline,
    get_variant,
    get_wave,
    get_wave_dashboard,
    list_due_nudges,
    list_orphans,
    list_variants,
    list_waves,
    search_contacts,
    get_business,
    campaign_mailings,
    get_campaign,
    list_all_campaigns,
)
from seams.print_api import PrintApi
from service.waves import (
    approve_standalone_wave,
    cancel_wave,
    create_variant,
    draft_wave,
    preview_audience,
    update_wave,
    wave_proofs,
)

# Substituted for {{mailer_code}} in creative previews. Deliberately NOT a real
# piece's code: a real code followed from a preview would register a fake response
# attributed to a real contact. This one matches nothing and lands as an orphan.
_PREVIEW_MAILER_CODE = "SAMPLE7X29Q"

def _proof_client() -> PrintApi:
    """The Lob client used to render approval-screen proofs. Built from LOB_TEST_API_KEY
    — proofs render in the test environment, never the live one, so no piece prints and
    no money moves. Injected as a dependency so tests substitute a fake (no network)."""
    return LobPrintApi(
        os.environ["LOB_TEST_API_KEY"],
        {
            "name": os.environ["LOB_FROM_NAME"],
            "address_line1": os.environ["LOB_FROM_LINE1"],
            "address_city": os.environ["LOB_FROM_CITY"],
            "address_state": os.environ["LOB_FROM_STATE"],
            "address_zip": os.environ["LOB_FROM_ZIP"],
        },
    )


def _printer() -> PrintApi:
    """The printer the drop sends to: the live Lob client. Injected as a dependency so
    a test hands the drop a fake."""
    return LobPrintApi(
        os.environ["LOB_API_KEY"],
        {
            "name": os.environ["LOB_FROM_NAME"],
            "address_line1": os.environ["LOB_FROM_LINE1"],
            "address_city": os.environ["LOB_FROM_CITY"],
            "address_state": os.environ["LOB_FROM_STATE"],
            "address_zip": os.environ["LOB_FROM_ZIP"],
        },
    )


def _printer_maker():
    """Hands the drop route the way to build its printer, so the printer is built only
    after the password is checked: a wrong password never needs the live key."""
    return _printer


def _guide_model() -> ModelClient:
    """The model the guide talks to. Injected as a dependency so tests substitute a
    scripted fake (no network, no spend)."""
    import anthropic

    return AnthropicModel(anthropic.Anthropic(), model=os.environ["GUIDE_MODEL"])


def _card_renderer() -> CardRenderer | None:
    chrome = find_chrome()
    return ChromeRenderer(chrome) if chrome else None


def _directory() -> Directory | None:
    """The business directory, or None where no release is configured."""
    return OvertureDirectory.from_env() if os.environ.get("OVERTURE_RELEASE") else None


def _address_verifier() -> AddressVerifier:
    """The post office check behind the owner's button. A test key is refused: it
    answers "undeliverable" for every address, permanently, and would empty the list
    for good."""
    key = os.environ.get("LOB_AV_API_KEY", "")
    if not key:
        raise ValidationError("no_key", "LOB_AV_API_KEY is not set, so addresses cannot be checked")
    if key.startswith("test_"):
        raise ValidationError(
            "test_key", "the address check has a test key, which fails every address for good"
        )
    return LobAddressVerifier.from_env()


def _job_starter():
    return start_job


@asynccontextmanager
async def _lifespan(_: FastAPI):
    fail_abandoned()
    yield


# The session cookie. The __Host- prefix makes the browser itself insist on what is
# set below: Secure, no Domain (host-only), Path=/.
SESSION_COOKIE = "__Host-session"

# The routes that answer with no session, by function name: the sign-in pages and the
# printer's webhook, which carries its own signature. tests/acceptance/test_web_auth.py
# lists the same routes by path and checks every other one.
_OPEN_ROUTES = {"sign_in_page", "sign_in_request", "sign_in_confirm", "sign_in_redeem", "lob_webhook"}


class _NotSignedIn(Exception):
    pass


def _current_user(request: Request) -> User | None:
    """The signed-in user. On every route of the application: a request with no live
    session is refused, except on the open routes, where this is None."""
    if request.scope["route"].name in _OPEN_ROUTES:
        return None
    token = request.cookies.get(SESSION_COOKIE)
    user = session_user(token) if token else None
    if user is None:
        raise _NotSignedIn()
    return user


def _approver(user: User | None = Depends(_current_user)) -> str:
    """Who is pressing the button: the signed-in address, never a name in the request."""
    assert user is not None
    return user.email


def _sign_in_mailer() -> Mailer | None:
    return SmtpMailer.from_env() if os.environ.get("SMTP_HOST") else None


app = FastAPI(
    title="Mail Engine",
    lifespan=_lifespan,
    dependencies=[Depends(_current_user)],
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
_UI_DIR = Path(__file__).resolve().parent / "ui"
templates = Jinja2Templates(directory=str(_UI_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(_UI_DIR / "static")), name="static")


@app.middleware("http")
async def _private_host_only(request: Request, call_next):
    """The private application answers only to PRIVATE_HOST. Any other host, and every
    host while it is unset, is 404: a landing page's host never reaches a private page."""
    allowed = os.environ.get("PRIVATE_HOST")
    if not allowed or request.url.hostname != allowed:
        return Response(status_code=404)
    return await call_next(request)


@app.exception_handler(_NotSignedIn)
async def _on_not_signed_in(request: Request, exc: _NotSignedIn) -> Response:
    if request.method == "GET" and "text/html" in request.headers.get("accept", ""):
        return RedirectResponse("/sign-in", status_code=303)
    return JSONResponse(status_code=401, content={"detail": "not signed in"})


_LINK_SENT = "If that address is allowed to sign in, a link is on its way to it."


@app.get("/sign-in")
def sign_in_page(request: Request):
    return templates.TemplateResponse(request, "sign_in.html", {"notice": None})


def _send_link(email: str, base: str, mailer: Mailer | None) -> None:
    token = request_link(email)
    if token is None or mailer is None:
        return
    mailer.send(
        email.strip().lower(),
        "Your sign-in link",
        f"Open this link to sign in. It works once, for a short time.\n\n"
        f"{base}/sign-in/{token}\n\n"
        f"If you did not ask for it, ignore this message.\n",
    )


@app.post("/sign-in")
def sign_in_request(
    request: Request,
    background: BackgroundTasks,
    email: str = Form(...),
    mailer: Mailer | None = Depends(_sign_in_mailer),
):
    """The same page whatever the address. The lookup and the email both happen after
    the response has gone, so neither the page nor its timing says who is allowed."""
    base = f"{request.url.scheme}://{request.url.netloc}"
    background.add_task(_send_link, email, base, mailer)
    return templates.TemplateResponse(request, "sign_in.html", {"notice": _LINK_SENT})


@app.get("/sign-in/{token}")
def sign_in_confirm(request: Request, token: str):
    """One button. Fetching this page spends nothing, so a mail scanner or a link
    preview that follows the link does not use it up."""
    return templates.TemplateResponse(request, "sign_in_confirm.html", {"token": token})


@app.post("/sign-in/{token}")
def sign_in_redeem(request: Request, token: str):
    try:
        session = redeem_link(token)
    except ValidationError as refusal:
        return templates.TemplateResponse(
            request, "sign_in.html", {"notice": str(refusal)}, status_code=400
        )
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE, session, httponly=True, secure=True, samesite="lax", path="/"
    )
    return response


@app.post("/sign-out")
def sign_out(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        end_session(token)
    response = RedirectResponse("/sign-in", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return response


@app.exception_handler(ValidationError)
async def _on_validation_error(request: Request, exc: ValidationError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"code": exc.code, "detail": str(exc)})


def _json_field(name: str, raw: str) -> dict[str, Any]:
    """Marshal a JSON-textarea form field into the dict the verb expects."""
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise ValidationError("bad_json", f"{name} is not valid JSON: {exc}") from None
    if not isinstance(value, dict):
        raise ValidationError("bad_json", f"{name} must be a JSON object")
    return value


def _load_upload(upload: UploadFile, source: str):
    """Marshal an uploaded CSV into the path-based load_list verb."""
    with tempfile.NamedTemporaryFile(suffix=".csv") as tmp:
        tmp.write(upload.file.read())
        tmp.flush()
        return load_list(tmp.name, source=source)


# --- JSON API bodies (marshalling shapes, no logic) -----------------------------


class DraftWaveBody(BaseModel):
    name: str
    drop_number: int
    audience_rule: dict[str, Any] = {}
    variant_split: dict[str, Any] = {}
    scheduled_for: date | None = None


class VariantBody(BaseModel):
    name: str
    hypothesis: str
    creative: dict[str, Any] = {}


class NoteBody(BaseModel):
    note_type: str = "note.general"
    text: str


class NextActionBody(BaseModel):
    action_date: date
    note: str


class ReasonBody(BaseModel):
    reason: str


class SuppressBody(BaseModel):
    channel: str
    reason: str


class AddressBody(BaseModel):
    addr_line1: str | None = None
    addr_line2: str | None = None
    addr_city: str | None = None
    addr_state: str | None = None
    addr_zip: str | None = None


# --- JSON API: one verb per route ----------------------------------------------


@app.get("/api/pipeline")
def api_pipeline():
    return get_pipeline()


@app.get("/api/activation")
def api_activation():
    return get_activation_board()


@app.get("/api/approval-queue")
def api_approval_queue():
    return get_approval_queue()


@app.get("/api/nudges")
def api_nudges():
    return list_due_nudges()


@app.get("/api/waves")
def api_waves():
    return list_waves()


@app.post("/api/waves")
def api_draft_wave(body: DraftWaveBody):
    wave_id = draft_wave(
        body.name, body.drop_number, body.audience_rule, body.variant_split, body.scheduled_for
    )
    return {"id": wave_id}


@app.post("/api/waves/{wave_id}/update")
def api_update_wave(wave_id: UUID, body: DraftWaveBody):
    update_wave(
        wave_id, body.name, body.drop_number, body.audience_rule,
        body.variant_split, body.scheduled_for,
    )
    return {"status": "updated"}


@app.get("/api/waves/{wave_id}/dashboard")
def api_wave_dashboard(wave_id: UUID):
    return get_wave_dashboard(wave_id)


@app.get("/api/waves/{wave_id}/preview")
def api_preview(wave_id: UUID):
    return preview_audience(wave_id)


@app.post("/api/waves/{wave_id}/approve")
def api_approve(wave_id: UUID, state_hash: str, approved_by: str = Depends(_approver)):
    approve_standalone_wave(wave_id, approved_by, state_hash)
    return {"status": "approved"}


@app.post("/api/waves/{wave_id}/cancel")
def api_cancel(wave_id: UUID):
    cancel_wave(wave_id)
    return {"status": "cancelled"}


@app.get("/api/variants")
def api_variants():
    return list_variants()


@app.post("/api/variants")
def api_create_variant(body: VariantBody):
    return {"id": create_variant(body.name, body.hypothesis, body.creative)}


@app.get("/api/contacts")
def api_contacts(q: str = ""):
    return search_contacts(q)


@app.get("/api/contacts/{contact_id}/timeline")
def api_contact_timeline(contact_id: UUID):
    return get_contact_timeline(contact_id)


@app.post("/api/contacts/{contact_id}/note")
def api_note(contact_id: UUID, body: NoteBody):
    return {"event_id": record_note(contact_id, body.note_type, body.text)}


@app.post("/api/contacts/{contact_id}/next-action")
def api_next_action(contact_id: UUID, body: NextActionBody):
    set_next_action(contact_id, body.action_date, body.note)
    return {"status": "set"}


@app.post("/api/contacts/{contact_id}/lost")
def api_lost(contact_id: UUID, body: ReasonBody):
    return {"event_id": record_outcome(contact_id, "lost", body.reason)}


@app.post("/api/contacts/{contact_id}/suppress")
def api_suppress(contact_id: UUID, body: SuppressBody):
    suppress(contact_id, body.channel, body.reason)
    return {"status": "suppressed"}


@app.post("/api/contacts/{contact_id}/address")
def api_update_address(contact_id: UUID, body: AddressBody):
    """The one sanctioned operator write of contacts.addr_* (§5) — it stamps
    addr_validated_at, which is what stops verify_addresses overwriting the correction."""
    update_contact_address(
        contact_id,
        body.addr_line1,
        body.addr_line2,
        body.addr_city,
        body.addr_state,
        body.addr_zip,
    )
    return {"status": "updated"}


@app.post("/api/contacts/{contact_id}/retire-seed")
def api_retire_seed(contact_id: UUID):
    retire_seed(contact_id)
    return {"status": "retired"}


@app.get("/api/orphans")
def api_orphans():
    return list_orphans()


@app.post("/api/orphans/resolve")
def api_resolve_orphans():
    return resolve_orphans()


# --- HTML window: each view maps to one verb ------------------------------------


@app.get("/")
def home():
    return RedirectResponse("/waves")


@app.get("/campaigns")
def ui_campaigns(request: Request):
    return templates.TemplateResponse(
        request, "campaigns.html", {"campaigns": list_all_campaigns()}
    )


@app.post("/campaigns")
def ui_start_campaign(business: str = Form(...), name: str = Form(...)):
    return RedirectResponse(f"/campaigns/{start_campaign(business, name)}", status_code=303)


@app.get("/campaigns/{campaign_id}")
def ui_campaign(request: Request, campaign_id: UUID):
    campaign = get_campaign(campaign_id)
    return templates.TemplateResponse(
        request,
        "campaign.html",
        {
            "campaign": campaign,
            **_strip(campaign_id),
            "business": get_business(campaign.business_id),
            "messages": conversation(campaign_id),
            "pane": latest_pane(campaign_id),
        },
    )


def _strip(campaign_id: UUID) -> dict[str, Any]:
    campaign = get_campaign(campaign_id)
    return {
        "step": campaign_step(
            campaign, *campaign_progress(campaign_id), campaign_mailings(campaign_id)
        ),
        "steps": [[step, LABELS[step]] for step in steps_for(campaign)],
    }


@app.get("/campaigns/{campaign_id}/step")
def ui_step(campaign_id: UUID):
    """The strip as it stands, for the page to mark again after a button in the pane."""
    return _strip(campaign_id)


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/campaigns/{campaign_id}/say")
def ui_say(
    campaign_id: UUID,
    text: str = Form(...),
    model: ModelClient = Depends(_guide_model),
    renderer: CardRenderer | None = Depends(_card_renderer),
    directory: Directory | None = Depends(_directory),
    starter=Depends(_job_starter),
):
    """The guide's reply as server-sent events: text as it is written, a line when a
    tool starts, and a pane change. A refusal arrives as an `error` event."""
    get_campaign(campaign_id)

    def start_fetch(criteria: ListCriteria, exclude_phones: tuple[str, ...]) -> UUID:
        assert directory is not None
        chosen = directory
        return starter(
            campaign_id,
            "list_fetch",
            lambda: fetch_and_build(
                campaign_id, chosen, criteria, os.environ["DIRECTORY_ROOT"], exclude_phones
            ),
        )

    def stream():
        try:
            for event in say(
                campaign_id, text, model, renderer=renderer, directory=directory,
                start_fetch=start_fetch if directory is not None else None,
            ):
                if isinstance(event, TextDelta):
                    yield _sse("text", {"text": event.text})
                elif isinstance(event, ToolStarted):
                    yield _sse("tool", {"name": event.name})
                elif isinstance(event, PaneChange):
                    yield _sse("pane", event.pane)
                elif isinstance(event, SayEnd):
                    yield _sse(
                        "end",
                        {
                            "input_tokens": event.usage.input_tokens,
                            "output_tokens": event.usage.output_tokens,
                            "cache_read_tokens": event.usage.cache_read_tokens,
                            "cache_write_tokens": event.usage.cache_write_tokens,
                            **_strip(campaign_id),
                        },
                    )
        except ValidationError as refusal:
            yield _sse("error", {"code": refusal.code, "detail": str(refusal)})

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/campaigns/{campaign_id}/done")
def ui_done(campaign_id: UUID, model: ModelClient = Depends(_guide_model)):
    try:
        close_sitting(campaign_id, model)
    except ModelFailure:
        # The sitting stays open and its state file is written at the next close.
        pass
    return RedirectResponse(f"/campaigns/{campaign_id}", status_code=303)


@app.get("/campaigns/{campaign_id}/pane/card/{card_name}/{side}")
def ui_pane_card(campaign_id: UUID, card_name: str, side: str):
    """One side of a card as its own document, sandboxed: a card is never a live
    document in the signed-in page's origin."""
    html = show_card_side(campaign_id, card_name, side)
    return HTMLResponse(
        html.replace("{{mailer_code}}", _PREVIEW_MAILER_CODE),
        headers={"Content-Security-Policy": "sandbox"},
    )


@app.get("/campaigns/{campaign_id}/pane/list-preview")
def ui_pane_list_preview(
    request: Request,
    campaign_id: UUID,
    criteria: str,
    directory: Directory | None = Depends(_directory),
):
    """What a list would hold, before it is fetched: the count, ten of the businesses,
    and where they come from and on what terms. Showing it is what lets the guide
    fetch exactly these criteria."""
    get_campaign(campaign_id)
    if directory is None:
        raise ValidationError("no_directory", "no business directory is set up here")
    try:
        asked = ListCriteria.from_dict(json.loads(criteria))
        asked.as_dict()
    except (ValueError, TypeError, KeyError, IndexError):
        raise ValidationError("bad_criteria", "the list's criteria could not be read") from None
    return templates.TemplateResponse(
        request, "pane_list_preview.html", show_list_preview(campaign_id, directory, asked)
    )


@app.get("/campaigns/{campaign_id}/pane/page/{card_name}")
def ui_pane_page(campaign_id: UUID, card_name: str):
    """A card's landing page as the public application's own template shows it, with a
    sample code, sandboxed: nothing on it can be sent from here."""
    page = read_card(campaign_id, card_name).get("page")
    if page is None:
        raise ValidationError("no_page", f"card {card_name} has no page yet")
    business = get_business(get_campaign(campaign_id).business_id)
    view = LandingView(business, page, coded=True, ended=False)
    return HTMLResponse(
        render_landing(view, _PREVIEW_MAILER_CODE, nonce="preview"),
        headers={"Content-Security-Policy": "sandbox"},
    )


@app.post("/businesses/{business_id}/lead-email")
def ui_set_lead_email(business_id: UUID, email: str = Form(...), campaign: UUID | None = None):
    """Where a lead from the landing page is emailed. The owner's own form: the guide
    has no tool for it."""
    set_lead_email(business_id, email)
    return RedirectResponse(
        f"/campaigns/{campaign}" if campaign else "/campaigns", status_code=303
    )


def _campaign_mailing(campaign_id: UUID, wave_id: UUID):
    for mailing in campaign_mailings(campaign_id):
        if mailing.id == wave_id:
            return mailing
    raise ValidationError("no_mailing", f"the campaign has no mailing {wave_id}")


@app.get("/campaigns/{campaign_id}/pane/approval/{wave_id}")
def ui_pane_approval(
    request: Request,
    campaign_id: UUID,
    wave_id: UUID,
    stale: bool = False,
    api: PrintApi = Depends(_proof_client),
):
    """What the owner approves: the count and a sample, the printer's proof, the cost,
    the date, and the fingerprint of all of it in a hidden field."""
    mailing = _campaign_mailing(campaign_id, wave_id)
    waiting = mailing.status == "draft"
    return templates.TemplateResponse(
        request,
        "pane_approval.html",
        {
            "campaign_id": campaign_id,
            "mailing": mailing,
            "preview": preview_audience(wave_id) if waiting else None,
            "proofs": wave_proofs(wave_id, api) if waiting else [],
            "stale": stale,
        },
    )


@app.post("/campaigns/{campaign_id}/approve/{wave_id}")
def ui_approve_mailing(
    campaign_id: UUID,
    wave_id: UUID,
    state_hash: str = Form(...),
    approved_by: str = Depends(_approver),
):
    """The owner's button: approve the mailing exactly as shown. It does not send; the
    mailing goes when the drop button is pressed on its date."""
    pane = f"/campaigns/{campaign_id}/pane/approval/{wave_id}"
    try:
        approve_mailing(campaign_id, wave_id, approved_by, state_hash)
    except ValidationError as refusal:
        if refusal.code != "stale_preview":
            raise
        return RedirectResponse(f"{pane}?stale=true", status_code=303)
    return RedirectResponse(pane, status_code=303)


def _check_pane(campaign_id: UUID, list_id: UUID) -> RedirectResponse:
    return RedirectResponse(f"/campaigns/{campaign_id}/pane/check/{list_id}", status_code=303)


@app.get("/campaigns/{campaign_id}/pane/check/{list_id}")
def ui_pane_check(request: Request, campaign_id: UUID, list_id: UUID):
    checks = [job for job in campaign_jobs(campaign_id) if job.kind == "address_check"]
    return templates.TemplateResponse(
        request,
        "pane_check.html",
        {
            "campaign_id": campaign_id,
            "list_id": list_id,
            "preview": check_preview(campaign_id, list_id),
            "job": checks[0] if checks else None,
        },
    )


@app.post("/campaigns/{campaign_id}/check/{list_id}")
def ui_check(
    campaign_id: UUID,
    list_id: UUID,
    count: int = Form(...),
    approved_by: str = Depends(_approver),
    verifier: AddressVerifier = Depends(_address_verifier),
    starter=Depends(_job_starter),
):
    """The owner's button: check the list's addresses with the post office. Carries
    the count the owner was shown; a changed count is refused."""
    contact_ids, cost_cents = approve_address_check(campaign_id, list_id, count, approved_by)

    def work() -> dict[str, Any]:
        report = verify_addresses(verifier, contact_ids=contact_ids)
        return {"checked": report.stamped, "could_not_be_checked": report.errored}

    starter(campaign_id, "address_check", work, approved_by, cost_cents)
    return _check_pane(campaign_id, list_id)


@app.post("/campaigns/{campaign_id}/check/{list_id}/decline")
def ui_decline_check(
    campaign_id: UUID, list_id: UUID, declined_by: str = Depends(_approver)
):
    decline_check(campaign_id, list_id, declined_by)
    return _check_pane(campaign_id, list_id)


@app.get("/campaigns/{campaign_id}/pane/do-not-mail/{contact_id}")
def ui_pane_do_not_mail(request: Request, campaign_id: UUID, contact_id: UUID):
    """Who would stop being mailed, and what the mark does, with the owner's button."""
    return templates.TemplateResponse(
        request,
        "pane_do_not_mail.html",
        {
            "campaign_id": campaign_id,
            "contact_id": contact_id,
            "contact": business_contact(campaign_id, contact_id),
        },
    )


@app.post("/campaigns/{campaign_id}/do-not-mail/{contact_id}")
def ui_do_not_mail(
    campaign_id: UUID, contact_id: UUID, recorded_by: str = Depends(_approver)
):
    """The owner's button: this business is never mailed again. There is no undo."""
    record_do_not_mail(campaign_id, contact_id, recorded_by)
    return RedirectResponse(
        f"/campaigns/{campaign_id}/pane/do-not-mail/{contact_id}", status_code=303
    )


@app.get("/pipeline")
def ui_pipeline(request: Request):
    return templates.TemplateResponse(request, "pipeline.html", {"cards": get_pipeline()})


@app.get("/activation")
def ui_activation(request: Request):
    return templates.TemplateResponse(
        request, "activation.html", {"cards": get_activation_board()}
    )


@app.get("/approvals")
def ui_approvals(request: Request):
    return templates.TemplateResponse(
        request, "approvals.html", {"waves": get_approval_queue()}
    )


@app.get("/waves")
def ui_waves(request: Request):
    return templates.TemplateResponse(request, "waves.html", {"waves": list_waves()})


# NOTE: declared before /waves/{wave_id} so the literal path wins the match.
@app.get("/waves/new")
def ui_wave_new(request: Request):
    return templates.TemplateResponse(request, "wave_new.html", {})


@app.post("/waves/new")
def ui_draft_wave(
    name: str = Form(...),
    drop_number: int = Form(...),
    scheduled_for: str = Form(""),
    audience_rule: str = Form("{}"),
    variant_split: str = Form("{}"),
):
    wave_id = draft_wave(
        name,
        drop_number,
        _json_field("audience_rule", audience_rule),
        _json_field("variant_split", variant_split),
        date.fromisoformat(scheduled_for) if scheduled_for else None,
    )
    return RedirectResponse(f"/waves/{wave_id}/approve", status_code=303)


@app.get("/waves/{wave_id}")
def ui_wave_dashboard(request: Request, wave_id: UUID):
    return templates.TemplateResponse(
        request, "dashboard.html", {"dashboard": get_wave_dashboard(wave_id)}
    )


@app.get("/waves/{wave_id}/edit")
def ui_wave_edit(request: Request, wave_id: UUID):
    return templates.TemplateResponse(request, "wave_edit.html", {"wave": get_wave(wave_id)})


@app.post("/waves/{wave_id}/edit")
def ui_update_wave(
    wave_id: UUID,
    name: str = Form(...),
    drop_number: int = Form(...),
    scheduled_for: str = Form(""),
    audience_rule: str = Form("{}"),
    variant_split: str = Form("{}"),
):
    update_wave(
        wave_id,
        name,
        drop_number,
        _json_field("audience_rule", audience_rule),
        _json_field("variant_split", variant_split),
        date.fromisoformat(scheduled_for) if scheduled_for else None,
    )
    return RedirectResponse(f"/waves/{wave_id}/approve", status_code=303)


@app.get("/waves/{wave_id}/approve")
def ui_approve_screen(
    request: Request, wave_id: UUID, proof_api: PrintApi = Depends(_proof_client)
):
    # Render the Lob proofs first: if the vendor can't render, this raises and the
    # screen never shows an approve button — "no proof, nothing to approve" (FR-3).
    proofs = wave_proofs(wave_id, proof_api)
    return templates.TemplateResponse(
        request,
        "approve.html",
        {"wave_id": wave_id, "preview": preview_audience(wave_id), "proofs": proofs},
    )


@app.post("/waves/{wave_id}/approve")
def ui_approve(wave_id: UUID, state_hash: str, approved_by: str = Depends(_approver)):
    approve_standalone_wave(wave_id, approved_by, state_hash)
    return RedirectResponse("/approvals", status_code=303)


@app.post("/waves/{wave_id}/cancel")
def ui_cancel(wave_id: UUID):
    cancel_wave(wave_id)
    return RedirectResponse("/waves", status_code=303)


@app.get("/variants")
def ui_variants(request: Request):
    return templates.TemplateResponse(request, "variants.html", {"variants": list_variants()})


@app.post("/variants")
def ui_create_variant(
    name: str = Form(...),
    hypothesis: str = Form(...),
    creative: str = Form("{}"),
):
    create_variant(name, hypothesis, _json_field("creative", creative))
    return RedirectResponse("/variants", status_code=303)


@app.get("/creatives")
def ui_creatives(request: Request):
    return templates.TemplateResponse(
        request, "creatives.html", {"variants": list_variants()}
    )


@app.get("/variants/{variant_id}/preview")
def ui_variant_preview(request: Request, variant_id: UUID):
    return templates.TemplateResponse(
        request, "variant_preview.html", {"variant": get_variant(variant_id)}
    )


@app.get("/variants/{variant_id}/creative/{side}")
def ui_variant_creative(variant_id: UUID, side: str):
    """The stored creative HTML as its own document (no style inheritance either
    way), with a sample mailer code substituted."""
    if side not in ("front", "back"):
        raise ValidationError("bad_side", "side must be 'front' or 'back'")
    html = get_variant(variant_id).creative.get(side, "")
    return HTMLResponse(html.replace("{{mailer_code}}", _PREVIEW_MAILER_CODE))


@app.get("/contacts")
def ui_contacts(request: Request, q: str = ""):
    return templates.TemplateResponse(
        request, "contacts.html", {"q": q, "contacts": search_contacts(q)}
    )


@app.get("/contacts/{contact_id}")
def ui_contact_timeline(request: Request, contact_id: UUID):
    return templates.TemplateResponse(
        request,
        "timeline.html",
        {"contact_id": contact_id, "events": get_contact_timeline(contact_id)},
    )


@app.post("/contacts/{contact_id}/note")
def ui_note(contact_id: UUID, note_type: str = Form("note.general"), text: str = Form(...)):
    record_note(contact_id, note_type, text)
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@app.post("/contacts/{contact_id}/next-action")
def ui_next_action(contact_id: UUID, action_date: date = Form(...), note: str = Form(...)):
    set_next_action(contact_id, action_date, note)
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@app.post("/contacts/{contact_id}/lost")
def ui_lost(contact_id: UUID, reason: str = Form(...)):
    record_outcome(contact_id, "lost", reason)
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@app.post("/contacts/{contact_id}/suppress")
def ui_suppress(contact_id: UUID, channel: str = Form(...), reason: str = Form(...)):
    suppress(contact_id, channel, reason)
    return RedirectResponse(f"/contacts/{contact_id}", status_code=303)


@app.get("/intake")
def ui_intake(request: Request):
    return templates.TemplateResponse(request, "intake.html", {"report": None})


@app.post("/intake")
def ui_load_list(request: Request, file: UploadFile = File(...), source: str = Form("cslb")):
    report = _load_upload(file, source)
    return templates.TemplateResponse(request, "intake.html", {"report": report})


@app.get("/orphans")
def ui_orphans(request: Request):
    return templates.TemplateResponse(request, "orphans.html", {"events": list_orphans()})


@app.post("/orphans/resolve")
def ui_resolve_orphans():
    resolve_orphans()
    return RedirectResponse("/orphans", status_code=303)


@app.get("/drops")
def ui_drops(request: Request):
    return templates.TemplateResponse(
        request,
        "drops.html",
        {
            "enabled": bool(os.environ.get("DROP_PASSWORD", "")),
            "default_as_of": date.today() + timedelta(days=1),
            "reports": None,
        },
    )


@app.post("/drops/run")
def ui_run_drops(
    request: Request,
    password: str = Form(...),
    as_of: date = Form(...),
    printer=Depends(_printer_maker),
):
    """The one routed execution trigger (see module docstring). Same verb as the
    cron/CLI path; the password is deliberate-action friction, and fail-closed
    mirrors the webhook secret."""
    secret = os.environ.get("DROP_PASSWORD", "")
    if not secret:
        return JSONResponse(
            status_code=503, content={"detail": "DROP_PASSWORD not configured"}
        )
    if not hmac.compare_digest(password.encode(), secret.encode()):
        return JSONResponse(status_code=401, content={"detail": "wrong password"})
    return templates.TemplateResponse(
        request,
        "drops.html",
        {"enabled": True, "default_as_of": as_of, "reports": run_drops(printer(), as_of)},
    )


@app.post("/webhooks/lob")
async def lob_webhook(request: Request):
    """Lob delivery webhook -> canonical event. Fail-closed: no configured secret or a
    bad signature is rejected, never ingested (the SEC-01 lesson)."""
    secret = os.environ.get("LOB_WEBHOOK_SECRET", "")
    if not secret:
        return JSONResponse(status_code=503, content={"detail": "webhook secret not configured"})
    raw = await request.body()
    client = LobPrintApi(api_key="", from_address={}, webhook_secret=secret)
    try:
        event = client.parse_webhook(raw, dict(request.headers))
    except BadWebhookSignature:
        return JSONResponse(status_code=401, content={"detail": "bad signature"})
    if event is None:
        return {"status": "ignored"}
    ingest_event(
        source="lob",
        type=event.type,
        occurred_at=event.occurred_at,
        payload=event.payload,
        external_id=event.external_id,
    )
    return {"status": "ok"}


@app.get("/nudges")
def ui_nudges(request: Request):
    return templates.TemplateResponse(request, "nudges.html", {"nudges": list_due_nudges()})
