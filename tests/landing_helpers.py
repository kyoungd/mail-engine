"""A campaign whose card and page have been mailed, arranged with the real verbs and
the fake printer (implementation-plan.md 5.4): pieces, and so codes, exist only once a
mailing is sent."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from seams.fakes import FakePrintApi
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    set_customer_worth,
    set_question,
    set_response_mode,
)
from service.cards import load_card
from service.execution import execute_wave
from service.landing import set_lead_email
from service.queries import get_campaign
from service.waves import approve_wave, draft_wave
from tests.factories import new_contact

HEADLINE = "A leak will not wait."
OFFER = "$49 inspection this month."


def side(inner: str) -> str:
    return (
        "<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt'>"
        f"{inner}</body></html>"
    )


def page(**changes) -> dict:
    made = {
        "headline": HEADLINE,
        "offer": OFFER,
        "offer_ends": None,
        "action": "both",
        "button_text": "Ask for a call back",
        "next_promise": "We call you back within one working day.",
        "proof": {
            "licence": "C36 123456",
            "years": "22 years in Burbank",
            "review": {"text": "Fixed the same day.", "name": "Dana R."},
        },
        "colours": {"background": "#ffffff", "text": "#1a1a1a", "accent": "#0b5cad"},
    }
    made.update(changes)
    return made


@dataclass(frozen=True)
class Mailed:
    business_id: UUID
    campaign_id: UUID
    contact_ids: list[UUID]
    codes: list[str]


def new_business(name: str = "Acme Plumbing", page_name: str = "acme") -> UUID:
    business_id = create_business(name, phone="818 555 0142", town="Burbank")
    claim_page_name(business_id, page_name)
    set_lead_email(business_id, "leads@acme.example")
    return business_id


def write_card(campaigns_root: Path, campaign_id: UUID, host: str, the_page: dict | None,
               card_name: str = "headline-led", headline: str = HEADLINE) -> None:
    folder = campaigns_root / get_campaign(campaign_id).folder / "cards" / card_name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "front.html").write_text(side(f"<h1>{headline}</h1>"))
    (folder / "back.html").write_text(
        side(f"<p>{OFFER}</p><p>See it: {host}/{{{{mailer_code}}}}</p>")
    )
    (folder / "variant.json").write_text(json.dumps(
        {"size": "6x9", "mail_type": "usps_first_class",
         "qr": {"side": "back", "width_in": 1.2, "x_in": 0.6, "y_in": 4.4}}
    ))
    if the_page is not None:
        (folder / "page.json").write_text(json.dumps(the_page))


def mail_a_campaign(
    campaigns_root: Path,
    owner_conn,
    *,
    business_id: UUID | None = None,
    page_name: str = "acme",
    name: str = "Spring Push",
    the_page: dict | None = None,
    contact_ids: list[UUID] | None = None,
    headline: str = HEADLINE,
) -> Mailed:
    if business_id is None:
        business_id = new_business(page_name=page_name)
    campaign_id = create_campaign(business_id, name)
    set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "page")
    set_customer_worth(campaign_id, 40000)
    write_card(
        campaigns_root, campaign_id, f"{page_name}.pages.example",
        the_page or page(headline=headline), headline=headline,
    )
    variant_id = load_card(campaign_id, "headline-led")

    if contact_ids is None:
        with owner_conn.cursor() as cur:
            contact_ids = [
                new_contact(cur, business_id=business_id),
                new_contact(cur, business_id=business_id),
            ]
        owner_conn.commit()
    wave_id = draft_wave(
        f"w-{uuid4()}", 1, {"trade": ["plumber"]}, {str(variant_id): 1.0},
        datetime.now(UTC).date() + timedelta(days=5), campaign_id=campaign_id,
    )
    approve_wave(wave_id, "young")
    execute_wave(wave_id, FakePrintApi())
    with owner_conn.cursor() as cur:
        cur.execute(
            "select mailer_code from pieces where wave_id = %s and contact_id = any(%s) "
            "order by array_position(%s, contact_id)",
            (wave_id, contact_ids, contact_ids),
        )
        codes = [r[0] for r in cur.fetchall()]
    owner_conn.commit()
    return Mailed(business_id, campaign_id, contact_ids, codes)
