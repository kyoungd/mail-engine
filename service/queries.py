"""Query verbs — the recurring reads the UI panels are built on (service contract §2).

Reads go through the read-only role. Each verb is exactly one round trip: no N+1,
no per-row queries. Cross-cutting math (days quiet, stalled, cost-per-response) is
folded in Python from that single result set.
"""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from psycopg import sql

from db.readonly import readonly_connection
from derivation.rules import INBOUND_TYPES
from domain.enums import ContactStage
from domain.errors import ValidationError
from domain.phone import to_e164
from domain.types import (
    LogEntry,
    Usage,
    ActivationCard,
    Business,
    Campaign,
    ContactCard,
    ContactSummary,
    Event,
    Mailing,
    Nudge,
    Variant,
    VariantStat,
    WaveDashboard,
    WaveDetail,
    WaveSummary,
)
from service.ingestion import EVENT_COLS, event_from_row

# Days without a first captured lead after signup before activation is "stalled".
# Mirrors the judgment job's STALL_DAYS default until Phase 4's config table owns it.
_STALL_DAYS = 14


def get_wave_dashboard(wave_id: UUID) -> WaveDashboard:
    """Pieces by status, response counts by variant, cost-per-response. One query
    returns a row per piece (with its variant and a responded flag); the rest is folded
    here."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select p.variant_id, v.name, p.status, coalesce(p.cost_cents, 0), "
                "exists (select 1 from events e where e.contact_id = p.contact_id "
                "and e.type = any(%s)) "
                "from pieces p join variants v on v.id = p.variant_id "
                "join contacts c on c.id = p.contact_id "
                # Seed pieces are excluded from every count here: a seed never responds,
                # so counting it would deflate the response rate (FR-7/FR-13).
                "where p.wave_id = %s and c.is_seed = false",
                (list(INBOUND_TYPES), wave_id),
            )
            rows = cur.fetchall()

    pieces_by_status: dict[str, int] = {}
    per_variant: dict[UUID, dict] = {}
    total_responses = 0
    total_cost = 0
    for variant_id, variant_name, status, cost_cents, responded in rows:
        pieces_by_status[status] = pieces_by_status.get(status, 0) + 1
        total_cost += cost_cents
        stat = per_variant.setdefault(
            variant_id,
            {"name": variant_name, "pieces": 0, "responses": 0, "cost": 0},
        )
        stat["pieces"] += 1
        stat["cost"] += cost_cents
        if responded:
            stat["responses"] += 1
            total_responses += 1

    by_variant = [
        VariantStat(
            variant_id=vid,
            variant_name=s["name"],
            pieces=s["pieces"],
            responses=s["responses"],
            cost_cents=s["cost"],
        )
        for vid, s in per_variant.items()
    ]
    cost_per_response = total_cost // total_responses if total_responses else None
    return WaveDashboard(
        wave_id=wave_id,
        pieces_by_status=pieces_by_status,
        by_variant=by_variant,
        responses=total_responses,
        cost_cents=total_cost,
        cost_per_response_cents=cost_per_response,
    )


def get_approval_queue() -> list[WaveSummary]:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, drop_number, status, scheduled_for from waves "
                "where status = 'draft' order by scheduled_for nulls last, created_at"
            )
            return [
                WaveSummary(
                    id=r[0],
                    name=r[1],
                    drop_number=r[2],
                    status=r[3],
                    scheduled_for=r[4],
                )
                for r in cur.fetchall()
            ]


def get_contact_timeline(contact_id: UUID) -> list[Event]:
    """The full story of one contact, chronological — the single most used view when
    a prospect calls back."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            # contact.dnc_checked is excluded: compliance audit trail at ~300k/year
            # would bury the story this view exists to tell (Phase 2); compliance
            # queries hit the type directly.
            cur.execute(
                sql.SQL(
                    "select {cols} from events where contact_id = %s "
                    "and type <> 'contact.dnc_checked' "
                    "order by occurred_at, id"
                ).format(cols=EVENT_COLS),
                (contact_id,),
            )
            return [event_from_row(r) for r in cur.fetchall()]


