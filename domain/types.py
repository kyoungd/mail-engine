"""Domain value types — one frozen dataclass per table, mirroring the DDL rows.
Report/preview DTOs (AudiencePreview, IntakeReport, ...) are defined by the
phases whose verbs return them, not here."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from uuid import UUID

from domain.enums import ContactStage, EventSource, PieceStatus, WaveStatus


@dataclass(frozen=True, kw_only=True)
class Contact:
    id: UUID
    list_key: str | None = None
    business_name: str | None = None
    contact_name: str | None = None
    trade: str | None = None
    license_class: str | None = None
    phone_e164: str | None = None
    email: str | None = None
    addr_line1: str | None = None
    addr_line2: str | None = None
    addr_city: str | None = None
    addr_state: str | None = None
    addr_zip: str | None = None
    addr_validated_at: datetime | None = None
    segment: str | None = None
    source: str = "cslb"
    stage_snapshot: ContactStage = ContactStage.PROSPECT
    stage_computed_at: datetime | None = None
    next_action_at: date | None = None
    next_action_note: str | None = None
    do_not_mail: bool = False
    do_not_text: bool = False
    is_seed: bool = False
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, kw_only=True)
class Variant:
    id: UUID
    name: str
    hypothesis: str
    creative: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class Business:
    id: UUID
    name: str
    page_name: str | None
    phone_e164: str | None
    web_address: str | None
    licence: str | None
    town: str | None
    created_at: datetime
    lead_email: str | None = None


@dataclass(frozen=True, kw_only=True)
class User:
    """Someone the operator allowed to sign in."""

    id: UUID
    email: str


@dataclass(frozen=True, kw_only=True)
class Mailing:
    """One mailing of a campaign's cycle."""

    id: UUID
    number: int
    scheduled_for: date | None
    read_on: date | None
    status: str
    approved_at: datetime | None
    approved_by: str | None


@dataclass(frozen=True, kw_only=True)
class Campaign:
    id: UUID
    business_id: UUID
    name: str
    status: str
    question: str | None
    response_mode: str | None
    customer_worth_cents: int | None
    folder: str
    created_at: datetime
    fit_warning: str | None = None


@dataclass(frozen=True, kw_only=True)
class Message:
    """One message as the owner saw it."""

    id: int
    sitting: int
    role: str
    text: str
    pane: dict[str, Any] | None
    created_at: datetime


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    # Whether the provider is asked to hold the model to the schema. The adapter
    # checks every input against the schema itself either way.
    strict: bool = True


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True, kw_only=True)
class Turn:
    """One turn of a sitting. `role` is owner, guide or tool. `blocks` is the
    provider's own content for a guide turn, opaque outside its adapter."""

    role: str
    text: str = ""
    blocks: list[dict[str, Any]] | None = None
    results: tuple[ToolResult, ...] = ()


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True, kw_only=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass(frozen=True, kw_only=True)
class TurnEnd:
    """`stop` is "tool" when the model is waiting for tool results, else "end"."""

    stop: str
    blocks: list[dict[str, Any]]
    usage: Usage = Usage()


@dataclass(frozen=True, kw_only=True)
class Wave:
    id: UUID
    name: str
    drop_number: int
    audience_rule: dict[str, Any]
    variant_split: dict[str, Any]
    status: WaveStatus = WaveStatus.DRAFT
    scheduled_for: date | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    executed_at: datetime | None = None
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class Piece:
    id: UUID
    contact_id: UUID
    wave_id: UUID
    variant_id: UUID
    mailer_code: str
    lob_id: str | None = None
    status: PieceStatus = PieceStatus.CREATED
    cost_cents: int | None = None
    submitted_at: datetime | None = None
    delivered_at: datetime | None = None
    created_at: datetime


@dataclass(frozen=True, kw_only=True)
class Event:
    id: int
    contact_id: UUID | None = None
    piece_id: UUID | None = None
    source: EventSource
    type: str
    occurred_at: datetime
    ingested_at: datetime
    external_id: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, kw_only=True)
class Activation:
    contact_id: UUID
    signed_up_at: datetime
    forwarding_at: datetime | None = None
    calendar_at: datetime | None = None
    first_lead_at: datetime | None = None
    notes: str | None = None


@dataclass(frozen=True, kw_only=True)
class ContactFlags:
    """Human-authored suppression flags a contact carries into derivation.
    Columns already on `contacts`; this is the value the pure rules receive."""

    do_not_mail: bool = False
    do_not_text: bool = False


@dataclass(frozen=True)
class ResolutionReport:
    """resolve_orphans output: what the precedence chain matched, what remains."""

    matched: list[tuple[int, UUID]]
    orphaned: list[int]


@dataclass(frozen=True)
class RecomputeReport:
    contacts_updated: int


# --- Phase 2: report and view DTOs (returned by the contract verbs) ---


@dataclass(frozen=True)
class IntakeReport:
    loaded: int
    deduped: int
    invalid: int
    suppressed: int


@dataclass(frozen=True, kw_only=True)
class SampleContact:
    id: UUID
    business_name: str | None
    segment: str | None
    stage_snapshot: ContactStage


@dataclass(frozen=True, kw_only=True)
class ResolvedAudience:
    """What `resolve_audience` returns (design §6, operator-decided 2026-07-29).

    All three callers — preview, approve, execute — read `.ids`; only preview reads the
    counts. Deliberately ONE function rather than a second counts-returning variant for
    preview: two resolution paths would reintroduce the preview/execution divergence that
    unifying on this function fixed, and §6's guarantee — the approval screen shows
    exactly what fires — depends on there being a single path."""

    ids: list[UUID]
    excluded_undeliverable: int
    deduped_delivery_point: int


