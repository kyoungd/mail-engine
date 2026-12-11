"""What a landing page records, and what it shows (landing-flow.md steps 7 to 9;
implementation-plan.md 5.4; corrections C4, C17, C18, C19).

Every verb looks the code up itself in `pieces.mailer_code` and writes against that
piece and its contact. An unknown code writes nothing: a visit that cannot be matched
to a card is never guessed onto one, and nothing is left for the nightly orphan sweep.
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from config.params import LEADS_PER_CODE
from db.readonly import readonly_connection
from db.session import transaction
from domain.errors import ValidationError
from domain.types import Business
from seams.mailer import Mailer
from service.contacts import suppress
from service.ingestion import append_event
from service.queries import get_business

STOP_REASON = "asked on the landing page"
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PIECE = (
    "select p.id, p.contact_id, w.campaign_id, c.business_id from pieces p "
    "join waves w on w.id = p.wave_id join campaigns c on c.id = w.campaign_id "
    "where p.mailer_code = %s"
)


@dataclass(frozen=True)
class LandingView:
    business: Business
    page: dict[str, Any]
    # The code is a card of this business: the page may record and take a form.
    coded: bool
    ended: bool


def _piece(cur, code: str) -> tuple[UUID, UUID, UUID, UUID] | None:
    cur.execute(_PIECE, (code.lower(),))
    return cur.fetchone()


def landing_view(page_name: str, code: str | None, today: date | None = None) -> LandingView | None:
    """The page a request is shown: the page of the code's own card, or, for no code
    or one that is not this business's, the page of the business's latest mailing.
    None when the name is no business's, or the business has mailed no page yet."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("select id from businesses where page_name = %s", (page_name,))
            row = cur.fetchone()
            if row is None:
                return None
            business_id = row[0]
            page = None
            if code:
                cur.execute(
                    "select v.creative->'page' from pieces p "
                    "join waves w on w.id = p.wave_id "
                    "join campaigns c on c.id = w.campaign_id "
                    "join variants v on v.id = p.variant_id "
                    "where p.mailer_code = %s and c.business_id = %s",
                    (code.lower(), business_id),
                )
                row = cur.fetchone()
                page = row[0] if row else None
            coded = page is not None
            if page is None:
                cur.execute(
                    "select v.creative->'page' from pieces p "
                    "join waves w on w.id = p.wave_id "
                    "join campaigns c on c.id = w.campaign_id "
                    "join variants v on v.id = p.variant_id "
                    "where c.business_id = %s and v.creative ? 'page' "
                    "order by p.created_at desc, p.id limit 1",
                    (business_id,),
                )
                row = cur.fetchone()
                page = row[0] if row else None
    if page is None:
        return None
    ends = page.get("offer_ends")
    ended = bool(ends) and date.fromisoformat(ends) < (today or date.today())
    return LandingView(get_business(business_id), page, coded, ended)


def _record(code: str, event_type: str, payload: dict[str, Any]) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            piece = _piece(cur, code)
            if piece is None:
                return
            append_event(
                cur, "landing", event_type, datetime.now(UTC),
                {"mailer_code": code.lower(), **payload},
                contact_id=piece[1], piece_id=piece[0],
            )


def record_visit(code: str, agent: str) -> None:
    _record(code, "page.visit", {"agent": agent[:200]})


def record_tap(code: str) -> None:
    _record(code, "page.cta_click", {})


def set_lead_email(business_id: UUID, email: str) -> None:
    email = email.strip()
    if not _EMAIL.fullmatch(email):
        raise ValidationError("bad_email", f"{email!r} is not an email address")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update businesses set lead_email = %s where id = %s", (email, business_id)
            )
            if cur.rowcount == 0:
                raise ValidationError("no_business", f"no business {business_id}")


def submit_lead(
    code: str,
    name: str,
    phone: str,
    message: str,
    trap: str,
    mailer: Mailer | None,
) -> None:
    """A sent form. A filled trap field is a machine's and is dropped, as is anything
    past LEADS_PER_CODE from one code. The lead and its event are one transaction; the
    email follows, and `emailed_at` is stamped only after it is accepted."""
    if trap.strip():
        return
    name, phone, message = name.strip()[:200], phone.strip()[:40], message.strip()[:2000]
    if not name or not phone:
        raise ValidationError("bad_lead", "a name and a phone number are both needed")
    with transaction() as conn:
        with conn.cursor() as cur:
            piece = _piece(cur, code)
            if piece is None:
                return
            piece_id, contact_id, campaign_id, business_id = piece
            cur.execute("select count(*) from leads where piece_id = %s", (piece_id,))
            row = cur.fetchone()
            assert row is not None
            if row[0] >= LEADS_PER_CODE:
                return
            cur.execute(
                "insert into leads (piece_id, contact_id, campaign_id, business_id, name, "
                "phone, message) values (%s, %s, %s, %s, %s, %s, %s) returning id",
                (piece_id, contact_id, campaign_id, business_id, name, phone, message or None),
            )
            row = cur.fetchone()
            assert row is not None
            lead_id = row[0]
            append_event(
                cur, "landing", "page.form_submitted", datetime.now(UTC),
                {"mailer_code": code.lower(), "lead_id": str(lead_id)},
                contact_id=contact_id, piece_id=piece_id,
            )
            cur.execute("select name, lead_email from businesses where id = %s", (business_id,))
            row = cur.fetchone()
            assert row is not None
            business_name, lead_email = row

    if mailer is None or not lead_email:
        return
    try:
        mailer.send(
            lead_email,
            f"New lead for {business_name}: {name}",
            f"Name: {name}\nPhone: {phone}\nMessage: {message or '(none)'}\n\n"
            f"Sent from the page of card {code.lower()}.\n",
        )
    except OSError:
        return
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("update leads set emailed_at = now() where id = %s", (lead_id,))


def request_stop(code: str) -> None:
    """"Don't mail me again", from a page opened with a card's code. The code is what
    says which business is asking; an unknown one changes nothing."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            piece = _piece(cur, code)
    if piece is None:
        return
    suppress(piece[1], "mail", STOP_REASON)
