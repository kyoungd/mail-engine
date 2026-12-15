"""Lists: fetches, a campaign's list, its members and its report (list-flow.md;
implementation-plan.md 4.6 and 4.8).

A list is a selection of contacts, not a copy of the data. The data is held once: two
requests for the same businesses cause one fetch and one set of contacts.

A record moves forward or is set aside; none is dropped. What is set aside BEFORE
loading never becomes a contact, so it is kept in a file beside the fetched file and
counted on the list. What is set aside AFTER loading is a contact and is counted from
the database, through the one audience resolution every mailing uses.
"""

import csv
import os
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg import sql
from psycopg.types.json import Jsonb

from config.params import DIRECTORY_DOUBTFUL_BELOW
from db.readonly import readonly_connection
from db.session import transaction
from domain.errors import ValidationError
from domain.phone import to_e164
from domain.types import ListReport
from intake import overture
from intake.fbn_ca import CANONICAL_FIELDS
from seams.directory import Directory, ListCriteria, read_places
from service.campaigns import log_action, log_once
from service.contacts import load_list
from service.waves import _audience_where, list_business, resolve_audience

_ADAPTERS = {"overture": overture.convert}
_CHECKED_TABLES = ("intake_cslb_ca", "intake_fbn_ca", "intake_overture")


def record_fetch(
    source: str, release: str, criteria: dict[str, Any], rows: int, path: str,
    business_id: UUID | None = None,
) -> UUID:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "insert into list_fetches (source, release, criteria, rows, path, business_id) "
                "values (%s, %s, %s, %s, %s, %s) returning id",
                (source, release, Jsonb(criteria), rows, path, business_id),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


def find_fetch(
    source: str, release: str, criteria: dict[str, Any], business_id: UUID | None = None
) -> UUID | None:
    """An earlier fetch of the same release for exactly these criteria, made for the
    same business. One business's fetch is never found for another (PRD SR-1)."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id from list_fetches where source = %s and release = %s "
                "and criteria = %s and business_id is not distinct from %s "
                "order by fetched_at limit 1",
                (source, release, Jsonb(criteria), business_id),
            )
            row = cur.fetchone()
            return row[0] if row else None


def build_list(campaign_id: UUID, fetch_id: UUID, exclude_phones: tuple[str, ...] = ()) -> UUID:
    """Turn a fetch into a campaign's list: convert, load, select the members.

    The members are found by the list keys this fetch sent, which also finds a
    business loaded by an earlier fetch. A business already held under the same phone
    is attached by the loader, never duplicated.

    Everything is the campaign's business's own (PRD SR-1): the fetch must be that
    business's, and the load and the members are looked for within it."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("select business_id from campaigns where id = %s", (campaign_id,))
            campaign = cur.fetchone()
            if campaign is None:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")
            cur.execute(
                "select source, release, criteria, path, business_id "
                "from list_fetches where id = %s",
                (fetch_id,),
            )
            fetch = cur.fetchone()
            if fetch is None:
                raise ValidationError("no_fetch", f"no fetch {fetch_id}")
    source, release, criteria, path, fetched_for = fetch
    business_id = campaign[0]
    if fetched_for != business_id:
        raise ValidationError(
            "not_your_fetch", f"fetch {fetch_id} was not made for this campaign's business"
        )

    places = read_places(path)
    accepted, set_aside = _ADAPTERS[source](
        places, DIRECTORY_DOUBTFUL_BELOW, ListCriteria.from_dict(criteria).exclude_chains
    )
    base = path.removesuffix(".jsonl")
    with open(f"{base}.set-aside.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["reason", "source_id", "name", "phones", "street", "city", "region",
                         "postcode", "category", "confidence", "operating_status", "brand"])
        for place, reason in set_aside:
            writer.writerow([reason, place.source_id, place.name, "|".join(place.phones),
                             place.street, place.city, place.region, place.postcode,
                             place.category, place.confidence, place.operating_status,
                             place.brand])
    canonical = f"{base}.intake.csv"
    with open(canonical, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CANONICAL_FIELDS)
        writer.writeheader()
        writer.writerows(accepted)
    load_list(canonical, f"{source}-{release}", business_id=business_id)

    by_key = {f"{overture.LIST_KEY_PREFIX}{place.source_id}": place for place in places}
    keys = [row["list_key"] for row in accepted]
    excluded_phones = {to_e164(phone) for phone in exclude_phones} - {None}
    counts: dict[str, Any] = {
        "found": len(places),
        "set_aside": {reason: 0 for reason in overture.REASONS},
        "excluded_by_owner": 0,
        "trimmed": 0,
    }
    for _, reason in set_aside:
        counts["set_aside"][reason] += 1

    with transaction() as conn:
        with conn.cursor() as cur:
            for key in keys:
                place = by_key[key]
                cur.execute(
                    "update intake_overture set overture_id = %s, category = %s, "
                    "confidence = %s, source_licence = %s "
                    "where list_key = %s and overture_id is null and business_id = %s",
                    (place.source_id, place.category, place.confidence,
                     place.source_licence, key, business_id),
                )
            cur.execute(
                "select i.list_key, i.contact_id, c.phone_e164 from intake_overture i "
                "join contacts c on c.id = i.contact_id "
                "where i.list_key = any(%s) and i.business_id = %s",
                (keys, business_id),
            )
            held = {key: (contact_id, phone) for key, contact_id, phone in cur.fetchall()}
            members: list[UUID] = []
            for key in keys:
                contact_id, phone = held[key]
                if contact_id in members:
                    counts["set_aside"]["duplicate"] += 1
                elif phone in excluded_phones:
                    counts["excluded_by_owner"] += 1
                else:
                    members.append(contact_id)
            cur.execute(
                "insert into lists (business_id, campaign_id, fetch_id, criteria, counts) "
                "values (%s, %s, %s, %s, %s) returning id",
                (business_id, campaign_id, fetch_id, Jsonb(criteria), Jsonb(counts)),
            )
            row = cur.fetchone()
            assert row is not None
            list_id = row[0]
            cur.executemany(
                "insert into list_members (list_id, contact_id) values (%s, %s)",
                [(list_id, contact_id) for contact_id in members],
            )
    return list_id