def get_pipeline() -> list[ContactCard]:
    """Contacts in responded/in_conversation, with last inbound, next action, days
    quiet. The 'CRM' in its entirety."""
    today = datetime.now(UTC).date()
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select c.id, c.business_name, c.segment, c.stage_snapshot, "
                "c.next_action_at, c.next_action_note, "
                "(select max(e.occurred_at) from events e where e.contact_id = c.id "
                "and e.type = any(%s)) "
                "from contacts c "
                "where c.stage_snapshot in ('responded', 'in_conversation') "
                "and c.is_seed = false "  # seeds never enter the pipeline (FR-7)
                "order by c.id",
                (list(INBOUND_TYPES),),
            )
            rows = cur.fetchall()

    cards = []
    for cid, name, segment, stage, next_at, note, last_inbound in rows:
        days_quiet = (today - last_inbound.date()).days if last_inbound else None
        cards.append(
            ContactCard(
                id=cid,
                business_name=name,
                segment=segment,
                stage_snapshot=ContactStage(stage),
                last_inbound_at=last_inbound,
                next_action_at=next_at,
                next_action_note=note,
                days_quiet=days_quiet,
            )
        )
    return cards


def get_activation_board() -> list[ActivationCard]:
    """Won customers with checklist status; stalled ones (no first lead past
    _STALL_DAYS) flagged."""
    today = datetime.now(UTC).date()
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select a.contact_id, c.business_name, a.signed_up_at, a.forwarding_at, "
                "a.calendar_at, a.first_lead_at "
                "from activation a join contacts c on c.id = a.contact_id "
                "where c.is_seed = false "  # seeds never sign up; exclude defensively (FR-7)
                "order by a.signed_up_at"
            )
            rows = cur.fetchall()

    cards = []
    for cid, name, signed_up, forwarding, calendar, first_lead in rows:
        stalled = first_lead is None and (today - signed_up.date()).days > _STALL_DAYS
        cards.append(
            ActivationCard(
                contact_id=cid,
                business_name=name,
                signed_up_at=signed_up,
                forwarding_at=forwarding,
                calendar_at=calendar,
                first_lead_at=first_lead,
                stalled=stalled,
            )
        )
    return cards


def list_waves() -> list[WaveSummary]:
    """Every wave regardless of status, newest drop first — the wave index view."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, drop_number, status, scheduled_for, executed_at "
                "from waves order by drop_number desc, created_at desc"
            )
            return [
                WaveSummary(
                    id=r[0],
                    name=r[1],
                    drop_number=r[2],
                    status=r[3],
                    scheduled_for=r[4],
                    executed_at=r[5],
                )
                for r in cur.fetchall()
            ]


def get_wave(wave_id: UUID) -> WaveDetail:
    """One wave as stored — the edit form renders exactly what draft_wave persisted."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, drop_number, status, audience_rule, variant_split, "
                "scheduled_for from waves where id = %s",
                (wave_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_wave", f"no wave {wave_id}")
            return WaveDetail(
                id=row[0],
                name=row[1],
                drop_number=row[2],
                status=row[3],
                audience_rule=row[4],
                variant_split=row[5],
                scheduled_for=row[6],
            )


def get_variant(variant_id: UUID) -> Variant:
    """One variant with its creative — the preview page renders exactly what's stored."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, hypothesis, creative, created_at "
                "from variants where id = %s",
                (variant_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_variant", f"no variant {variant_id}")
            return Variant(
                id=row[0], name=row[1], hypothesis=row[2], creative=row[3],
                created_at=row[4],
            )


def list_variants() -> list[Variant]:
    """Every creative variant with its hypothesis, newest first."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, name, hypothesis, creative, created_at from variants "
                "order by created_at desc"
            )
            return [
                Variant(
                    id=r[0],
                    name=r[1],
                    hypothesis=r[2],
                    creative=r[3],
                    created_at=r[4],
                )
                for r in cur.fetchall()
            ]


_BUSINESS_COLS = (
    "id, name, page_name, phone_e164, web_address, licence, town, created_at, lead_email"
)
_CAMPAIGN_COLS = (
    "id, business_id, name, status, question, response_mode, customer_worth_cents, "
    "folder, created_at, fit_warning"
)


def _business(row) -> Business:
    return Business(
        id=row[0], name=row[1], page_name=row[2], phone_e164=row[3], web_address=row[4],
        licence=row[5], town=row[6], created_at=row[7], lead_email=row[8],
    )


def _campaign(row) -> Campaign:
    return Campaign(
        id=row[0], business_id=row[1], name=row[2], status=row[3], question=row[4],
        response_mode=row[5], customer_worth_cents=row[6], folder=row[7], created_at=row[8],
        fit_warning=row[9],
    )


