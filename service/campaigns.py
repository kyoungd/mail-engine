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
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg import errors as pg_errors
from psycopg import sql

from db.session import transaction
from domain.errors import ValidationError
from domain.phone import to_e164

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