def latest_list(campaign_id: UUID) -> UUID | None:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id from lists where campaign_id = %s order by created_at desc, id limit 1",
                (campaign_id,),
            )
            row = cur.fetchone()
            return row[0] if row else None


def list_report(list_id: UUID) -> ListReport:
    """What was found, what was set aside and why, and what is ready. The parts sum
    to what was found. The after-loading parts come from ONE call to the audience
    resolution every mailing uses, so the report cannot disagree with a mailing."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select l.counts, l.check_declined_at, f.release, f.fetched_at, "
                "(select count(*) from list_members m where m.list_id = l.id) "
                "from lists l join list_fetches f on f.id = l.fetch_id where l.id = %s",
                (list_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_list", f"no list {list_id}")
            counts, declined_at, release, fetched_at, members = row
            audience = resolve_audience(cur, {"list": str(list_id)})
            cur.execute(
                "select count(*) from contacts where id = any(%s) and is_seed = false",
                (audience.ids,),
            )
            ready_row = cur.fetchone()
            assert ready_row is not None
            cur.execute(
                "select count(*) from list_members m join contacts c on c.id = m.contact_id "
                "where m.list_id = %s and m.contact_id = any(%s) and c.is_seed = false "
                "and m.slice is distinct from 1 and exists (select 1 from list_members p "
                "where p.list_id = m.list_id and p.slice is not null)",
                (list_id, audience.ids),
            )
            waiting_row = cur.fetchone()
            assert waiting_row is not None
            waiting = waiting_row[0]
            ready = ready_row[0] - waiting
            ready_and_waiting = ready_row[0]
    return ListReport(
        found=counts["found"],
        set_aside=dict(counts["set_aside"]),
        excluded_by_owner=counts["excluded_by_owner"],
        waiting=waiting,
        do_not_mail=members - ready_and_waiting - audience.excluded_undeliverable
        - audience.deduped_delivery_point,
        undeliverable=audience.excluded_undeliverable,
        shared_address=audience.deduped_delivery_point,
        ready=ready,
        release=release,
        fetched_at=fetched_at,
        check_declined_at=declined_at,
    )


def _business_of_campaign(campaign_id: UUID) -> tuple[UUID, str]:
    """The campaign's business and that business's folder name, which is the first part
    of the campaign's own folder."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("select business_id, folder from campaigns where id = %s", (campaign_id,))
            row = cur.fetchone()
    if row is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")
    return row[0], Path(row[1]).parts[0]


def fetch_and_build(
    campaign_id: UUID,
    directory: Directory,
    criteria: ListCriteria,
    dest_dir: str,
    exclude_phones: tuple[str, ...] = (),
) -> dict[str, Any]:
    """The work of a list job: recall an earlier fetch or make one, then build the
    campaign's list from it. A fetch is recalled only for the campaign's own business,
    and its files are written under that business's folder in `dest_dir`."""
    business_id, folder = _business_of_campaign(campaign_id)
    release = directory.release()
    fetch_id = find_fetch(directory.name, release, criteria.as_dict(), business_id)
    reused = fetch_id is not None
    if fetch_id is None:
        fetched = directory.fetch(criteria, str(Path(dest_dir) / folder))
        fetch_id = record_fetch(
            directory.name, fetched.release, criteria.as_dict(), fetched.rows, fetched.path,
            business_id,
        )
    list_id = build_list(campaign_id, fetch_id, exclude_phones)
    report = list_report(list_id)
    return {
        "list_id": str(list_id),
        "reused_an_earlier_fetch": reused,
        "found": report.found,
        "ready": report.ready,
    }


def _campaign_list(cur, campaign_id: UUID, list_id: UUID) -> None:
    cur.execute(
        "select 1 from lists where id = %s and campaign_id = %s", (list_id, campaign_id)
    )
    if cur.fetchone() is None:
        raise ValidationError("no_list", f"campaign {campaign_id} has no list {list_id}")