@dataclass(frozen=True, kw_only=True)
class AudiencePreview:
    count: int  # total pieces that will fire, seeds included (approve renders what fires)
    seed_count: int  # of which this many are seed pieces (FR-4), shown distinctly
    by_segment: dict[str, int]
    by_stage: dict[str, int]
    estimated_cost_cents: int
    sample: list[SampleContact]
    state_hash: str  # fingerprint of the resolved audience + variant split (approve carries it back)
    # Both trims are reported, never silent (§6, "no silent caps").
    excluded_undeliverable: int  # primary row's verdict was undeliverable
    deduped_delivery_point: int  # lost the keeper pick for a shared delivery point


@dataclass(frozen=True, kw_only=True)
class VerifyReport:
    """`verify_addresses` output. The two phases are counted apart because they answer
    different questions: `stamped`/`errored` is what the vendor did, `inherited` is what
    we were willing to write onto a contact off the back of it."""

    stamped: int  # rows that got a verdict (undeliverable included — a verdict is a result)
    errored: int  # rows the vendor failed on; unstamped, retried next run
    inherited: int  # contacts that took their primary row's standardized address


@dataclass(frozen=True)
class SeedReport:
    """ensure_seed_contacts output: how many seed contacts exist after the upsert, and
    how many of those this run created (vs. already present)."""

    total: int
    created: int


@dataclass(frozen=True, kw_only=True)
class VariantProof:
    """One variant's Lob test-render, shown on the approval screen (FR-3). The pdf_url
    is the vendor's final rendering — the print truth the founder approves."""

    variant_id: UUID
    variant_name: str
    pdf_url: str


@dataclass(frozen=True, kw_only=True)
class WaveSummary:
    id: UUID
    name: str
    drop_number: int
    status: WaveStatus
    scheduled_for: date | None
    executed_at: datetime | None = None  # stamped when the drop completes


@dataclass(frozen=True, kw_only=True)
class WaveDetail:
    id: UUID
    name: str
    drop_number: int
    status: WaveStatus
    audience_rule: dict[str, Any]
    variant_split: dict[str, Any]
    scheduled_for: date | None


@dataclass(frozen=True, kw_only=True)
class VariantStat:
    variant_id: UUID
    variant_name: str
    pieces: int
    responses: int
    cost_cents: int


@dataclass(frozen=True, kw_only=True)
class WaveDashboard:
    wave_id: UUID
    pieces_by_status: dict[str, int]
    by_variant: list[VariantStat]
    responses: int
    cost_cents: int
    cost_per_response_cents: int | None


@dataclass(frozen=True, kw_only=True)
class ContactSummary:
    """search_contacts row — the browse/search view, distinct from the pipeline's
    ContactCard (which carries response-state math this view doesn't need)."""

    id: UUID
    business_name: str | None
    contact_name: str | None
    trade: str | None
    segment: str | None
    phone_e164: str | None
    list_key: str | None
    source: str
    stage_snapshot: ContactStage
    do_not_mail: bool


@dataclass(frozen=True, kw_only=True)
class ContactCard:
    id: UUID
    business_name: str | None
    segment: str | None
    stage_snapshot: ContactStage
    last_inbound_at: datetime | None
    next_action_at: date | None
    next_action_note: str | None
    days_quiet: int | None


@dataclass(frozen=True, kw_only=True)
class ActivationCard:
    contact_id: UUID
    business_name: str | None
    signed_up_at: datetime
    forwarding_at: datetime | None
    calendar_at: datetime | None
    first_lead_at: datetime | None
    stalled: bool


@dataclass(frozen=True, kw_only=True)
class Nudge:
    contact_id: UUID
    next_action_at: date
    next_action_note: str | None


@dataclass(frozen=True, kw_only=True)
class ExecutionReport:
    """`left` and `seeds_added` are filled for a mailing whose approved audience was
    kept: how many approved contacts were not sent, by reason, and how many of the
    business's own addresses were added since the approval."""

    wave_id: UUID
    halted: bool
    reason: str | None
    pieces_created: int
    pieces_submitted: int
    approved_count: int | None
    resolved_count: int
    left: dict[str, int] = field(default_factory=dict)
    seeds_added: int = 0


@dataclass(frozen=True, kw_only=True)
class LogEntry:
    """One row of a campaign's record."""

    id: int
    at: datetime
    actor: str
    actor_email: str | None
    action: str
    detail: dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class ListReport:
    """A campaign's list in counts. The parts sum to `found`: set aside before
    loading (by reason), excluded by the owner, and of the members: do not mail,
    undeliverable, sharing an address with another member, ready, and waiting. `ready`
    is the slice being mailed (every ready member until a cycle is planned); `waiting`
    is the ready members in later slices."""

    found: int
    set_aside: dict[str, int]
    excluded_by_owner: int
    waiting: int
    do_not_mail: int
    undeliverable: int
    shared_address: int
    ready: int
    release: str
    fetched_at: datetime
    check_declined_at: datetime | None


@dataclass(frozen=True, kw_only=True)
class CampaignJob:
    id: UUID
    campaign_id: UUID
    kind: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    result: dict[str, Any] | None
    error: str | None
    approved_by: str | None
    cost_cents: int | None
