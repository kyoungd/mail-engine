"""The public landing application (landing-flow.md steps 6 to 9; implementation-plan.md
5.5; correction C5). A second ASGI application in the same codebase, run as its own
process on its own domain: a page built from an owner's content is never served from
the domain that holds a login. It imports nothing from `web.api`.

The business is the first label of the request's host. The page is a fixed template
that is filled, with escaping on; the form, the tap and the stop link are the
template's own. Nothing is loaded from another site, and nothing is indexed.

Run with `uvicorn web.public:app` (or `make run-public`).
"""

import os
import re
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from jinja2 import Environment, FileSystemLoader, select_autoescape

from domain.errors import ValidationError
from seams.mailer import Mailer, SmtpMailer
from service.landing import (
    LandingView,
    landing_view,
    record_tap,
    record_visit,
    request_stop,
    submit_lead,
)

_TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parent / "ui" / "templates"),
    autoescape=select_autoescape(default=True, default_for_string=True),
)
_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
_DEFAULT_COLOURS = {"background": "#ffffff", "text": "#1a1a1a", "accent": "#0b5cad"}
# A message app or a crawler opening the address to show a preview is not a person
# reading (landing-flow.md step 7). Dropped before anything is recorded.
_PREVIEW_AGENT = re.compile(
    r"bot|crawl|spider|preview|facebookexternalhit|whatsapp|slack|telegram|discord|"
    r"skype|embedly|pinterest|vkshare|curl|wget|python|okhttp|headless",
    re.IGNORECASE,
)

app = FastAPI(title="Landing pages", docs_url=None, redoc_url=None, openapi_url=None)


def _mailer() -> Mailer | None:
    """Where a lead is emailed from, or None where no mail server is configured: the
    lead is still kept, and is shown as not emailed."""
    return SmtpMailer.from_env() if os.environ.get("SMTP_HOST") else None


def _phone_words(phone_e164: str | None) -> str:
    if not phone_e164 or len(phone_e164) != 12:
        return phone_e164 or ""
    return f"({phone_e164[2:5]}) {phone_e164[5:8]}-{phone_e164[8:]}"


def render_landing(
    view: LandingView, code: str | None, nonce: str, notice: str | None = None
) -> str:
    """The page as HTML. `code` is given only for a card of this business; without
    it the page has no form, no tap to record and no stop link."""
    given = view.page.get("colours") or {}
    colours = {
        name: given[name] if _HEX.fullmatch(str(given.get(name, ""))) else default
        for name, default in _DEFAULT_COLOURS.items()
    }
    template = "landing_ended.html" if view.ended else "landing.html"
    return _TEMPLATES.get_template(template).render(
        business=view.business,
        page=view.page,
        colours=colours,
        code=code.lower() if code else None,
        phone=_phone_words(view.business.phone_e164),
        notice=notice,
        nonce=nonce,
    )


def _view(request: Request, code: str | None) -> LandingView:
    host = request.headers.get("host", "").split(":")[0].lower()
    domain = os.environ.get("LANDING_DOMAIN", "").lower()
    page_name = host.removesuffix(f".{domain}")
    if not domain or page_name == host or not page_name or "." in page_name:
        raise HTTPException(status_code=404)
    view = landing_view(page_name, code)
    if view is None:
        raise HTTPException(status_code=404)
    return view


def _respond(
    view: LandingView, code: str | None, notice: str | None = None, status: int = 200
) -> HTMLResponse:
    nonce = secrets.token_urlsafe(16)
    return HTMLResponse(
        render_landing(view, code if view.coded else None, nonce, notice),
        status_code=status,
        headers={
            "X-Robots-Tag": "noindex, nofollow",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "Content-Security-Policy": (
                f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
                "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
            ),
        },
    )


@app.exception_handler(405)
async def _no_such_page(request: Request, exc: Exception) -> Response:
    return Response(status_code=404)


@app.get("/")
def home(request: Request) -> HTMLResponse:
    return _respond(_view(request, None), None)


@app.get("/{code}")
def page(request: Request, code: str) -> HTMLResponse:
    view = _view(request, code)
    agent = request.headers.get("user-agent", "")
    if view.coded and not _PREVIEW_AGENT.search(agent):
        record_visit(code, agent)
    return _respond(view, code)


@app.post("/{code}/tap")
def tap(request: Request, code: str) -> Response:
    if _view(request, code).coded:
        record_tap(code)
    return Response(status_code=204)


@app.post("/{code}/lead")
def lead(
    request: Request,
    code: str,
    name: str = Form(""),
    phone: str = Form(""),
    message: str = Form(""),
    website: str = Form(""),
    mailer: Mailer | None = Depends(_mailer),
) -> HTMLResponse:
    view = _view(request, code)
    if not view.coded or view.ended or view.page.get("action") not in ("form", "both"):
        return _respond(view, code)
    try:
        submit_lead(code, name, phone, message, website, mailer)
    except ValidationError as refusal:
        return _respond(view, code, notice=str(refusal), status=400)
    return _respond(view, code, notice="sent")


@app.post("/{code}/stop")
def stop(request: Request, code: str) -> HTMLResponse:
    view = _view(request, code)
    if not view.coded:
        return _respond(view, code)
    request_stop(code)
    return _respond(view, code, notice="stopped")
