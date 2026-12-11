"""The open directory's intake adapter: fetched places → canonical intake rows (the
shape `service.contacts.load_list` ingests), and the rows set aside, each with one
reason (list-flow.md steps 6 and 8; implementation-plan.md 4.5).

A record moves forward or is set aside; none is dropped. The phone is judged by the
loader's own normalizer, so the adapter and the loader cannot disagree about what a
phone is. The first phone is the identity. The address is carried as given.
"""

import re

from domain.phone import to_e164
from seams.directory import CLOSED, PlaceRow

LIST_KEY_PREFIX = "overture-"
REASONS = ("closed", "no_phone", "no_address", "malformed", "doubtful", "chain", "duplicate")
_POSTCODE = re.compile(r"\d{5}(-\d{4})?")
_REGION = re.compile(r"US-([A-Z]{2})")


def convert(
    rows: list[PlaceRow], threshold: float, exclude_chains: bool
) -> tuple[list[dict[str, str]], list[tuple[PlaceRow, str]]]:
    accepted: list[dict[str, str]] = []
    set_aside: list[tuple[PlaceRow, str]] = []
    seen: set[str] = set()
    for row in rows:
        reason, phone = _judge(row, threshold, exclude_chains, seen)
        if reason is not None:
            set_aside.append((row, reason))
            continue
        assert phone is not None
        seen.add(phone)
        region = _REGION.fullmatch(row.region or "")
        assert region is not None
        accepted.append(
            {
                "list_key": f"{LIST_KEY_PREFIX}{row.source_id}",
                "business_name": row.name or "",
                "contact_name": "",
                "trade": "",
                "trades": "",
                "license_class": "",
                "phone": phone,
                "email": "",
                "addr_line1": (row.street or "").strip(),
                "addr_line2": "",
                "addr_city": (row.city or "").strip(),
                "addr_state": region.group(1),
                "addr_zip": (row.postcode or "").strip(),
                "segment": row.category or "uncategorized",
                "do_not_mail": "",
            }
        )
    return accepted, set_aside


def _judge(
    row: PlaceRow, threshold: float, exclude_chains: bool, seen: set[str]
) -> tuple[str | None, str | None]:
    if row.operating_status == CLOSED:
        return "closed", None
    if not row.phones:
        return "no_phone", None
    if not all((value or "").strip() for value in (row.street, row.city, row.postcode)):
        return "no_address", None
    phone = to_e164(row.phones[0])
    if (
        phone is None
        or not _POSTCODE.fullmatch((row.postcode or "").strip())
        or not _REGION.fullmatch(row.region or "")
    ):
        return "malformed", None
    if row.confidence is None or row.confidence < threshold:
        return "doubtful", None
    if exclude_chains and row.brand:
        return "chain", None
    if phone in seen:
        return "duplicate", None
    return None, phone
