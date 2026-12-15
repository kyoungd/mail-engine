"""The business and the campaign (implementation-plan.md stage 1).

A campaign is one question and everything that answers it: a row, and a folder under
CAMPAIGNS_ROOT that holds its cards, its reports and its state file. The row and the
folder are made together or not at all — the folder is created inside the row's
transaction, so a folder that cannot be made leaves no row.

The business's folder is fixed by its first campaign. It is named from the business's
name at that moment and is not renamed when the business is: a second folder would
split the lessons file.
"""

import os
import re
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from psycopg import errors as pg_errors
from psycopg import sql
from psycopg.types.json import Json

from config.params import CYCLE_FINAL_READ_WEEKS, CYCLE_GAP_WEEKS, CYCLE_MAILINGS
from db.session import transaction
from domain.errors import ValidationError
from domain.phone import to_e164
from domain.types import Message, ToolResult, Turn, Usage
from service.waves import approve_wave, resolve_audience

STATE_FILE = "current-state.md"
BUSINESS_FILE = "business.md"

_PAGE_NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_BUSINESS_COLUMNS = {
    "name": "name",
    "phone": "phone_e164",
    "web_address": "web_address",
    "licence": "licence",
    "town": "town",
}
_RESPONSE_MODES = ("page", "call", "both")
_LOG_ACTORS = ("guide", "owner", "system")
_RESERVED_PAGE_NAMES = frozenset({"app", "www", "api", "admin", "mail"})
_ROLES = ("owner", "guide", "tool")


def slug(text: str) -> str:
    result = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    if not result:
        raise ValidationError("bad_name", f"{text!r} has no letters or digits to name a folder")
    return result


def write_whole(path: Path, text: str) -> None:
    """Replace a file whole: a crash leaves the old file or the new one, never half.
    The temporary file is beside the target because a rename cannot cross filesystems."""
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as tmp:
        tmp.write(text)
    os.replace(tmp.name, path)


def _root() -> Path:
    root = os.environ.get("CAMPAIGNS_ROOT")
    if not root:
        raise RuntimeError("CAMPAIGNS_ROOT is not set")
    return Path(root)


def _phone(raw: str | None) -> str | None:
    if not raw:
        return None
    phone = to_e164(raw)
    if phone is None:
        raise ValidationError("bad_phone", f"{raw!r} is not a 10-digit US phone number")
    return phone


