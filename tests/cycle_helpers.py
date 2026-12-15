"""A campaign that is ready for its mailings to be planned: a question, a worth, a
loaded card with its page, and a list from made-up directory places."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from seams.directory import ListCriteria
from seams.fakes import FakeDirectory
from service.campaigns import (
    create_campaign,
    set_customer_worth,
    set_question,
    set_response_mode,
)
from db.session import transaction
from service.cards import load_card
from service.contacts import ensure_seed_contacts
from service.lists import fetch_and_build, latest_list
from tests.factories import new_contact
from tests.landing_helpers import new_business, page, write_card
from tests.places import phone, place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
CARD = "headline-led"
OWN_ADDRESS = {
    "name": "Owner", "line1": "1 Acme Way", "city": "Burbank", "state": "CA", "zip": "91505",
}


def day(n: int):
    return datetime.now(UTC).date() + timedelta(days=n)


@dataclass(frozen=True)
class Ready:
    business_id: UUID
    campaign_id: UUID
    list_id: UUID
    variant_id: UUID


def ready_campaign(
    campaigns_root: Path, tmp_path: Path, places: int = 6, *, worth: bool = True,
    name: str = "Spring Push", business_id: UUID | None = None, first_place: int = 1,
) -> Ready:
    if business_id is None:
        business_id = new_business()
    campaign_id = create_campaign(business_id, name)
    set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "page")
    set_customer_worth(campaign_id, 40000)
    write_card(campaigns_root, campaign_id, "acme.pages.example", page())
    variant_id = load_card(campaign_id, CARD)
    if not worth:
        with transaction() as conn:
            conn.execute(
                "update campaigns set customer_worth_cents = null where id = %s", (campaign_id,)
            )
    fetch_and_build(
        campaign_id,
        FakeDirectory([place(n) for n in range(first_place, first_place + places)]),
        CRITERIA, str(tmp_path / f"directory-{campaign_id}"),
    )
    list_id = latest_list(campaign_id)
    assert list_id is not None
    return Ready(business_id, campaign_id, list_id, variant_id)


def contact_id(conn, n: int) -> UUID:
    with conn.cursor() as cur:
        cur.execute("select id from contacts where phone_e164 = %s", (phone(n),))
        row = cur.fetchone()
    conn.commit()
    assert row is not None
    return row[0]


def own_address(business_id: UUID) -> None:
    """The business's own address on file: every mailing includes a card to it, and no
    mailing is approved without one (PRD section 6, rule 6)."""
    ensure_seed_contacts([OWN_ADDRESS], business_id)


def seed_contact(conn, business_id: UUID) -> UUID:
    with conn.cursor() as cur:
        made = new_contact(
            cur, intake=False, source="seed", seed_key="seed-owner", is_seed=True,
            segment="seed", business_name="The owner's own address",
            business_id=business_id,
        )
    conn.commit()
    return made
