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
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
from psycopg import errors as pg_errors
from psycopg import sql
from psycopg.types.json import Json

from db.session import transaction
from domain.errors import ValidationError
from domain.phone import to_e164
from domain.types import Message, ToolResult, Turn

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
    assignments = sql.SQL(", ").join(
        sql.SQL("{} = %s").format(sql.Identifier(_BUSINESS_COLUMNS[field])) for field in fields
    )
    with transaction() as conn:
        with conn.cursor() as cur:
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
    with transaction() as conn:
        with conn.cursor() as cur:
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
    _set(campaign_id, "response_mode", mode)


def set_customer_worth(campaign_id: UUID, cents: int) -> None:
    if cents <= 0:
        raise ValidationError("bad_worth", "a customer's worth must be more than zero")
    _set(campaign_id, "customer_worth_cents", cents)


def activate_campaign(campaign_id: UUID) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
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
                raise ValidationError(
                    "not_ready", f"the campaign is missing: {', '.join(missing)}"
                )
            cur.execute("update campaigns set status = 'active' where id = %s", (campaign_id,))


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
) -> int:
    """`text` is what the owner saw. `blocks` is what the model needs to continue: the
    provider's content for a guide message, our own results for a tool message."""
    if role not in _ROLES:
        raise ValidationError("bad_role", f"{role!r} is not one of {', '.join(_ROLES)}")
    with transaction() as conn:
        with conn.cursor() as cur:
            _require_campaign(cur, campaign_id)
            cur.execute(
                "insert into campaign_messages (campaign_id, sitting, role, text, blocks, pane) "
                "values (%s, %s, %s, %s, %s, %s) returning id",
                (
                    campaign_id, sitting, role, text,
                    None if blocks is None else Json(blocks),
                    None if pane is None else Json(pane),
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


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