def get_business(business_id: UUID) -> Business:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"select {_BUSINESS_COLS} from businesses where id = %s", (business_id,)
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_business", f"no business {business_id}")
            return _business(row)


def list_businesses() -> list[Business]:
    """Every business, oldest first."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"select {_BUSINESS_COLS} from businesses order by created_at, id")
            return [_business(r) for r in cur.fetchall()]


def campaign_log(campaign_id: UUID, limit: int | None = None) -> list[LogEntry]:
    """A campaign's record, oldest first; with `limit`, its newest rows."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, at, actor, actor_email, action, detail from campaign_log "
                "where campaign_id = %s order by id desc limit %s",
                (campaign_id, limit),
            )
            rows = cur.fetchall()
    return [
        LogEntry(id=r[0], at=r[1], actor=r[2], actor_email=r[3], action=r[4], detail=r[5])
        for r in reversed(rows)
    ]


def find_business_contacts(business_id: UUID, search: str) -> list[tuple[UUID, str, str | None]]:
    """A business's own contacts by exact phone, or by part of a name: (id, name,
    town), at most ten. Never another business's, and never its own seed addresses."""
    phone = to_e164(search)
    wanted = search.strip()
    if phone is None and not wanted:
        raise ValidationError("bad_search", "give a phone number or part of a name")
    pattern = "%" + wanted.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            if phone is not None:
                cur.execute(
                    "select id, business_name, addr_city from contacts where business_id = %s "
                    "and is_seed = false and phone_e164 = %s order by id limit 10",
                    (business_id, phone),
                )
            else:
                cur.execute(
                    "select id, business_name, addr_city from contacts where business_id = %s "
                    "and is_seed = false and business_name ilike %s order by business_name, id "
                    "limit 10",
                    (business_id, pattern),
                )
            return [(r[0], r[1] or "", r[2]) for r in cur.fetchall()]


def business_contact(campaign_id: UUID, contact_id: UUID) -> dict[str, Any]:
    """One contact of the campaign's own business, for the owner to look at. Refused
    (`not_your_contact`) for anyone else's."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select c.business_name, c.addr_line1, c.addr_city, c.addr_state, c.addr_zip, "
                "c.do_not_mail from contacts c join campaigns g on g.business_id = c.business_id "
                "where c.id = %s and g.id = %s and c.is_seed = false",
                (contact_id, campaign_id),
            )
            row = cur.fetchone()
    if row is None:
        raise ValidationError("not_your_contact", "this business holds no such contact")
    return {
        "name": row[0], "line1": row[1], "city": row[2], "state": row[3], "zip": row[4],
        "do_not_mail": row[5],
    }


def monthly_amount(campaign_id: UUID) -> int | None:
    """The cards for each mailing the owner last agreed, or None."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select (detail->>'cards')::int from campaign_log where campaign_id = %s "
                "and action = 'monthly_amount' order by id desc limit 1",
                (campaign_id,),
            )
            row = cur.fetchone()
    return None if row is None else row[0]


def campaign_cost(campaign_id: UUID) -> dict[str, Usage]:
    """What the guide has cost on a campaign, in tokens, by model. Money is worked out
    where the total is shown: the price of a token changes."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select model, sum(input_tokens), sum(output_tokens), "
                "sum(cache_read_tokens), sum(cache_write_tokens) from campaign_messages "
                "where campaign_id = %s and model is not null group by model order by model",
                (campaign_id,),
            )
            return {r[0]: Usage(int(r[1]), int(r[2]), int(r[3]), int(r[4])) for r in cur.fetchall()}


def campaign_made(campaign_id: UUID) -> tuple[bool, bool, bool]:
    """Whether the campaign has a list, a loaded card, and a loaded page."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select exists (select 1 from lists where campaign_id = %(c)s), "
                "exists (select 1 from variants where campaign_id = %(c)s), "
                "exists (select 1 from variants where campaign_id = %(c)s "
                "and creative ? 'page')",
                {"c": campaign_id},
            )
            row = cur.fetchone()
            assert row is not None
            return row[0], row[1], row[2]