def _business_folder(cur, business_id: UUID) -> str:
    cur.execute(
        "select b.name, "
        "(select c.folder from campaigns c where c.business_id = b.id "
        " order by c.created_at, c.id limit 1) "
        "from businesses b where b.id = %s",
        (business_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValidationError("no_business", f"no business {business_id}")
    name, first_campaign_folder = row
    if first_campaign_folder is not None:
        return str(Path(first_campaign_folder).parent)
    return f"{slug(name)}-{str(business_id)[:8]}"


def _campaign_folder(cur, campaign_id: UUID) -> str:
    cur.execute("select folder from campaigns where id = %s", (campaign_id,))
    row = cur.fetchone()
    if row is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")
    return row[0]


def _state_path(campaign_id: UUID) -> Path:
    root = _root()
    with transaction() as conn:
        with conn.cursor() as cur:
            return root / _campaign_folder(cur, campaign_id) / STATE_FILE


def _business_path(cur, business_id: UUID) -> Path:
    return _root() / _business_folder(cur, business_id) / BUSINESS_FILE


def _append_line(path: Path, line: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    earlier = path.read_text() if path.exists() else ""
    write_whole(path, f"{earlier}{line}\n")


def _set(campaign_id: UUID, column: str, value: Any) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("update campaigns set {} = %s where id = %s").format(
                    sql.Identifier(column)
                ),
                (value, campaign_id),
            )
            if cur.rowcount == 0:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")


def create_business(
    name: str,
    phone: str | None = None,
    web_address: str | None = None,
    licence: str | None = None,
    town: str | None = None,
) -> UUID:
    phone_e164 = _phone(phone)
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "insert into businesses (name, phone_e164, web_address, licence, town) "
                "values (%s, %s, %s, %s, %s) returning id",
                (name, phone_e164, web_address, licence, town),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


def _refuse_if_mailed(cur, business_id: UUID, what: str) -> None:
    """Once any mailing of a business is approved, its page name and its phone are on
    cards that will print, and neither is covered by the approval's fingerprint."""
    cur.execute(
        "select 1 from waves w join campaigns c on c.id = w.campaign_id "
        "where c.business_id = %s and w.approved_at is not null limit 1",
        (business_id,),
    )
    if cur.fetchone() is not None:
        raise ValidationError(
            "frozen_by_mailing",
            f"a mailing of this business has been approved, and its cards carry {what}; "
            f"it can no longer change",
        )


def update_business(business_id: UUID, **fields: Any) -> None:
    unknown = sorted(set(fields) - set(_BUSINESS_COLUMNS))
    if unknown:
        raise ValidationError(
            "bad_field",
            f"a business has no editable field {', '.join(unknown)} "
            f"(the page name is set by claim_page_name)",
        )
    if "phone" in fields:
        fields["phone"] = _phone(fields["phone"])
    if "name" in fields:
        fields["name"] = (fields["name"] or "").strip()
        if not fields["name"]:
            raise ValidationError("bad_name", "the business needs a name")
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = %s").format(sql.Identifier(_BUSINESS_COLUMNS[field])) for field in fields
    )
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("select phone_e164, name from businesses where id = %s", (business_id,))
            held = cur.fetchone()
            if held is not None and "phone" in fields and held[0] != fields["phone"]:
                _refuse_if_mailed(cur, business_id, "the phone number")
            if held is not None and "name" in fields and held[1] != fields["name"]:
                cur.execute(
                    "select 1 from businesses where lower(name) = lower(%s) and id <> %s limit 1",
                    (fields["name"], business_id),
                )
                if cur.fetchone() is not None:
                    raise ValidationError(
                        "name_taken", f"another business is named {fields['name']!r}"
                    )
                _refuse_if_mailed(cur, business_id, "a page signed with the business's name")
            cur.execute(
                sql.SQL("update businesses set {} where id = %s").format(assignments),
                [*fields.values(), business_id],
            )
            if cur.rowcount == 0:
                raise ValidationError("no_business", f"no business {business_id}")


def claim_page_name(business_id: UUID, page_name: str) -> None:
    if not _PAGE_NAME.fullmatch(page_name):
        raise ValidationError(
            "bad_page_name",
            f"{page_name!r} is not a page name: lowercase letters, digits and hyphens, "
            f"no hyphen first or last, 63 characters at most",
        )
    private = os.environ.get("PRIVATE_HOST", "").split(".")[0].lower()
    if page_name in _RESERVED_PAGE_NAMES or page_name == private:
        raise ValidationError(
            "reserved_page_name", f"the page name {page_name!r} is kept for the service itself"
        )
    with transaction() as conn:
        with conn.cursor() as cur:
            _refuse_if_mailed(cur, business_id, "the page name")
            try:
                cur.execute(
                    "update businesses set page_name = %s where id = %s",
                    (page_name, business_id),
                )
            except pg_errors.UniqueViolation:
                raise ValidationError(
                    "page_name_taken", f"another business holds the page name {page_name!r}"
                ) from None
            if cur.rowcount == 0:
                raise ValidationError("no_business", f"no business {business_id}")


def create_campaign(business_id: UUID, name: str) -> UUID:
    root = _root()
    with transaction() as conn:
        with conn.cursor() as cur:
            folder = f"{_business_folder(cur, business_id)}/{slug(name)}"
            path = (root / folder).resolve()
            if not path.is_relative_to(root.resolve()):
                raise ValidationError("bad_name", f"{name!r} names a folder outside the root")
            try:
                cur.execute(
                    "insert into campaigns (business_id, name, folder) "
                    "values (%s, %s, %s) returning id",
                    (business_id, name, folder),
                )
            except pg_errors.UniqueViolation:
                raise ValidationError(
                    "duplicate_name",
                    f"this business already has a campaign named like {name!r}",
                ) from None
            row = cur.fetchone()
            assert row is not None
            (path / "cards").mkdir(parents=True, exist_ok=True)
            (path / "reports").mkdir(exist_ok=True)
            (path / STATE_FILE).touch()
            return row[0]


def set_question(campaign_id: UUID, question: str) -> None:
    if not question or not question.strip():
        raise ValidationError("empty_question", "a campaign's question cannot be empty")
    _set(campaign_id, "question", question)


def set_response_mode(campaign_id: UUID, mode: str) -> None:
    if mode not in _RESPONSE_MODES:
        raise ValidationError(
            "bad_response_mode", f"{mode!r} is not one of {', '.join(_RESPONSE_MODES)}"
        )
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select response_mode, exists (select 1 from waves w "
                "where w.campaign_id = c.id and w.approved_at is not null) "
                "from campaigns c where c.id = %s for update",
                (campaign_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")
            if row[0] != mode and row[1]:
                raise ValidationError(
                    "frozen_by_mailing",
                    "a mailing of this campaign has been approved, and its cards tell the "
                    "reader how to answer; the way of answering can no longer change. A "
                    "different way of answering is a new campaign",
                )
            cur.execute(
                "update campaigns set response_mode = %s where id = %s", (mode, campaign_id)
            )


def set_customer_worth(campaign_id: UUID, cents: int) -> None:
    if cents <= 0:
        raise ValidationError("bad_worth", "a customer's worth must be more than zero")
    _set(campaign_id, "customer_worth_cents", cents)


def _require_ready(cur, campaign_id: UUID) -> None:
    cur.execute(
        "select status, question, response_mode, customer_worth_cents "
        "from campaigns where id = %s for update",
        (campaign_id,),
    )
    row = cur.fetchone()
    if row is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")
    status, question, response_mode, customer_worth_cents = row
    if status == "ended":
        raise ValidationError("campaign_ended", f"campaign {campaign_id} has ended")
    missing = [
        label
        for label, value in (
            ("question", question),
            ("response mode", response_mode),
            ("customer worth", customer_worth_cents),
        )
        if value is None
    ]
    if missing:
        raise ValidationError("not_ready", f"the campaign is missing: {', '.join(missing)}")


def activate_campaign(campaign_id: UUID) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            _require_ready(cur, campaign_id)
            cur.execute("update campaigns set status = 'active' where id = %s", (campaign_id,))


def plan_cycle(
    campaign_id: UUID, list_id: UUID, card_name: str, first_date: date,
    size: int | None = None,
) -> list[UUID]:
    """Draft the cycle: CYCLE_MAILINGS mailings of one card to one list,
    CYCLE_GAP_WEEKS apart, each with the day it is read (C11). A list with more ready
    businesses than `size` is numbered here, once, in a fixed order, into slices of
    `size`; the cycle mails slice 1 and the rest wait, so all the mailings
    go to the same businesses (C21). Each mailing still needs its own approval."""
    if size is None:
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "select (detail->>'cards')::int from campaign_log where campaign_id = %s "
                    "and action = 'monthly_amount' order by id desc limit 1",
                    (campaign_id,),
                )
                recorded = cur.fetchone()
        if recorded is None:
            raise ValidationError(
                "no_monthly_amount",
                "no size was given and no monthly amount is recorded for this campaign",
            )
        size = recorded[0]
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValidationError("bad_size", f"size must be a positive whole number, got {size!r}")
    if first_date <= datetime.now(UTC).date():
        raise ValidationError("not_future", "the first mailing's date must be in the future")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select folder, question from campaigns where id = %s for update",
                (campaign_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")
            folder, question = row
            if question is None:
                raise ValidationError("no_hypothesis", f"campaign {campaign_id} has no question yet")
            cur.execute(
                "select 1 from waves where campaign_id = %s and status <> 'cancelled' limit 1",
                (campaign_id,),
            )
            if cur.fetchone() is not None:
                raise ValidationError("cycle_exists", "this campaign's mailings are already planned")
            cur.execute(
                "select 1 from lists where id = %s and campaign_id = %s", (list_id, campaign_id)
            )
            if cur.fetchone() is None:
                raise ValidationError("no_list", f"the campaign has no list {list_id}")
            slug = folder.replace("/", "-")
            cur.execute(
                "select id from variants where name = %s and campaign_id = %s",
                (f"{slug}-{card_name}", campaign_id),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError(
                    "card_not_loaded", f"the campaign has no loaded card named {card_name}"
                )
            variant_id = row[0]

            cur.execute("select id from contacts where is_seed")
            seeds = {r[0] for r in cur.fetchall()}
            ready = [
                contact_id
                for contact_id in resolve_audience(cur, {"list": str(list_id)}).ids
                if contact_id not in seeds
            ]
            ready.sort(key=lambda contact_id: hashlib.md5(str(contact_id).encode()).hexdigest())
            # Every ready member is numbered into a slice of `size`, in that fixed order.
            # Nobody is deleted: the slices after the first wait for a later cycle.
            cur.execute(
                "update list_members m set slice = numbered.slice from "
                "unnest(%s::uuid[], %s::int[]) as numbered(contact_id, slice) "
                "where m.list_id = %s and m.contact_id = numbered.contact_id",
                (ready, [n // size + 1 for n in range(len(ready))], list_id),
            )

            gap = timedelta(weeks=CYCLE_GAP_WEEKS)
            dates = [first_date + gap * n for n in range(CYCLE_MAILINGS)]
            waves: list[UUID] = []
            for n, scheduled_for in enumerate(dates, start=1):
                rule: dict[str, Any] = {"list": str(list_id), "slice": 1}
                if n > 1:
                    rule["fresh_in_campaign"] = str(campaign_id)
                read_on = (
                    dates[n] - timedelta(days=1)
                    if n < CYCLE_MAILINGS
                    else scheduled_for + timedelta(weeks=CYCLE_FINAL_READ_WEEKS)
                )
                cur.execute(
                    "insert into waves (name, drop_number, audience_rule, variant_split, "
                    "scheduled_for, read_on, campaign_id) values (%s, %s, %s, %s, %s, %s, %s) "
                    "returning id",
                    (
                        f"{slug}-{n}", n, Json(rule), Json({str(variant_id): 1.0}),
                        scheduled_for, read_on, campaign_id,
                    ),
                )
                made = cur.fetchone()
                assert made is not None
                waves.append(made[0])
            return waves


def reschedule_mailing(wave_id: UUID, new_date: date) -> None:
    """Move a draft mailing to another day. Its reading date, and every later draft of
    its cycle with its reading date, move by the same number of days, so an owner who
    is a day late can still approve."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select campaign_id, drop_number, scheduled_for, status from waves "
                "where id = %s for update",
                (wave_id,),
            )
            row = cur.fetchone()
            if row is None or row[0] is None:
                raise ValidationError("no_mailing", f"no campaign mailing {wave_id}")
            campaign_id, number, scheduled_for, status = row
            if status != "draft":
                raise ValidationError("not_draft", f"the mailing is {status}, not draft")
            if new_date <= datetime.now(UTC).date():
                raise ValidationError("not_future", "a mailing's date must be in the future")
            days = (new_date - scheduled_for).days
            cur.execute(
                "update waves set scheduled_for = scheduled_for + %s, read_on = read_on + %s "
                "where campaign_id = %s and status = 'draft' and drop_number >= %s",
                (days, days, campaign_id, number),
            )


def approve_mailing(
    campaign_id: UUID, wave_id: UUID, approved_by: str, state_hash: str
) -> None:
    """The owner's button. Checks that the mailing is this campaign's and that the
    campaign is ready BEFORE anything is approved, so a campaign that is not ready
    leaves the mailing a draft. Then approves exactly what was shown, and a draft
    campaign becomes active. It does not send: the mailing goes on its date."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select 1 from waves where id = %s and campaign_id = %s", (wave_id, campaign_id)
            )
            if cur.fetchone() is None:
                raise ValidationError("no_mailing", f"the campaign has no mailing {wave_id}")
            _require_ready(cur, campaign_id)
            # PRD section 6, rule 6: every mailing includes a card to the owner's own
            # address, so they see what arrived and when.
            cur.execute(
                "select 1 from contacts c join campaigns g on g.business_id = c.business_id "
                "where g.id = %s and c.is_seed limit 1",
                (campaign_id,),
            )
            if cur.fetchone() is None:
                raise ValidationError(
                    "no_seed",
                    "the business has no address of its own on file, so no card of this "
                    "mailing would come back to the owner",
                )
    def record(cur: Any, count: int, price_cents: int) -> None:
        log_action(
            campaign_id, "owner", "mailing_approved",
            {
                "wave_id": str(wave_id), "fingerprint": state_hash, "count": count,
                "price_cents": price_cents, "total_cents": count * price_cents,
            },
            actor_email=approved_by, cur=cur,
        )

    approve_wave(wave_id, approved_by, state_hash, on_approved=record)
    activate_campaign(campaign_id)


def end_campaign(campaign_id: UUID, lesson: str) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select status, business_id from campaigns where id = %s for update",
                (campaign_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")
            status, business_id = row
            if status == "ended":
                raise ValidationError("campaign_ended", f"campaign {campaign_id} has ended")
            cur.execute("update campaigns set status = 'ended' where id = %s", (campaign_id,))
            _append_line(_business_path(cur, business_id), lesson)


def read_state(campaign_id: UUID) -> str:
    return _state_path(campaign_id).read_text()


def write_state(campaign_id: UUID, text: str) -> None:
    write_whole(_state_path(campaign_id), text)


def read_business_file(business_id: UUID) -> str:
    with transaction() as conn:
        with conn.cursor() as cur:
            path = _business_path(cur, business_id)
    return path.read_text() if path.exists() else ""


def append_lesson(business_id: UUID, line: str) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            path = _business_path(cur, business_id)
    _append_line(path, line)



def log_action(
    campaign_id: UUID,
    actor: str,
    action: str,
    detail: dict[str, Any] | None = None,
    actor_email: str | None = None,
    cur: Any = None,
) -> None:
    """The one writer of a campaign's record. Rows are only ever added. Pass `cur` to
    write in the caller's transaction, so the row exists exactly when the act does."""
    if actor not in _LOG_ACTORS:
        raise ValidationError("bad_actor", f"{actor!r} is not one of {', '.join(_LOG_ACTORS)}")

    def write(cursor: Any) -> None:
        _require_campaign(cursor, campaign_id)
        cursor.execute(
            "insert into campaign_log (campaign_id, actor, actor_email, action, detail) "
            "values (%s, %s, %s, %s, %s)",
            (campaign_id, actor, actor_email, action, Json(detail or {})),
        )

    if cur is not None:
        write(cur)
        return
    with transaction() as conn:
        with conn.cursor() as own:
            write(own)


def log_once(
    campaign_id: UUID, actor: str, action: str, detail: dict[str, Any]
) -> None:
    """Write a row unless the campaign already has one with this action and exactly
    this detail: something shown twice was shown."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select 1 from campaign_log where campaign_id = %s and action = %s "
                "and detail = %s::jsonb limit 1",
                (campaign_id, action, Json(detail)),
            )
            if cur.fetchone() is None:
                log_action(campaign_id, actor, action, detail, cur=cur)


def require_fit_check(campaign_id: UUID) -> None:
    """PRD section 6, rule 1: no card work before the fit check is recorded."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select customer_worth_cents from campaigns where id = %s", (campaign_id,)
            )
            row = cur.fetchone()
    if row is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")
    if row[0] is None:
        raise ValidationError(
            "no_fit_check",
            "the fit check is not recorded yet: what a customer is worth, and whether "
            "mail can pay, come before any card",
        )


def record_do_not_mail(campaign_id: UUID, contact_id: UUID, recorded_by: str) -> None:
    """The owner's button (PRD FR-7): a reader asked the business not to be mailed.
    Checks that the contact is this campaign's business's, marks it with the one verb
    that marks (`suppress`, permanent), and writes the record. The record names the
    contact by its id only: it is never edited, so nothing in it could be removed."""
    from service.contacts import suppress

    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select c.do_not_mail from contacts c "
                "join campaigns g on g.business_id = c.business_id "
                "where c.id = %s and g.id = %s and c.is_seed = false",
                (contact_id, campaign_id),
            )
            row = cur.fetchone()
    if row is None:
        raise ValidationError("not_your_contact", "this business holds no such contact")
    if row[0]:
        return
    suppress(contact_id, "mail", "the owner recorded a request not to be mailed")
    log_action(
        campaign_id, "owner", "do_not_mail_recorded", {"contact_id": str(contact_id)},
        actor_email=recorded_by,
    )


def record_monthly_amount(campaign_id: UUID, cards: int) -> None:
    """How many cards the owner agreed to mail each time. Written to the record before
    a list is fetched (rule 2); a cycle takes its size from the latest one."""
    if isinstance(cards, bool) or not isinstance(cards, int) or cards < 1:
        raise ValidationError(
            "bad_amount", f"the monthly amount is a positive whole number of cards, got {cards!r}"
        )
    log_action(campaign_id, "guide", "monthly_amount", {"cards": cards})


def _require_campaign(cur, campaign_id: UUID) -> None:
    cur.execute("select 1 from campaigns where id = %s", (campaign_id,))
    if cur.fetchone() is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")


def open_sitting(campaign_id: UUID) -> int:
    """The number of the next sitting: one past the last sitting that has a message.
    Nothing is written, so a sitting nobody spoke in is not used up."""
    with transaction() as conn:
        with conn.cursor() as cur:
            _require_campaign(cur, campaign_id)
            cur.execute(
                "select coalesce(max(sitting), 0) + 1 from campaign_messages "
                "where campaign_id = %s",
                (campaign_id,),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


def append_message(
    campaign_id: UUID,
    sitting: int,
    role: str,
    text: str = "",
    blocks: list[dict[str, Any]] | None = None,
    pane: dict[str, Any] | None = None,
    usage: Usage | None = None,
    model: str | None = None,
) -> int:
    """`text` is what the owner saw. `blocks` is what the model needs to continue: the
    provider's content for a guide message, our own results for a tool message.
    `usage` and `model` are what a guide message cost, in tokens."""
    if role not in _ROLES:
        raise ValidationError("bad_role", f"{role!r} is not one of {', '.join(_ROLES)}")
    with transaction() as conn:
        with conn.cursor() as cur:
            _require_campaign(cur, campaign_id)
            cur.execute(
                "insert into campaign_messages (campaign_id, sitting, role, text, blocks, pane, "
                "input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, model) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
                (
                    campaign_id, sitting, role, text,
                    None if blocks is None else Json(blocks),
                    None if pane is None else Json(pane),
                    *(
                        (None, None, None, None) if usage is None
                        else (usage.input_tokens, usage.output_tokens,
                              usage.cache_read_tokens, usage.cache_write_tokens)
                    ),
                    model,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


def add_usage_to_sitting(campaign_id: UUID, sitting: int, usage: Usage) -> None:
    """What closing a sitting cost, added to the sitting's last guide message."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id from campaign_messages where campaign_id = %s and sitting = %s "
                "and role = 'guide' and model is not null order by id desc limit 1",
                (campaign_id, sitting),
            )
            row = cur.fetchone()
    if row is not None:
        add_usage(row[0], usage)


def sitting_turns(campaign_id: UUID, sitting: int) -> list[Turn]:
    """One sitting, as the model must be sent it."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select role, text, blocks from campaign_messages "
                "where campaign_id = %s and sitting = %s order by id",
                (campaign_id, sitting),
            )
            rows = cur.fetchall()
    return [
        Turn(
            role=role,
            results=tuple(
                ToolResult(r["call_id"], r["content"], r.get("is_error", False))
                for r in blocks or []
            ),
        )
        if role == "tool"
        else Turn(role=role, text=text, blocks=blocks)
        for role, text, blocks in rows
    ]


def conversation(campaign_id: UUID) -> list[Message]:
    """Every sitting, as the owner saw it: what was said, without the tool traffic."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id, sitting, role, text, pane, created_at from campaign_messages "
                "where campaign_id = %s and role <> 'tool' order by id",
                (campaign_id,),
            )
            return [
                Message(id=r[0], sitting=r[1], role=r[2], text=r[3], pane=r[4], created_at=r[5])
                for r in cur.fetchall()
            ]


def add_usage(message_id: int, usage: Usage) -> None:
    """Add to what a guide message cost: the designer's and the page builder's tokens
    belong to the reply that called them."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaign_messages set "
                "input_tokens = coalesce(input_tokens, 0) + %s, "
                "output_tokens = coalesce(output_tokens, 0) + %s, "
                "cache_read_tokens = coalesce(cache_read_tokens, 0) + %s, "
                "cache_write_tokens = coalesce(cache_write_tokens, 0) + %s where id = %s",
                (usage.input_tokens, usage.output_tokens, usage.cache_read_tokens,
                 usage.cache_write_tokens, message_id),
            )


def set_tool_results(
    message_id: int, results: list[dict[str, Any]], pane: dict[str, Any] | None = None
) -> None:
    """Replace a tool message's results. The loop stores a tool message of
    "interrupted" results before any tool runs and replaces it when they finish, so a
    turn that dies in between still leaves a sitting the model can be sent."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaign_messages set blocks = %s, pane = %s "
                "where id = %s and role = 'tool'",
                (Json(results), None if pane is None else Json(pane), message_id),
            )
            if cur.rowcount == 0:
                raise ValidationError("no_message", f"no tool message {message_id}")


def latest_pane(campaign_id: UUID) -> dict[str, Any] | None:
    """What the pane was last told to show."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select pane from campaign_messages where campaign_id = %s "
                "and pane is not null order by id desc limit 1",
                (campaign_id,),
            )
            row = cur.fetchone()
    return row[0] if row else None


def sitting_state(campaign_id: UUID) -> tuple[int, datetime | None, int]:
    """The last sitting with a message (0 if none), when its last message was written,
    and the number up to which sittings are closed."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select c.sittings_closed, m.sitting, m.created_at from campaigns c "
                "left join lateral (select sitting, created_at from campaign_messages "
                "  where campaign_id = c.id order by id desc limit 1) m on true "
                "where c.id = %s",
                (campaign_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise ValidationError("no_campaign", f"no campaign {campaign_id}")
    return row[1] or 0, row[2], row[0]


def mark_sitting_closed(campaign_id: UUID, sitting: int) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaigns set sittings_closed = greatest(sittings_closed, %s) "
                "where id = %s",
                (sitting, campaign_id),
            )
            if cur.rowcount == 0:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")


@contextmanager
def campaign_lock(campaign_id: UUID) -> Iterator[None]:
    """One conversation turn at a time for a campaign. Held on its own connection for
    as long as the turn runs; a second taker is refused, not queued."""
    url = os.environ.get("OWNER_DATABASE_URL")
    if not url:
        raise RuntimeError("OWNER_DATABASE_URL is not set")
    with psycopg.connect(url, autocommit=True) as conn:
        row = conn.execute(
            "select pg_try_advisory_lock(hashtextextended(%s, 0))", (str(campaign_id),)
        ).fetchone()
        if row is None or not row[0]:
            raise ValidationError("busy", "the guide is still answering the last message")
        try:
            yield
        finally:
            conn.execute(
                "select pg_advisory_unlock(hashtextextended(%s, 0))", (str(campaign_id),)
            )


def record_fit_check(
    campaign_id: UUID, worth_cents: int, question: str, warning: str | None = None
) -> None:
    """The fit check's outcome, written together: what a customer is worth, the
    campaign's question, and a warning the owner chose to go past (or none)."""
    if worth_cents <= 0:
        raise ValidationError("bad_worth", "a customer's worth must be more than zero")
    if not question or not question.strip():
        raise ValidationError("empty_question", "a campaign's question cannot be empty")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaigns set customer_worth_cents = %s, question = %s, "
                "fit_warning = %s where id = %s",
                (worth_cents, question, warning or None, campaign_id),
            )
            if cur.rowcount == 0:
                raise ValidationError("no_campaign", f"no campaign {campaign_id}")
            if warning:
                log_action(
                    campaign_id, "owner", "fit_warning_passed",
                    {"warning": warning, "worth_cents": worth_cents}, cur=cur,
                )


def start_campaign(business_name: str, campaign_name: str) -> UUID:
    """A draft campaign for the business of that name, which is created if no business
    has it yet. What the chat page's "start a campaign" form does."""
    business_name = business_name.strip()
    if not business_name:
        raise ValidationError("bad_name", "the business needs a name")
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select id from businesses where lower(name) = lower(%s) "
                "order by created_at limit 1",
                (business_name,),
            )
            row = cur.fetchone()
    business_id = row[0] if row else create_business(business_name)
    return create_campaign(business_id, campaign_name.strip())