def show_list_preview(
    campaign_id: UUID, directory: Directory, criteria: ListCriteria
) -> dict[str, Any]:
    """What the owner is shown before a list is fetched: how many match, ten of them,
    and where they come from and on what terms. Showing it is a row in the record
    (PRD section 6, rule 2)."""
    count = directory.count(criteria)
    sample = directory.sample(criteria, 10)
    log_once(
        campaign_id, "system", "list_preview_shown",
        {"criteria": criteria.as_dict(), "source": directory.name,
         "release": directory.release(), "count": count},
    )
    return {
        "count": count,
        "sample": sample,
        "source": directory.name,
        "release": directory.release(),
        "terms": directory.terms,
    }


def agree_fetch(campaign_id: UUID, directory: Directory, criteria: ListCriteria) -> None:
    """PRD section 6, rule 2: no list is fetched before the owner was shown the preview
    of exactly these criteria and the monthly amount is recorded. Writes the source, its
    release and its terms to the record."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select exists (select 1 from campaign_log where campaign_id = %(c)s "
                "and action = 'list_preview_shown' and detail->'criteria' = %(k)s), "
                "exists (select 1 from campaign_log where campaign_id = %(c)s "
                "and action = 'monthly_amount')",
                {"c": campaign_id, "k": Jsonb(criteria.as_dict())},
            )
            row = cur.fetchone()
            assert row is not None
    missing = [
        words for present, words in (
            (row[0], "the preview of exactly this kind of business and area was not shown"),
            (row[1], "the monthly amount is not recorded"),
        ) if not present
    ]
    if missing:
        raise ValidationError("list_not_agreed", "; ".join(missing))
    log_action(
        campaign_id, "system", "list_fetch_agreed",
        {"criteria": criteria.as_dict(), "source": directory.name,
         "release": directory.release(), "terms": directory.terms},
    )


def unchecked_members(list_id: UUID) -> list[UUID]:
    """The list's contacts a mailing would reach whose address the post office has not
    been asked about. Only these are paid for: the free filters run first."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            business_id = list_business(cur, list_id)
    where, params = _audience_where({"list": str(list_id)}, business_id)
    unverified = sql.SQL(" or ").join(
        sql.SQL(
            "exists (select 1 from {t} i where i.contact_id = c.id and i.is_primary "
            "and i.std_verified_at is null)"
        ).format(t=sql.Identifier(table))
        for table in _CHECKED_TABLES
    )
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("select c.id from contacts c where {where} and ({unverified}) "
                        "order by c.id").format(where=where, unverified=unverified),
                params,
            )
            return [r[0] for r in cur.fetchall()]


def _price_cents() -> int:
    raw = os.environ.get("ADDRESS_CHECK_COST_CENTS", "")
    if not raw:
        raise ValidationError(
            "no_price", "ADDRESS_CHECK_COST_CENTS is not set, so the check has no price"
        )
    return int(raw)


def address_check_cost(list_id: UUID) -> int:
    return len(unchecked_members(list_id)) * _price_cents()


def approve_address_check(
    campaign_id: UUID, list_id: UUID, shown_count: int, approved_by: str | None = None
) -> tuple[list[UUID], int]:
    """The contacts to check and the cost, for the count the owner was shown. Refused
    when the count has changed since: the owner approves what they saw. An earlier
    skip is cleared: the owner has changed their mind."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            _campaign_list(cur, campaign_id, list_id)
    unchecked = unchecked_members(list_id)
    if len(unchecked) != shown_count:
        raise ValidationError(
            "stale_preview",
            f"{len(unchecked)} addresses are unchecked now, not the {shown_count} shown",
        )
    if not unchecked:
        raise ValidationError("nothing_to_check", "every address on the list is checked")
    cost = len(unchecked) * _price_cents()
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("update lists set check_declined_at = null where id = %s", (list_id,))
            log_action(
                campaign_id, "owner", "address_check_approved",
                {"list_id": str(list_id), "count": len(unchecked), "cost_cents": cost},
                actor_email=approved_by, cur=cur,
            )
    return unchecked, cost


def decline_check(campaign_id: UUID, list_id: UUID, declined_by: str | None = None) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            _campaign_list(cur, campaign_id, list_id)
            cur.execute(
                "update lists set check_declined_at = now() where id = %s", (list_id,)
            )
            log_action(
                campaign_id, "owner", "address_check_declined", {"list_id": str(list_id)},
                actor_email=declined_by, cur=cur,
            )


def check_preview(campaign_id: UUID, list_id: UUID) -> dict[str, Any]:
    """What the owner is shown before approving an address check: how many addresses
    are unchecked, the cost, and whether they already declined."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            _campaign_list(cur, campaign_id, list_id)
            cur.execute("select check_declined_at from lists where id = %s", (list_id,))
            row = cur.fetchone()
            assert row is not None
    unchecked = len(unchecked_members(list_id))
    return {
        "unchecked": unchecked,
        "cost_cents": unchecked * _price_cents(),
        "declined_at": row[0],
    }