def campaign_mailings(campaign_id: UUID) -> list[Mailing]:
    """The campaign's mailings that have not been cancelled, in order."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, drop_number, scheduled_for, read_on, status, approved_at, "
                "approved_by from waves where campaign_id = %s and status <> 'cancelled' "
                "order by drop_number, created_at",
                (campaign_id,),
            )
            return [
                Mailing(
                    id=r[0], number=r[1], scheduled_for=r[2], read_on=r[3], status=r[4],
                    approved_at=r[5], approved_by=r[6],
                )
                for r in cur.fetchall()
            ]


def get_campaign(campaign_id: UUID) -> Campaign:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"select {_CAMPAIGN_COLS} from campaigns where id = %s", (campaign_id,)
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")
            return _campaign(row)


def list_campaigns(business_id: UUID) -> list[Campaign]:
    """One business's campaigns, oldest first."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"select {_CAMPAIGN_COLS} from campaigns where business_id = %s "
                f"order by created_at, id",
                (business_id,),
            )
            return [_campaign(r) for r in cur.fetchall()]


def list_all_campaigns() -> list[tuple[Campaign, str]]:
    """Every campaign with its business's name, newest first."""
    columns = ", ".join(f"c.{column.strip()}" for column in _CAMPAIGN_COLS.split(","))
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    "select {}, b.name from campaigns c join businesses b "
                    "on b.id = c.business_id order by c.created_at desc, c.id"
                ).format(sql.SQL(columns))  # type: ignore[arg-type]
            )
            return [(_campaign(r), r[len(r) - 1]) for r in cur.fetchall()]


def search_contacts(q: str, limit: int = 50) -> list[ContactSummary]:
    """Browse/search contacts by name, trade, phone, list key, segment, or source.
    An empty query browses (source is not null, so every contact matches '%%').

    Trade and list key moved to the intake rows when contacts became business-grain, so
    both are searched — and displayed — through a lateral over those rows. A merged
    business legitimately holds several licence records, so both fields show the sorted
    distinct union pipe-delimited (`hvac|plumber`) rather than an arbitrary one of them."""
    pattern = f"%{q.strip()}%"
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "with intake as ("
                "  select contact_id, list_key, trades from intake_cslb_ca"
                "  union all"
                "  select contact_id, list_key, trades from intake_fbn_ca"
                "  union all"
                "  select contact_id, list_key, trades from intake_overture"
                "), agg as ("
                "  select i.contact_id,"
                "         string_agg(distinct i.list_key, '|' order by i.list_key) as list_keys,"
                "         string_agg(distinct t.trade, '|' order by t.trade) as trades"
                "  from intake i left join lateral unnest(i.trades) as t(trade) on true"
                "  group by i.contact_id"
                ") "
                "select c.id, c.business_name, c.contact_name, a.trades, c.segment, "
                "c.phone_e164, a.list_keys, c.source, c.stage_snapshot, c.do_not_mail "
                "from contacts c left join agg a on a.contact_id = c.id "
                "where c.business_name ilike %s or c.contact_name ilike %s "
                "or a.trades ilike %s or c.phone_e164 ilike %s or a.list_keys ilike %s "
                "or c.segment ilike %s or c.source ilike %s "
                "order by c.business_name nulls last, c.id limit %s",
                (pattern, pattern, pattern, pattern, pattern, pattern, pattern, limit),
            )
            return [
                ContactSummary(
                    id=r[0],
                    business_name=r[1],
                    contact_name=r[2],
                    trade=r[3],
                    segment=r[4],
                    phone_e164=r[5],
                    list_key=r[6],
                    source=r[7],
                    stage_snapshot=ContactStage(r[8]),
                    do_not_mail=r[9],
                )
                for r in cur.fetchall()
            ]


def list_orphans() -> list[Event]:
    """Unattributed events, newest first — the orphan queue FR-6 surfaces instead of
    guessing at attribution."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL(
                    "select {cols} from events where contact_id is null "
                    "order by occurred_at desc, id desc"
                ).format(cols=EVENT_COLS)
            )
            return [event_from_row(r) for r in cur.fetchall()]


def list_due_nudges(as_of: date | None = None) -> list[Nudge]:
    """What the push system would send: contacts whose next_action_at is due."""
    when = as_of if as_of is not None else datetime.now(UTC).date()
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, next_action_at, next_action_note from contacts "
                "where next_action_at is not null and next_action_at <= %s "
                "order by next_action_at, id",
                (when,),
            )
            return [
                Nudge(contact_id=r[0], next_action_at=r[1], next_action_note=r[2])
                for r in cur.fetchall()
            ]
