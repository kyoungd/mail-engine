"""In-memory seam implementations for testing the jobs and execute_wave without any
vendor. They model the two properties the real clients must have: submit is idempotent
on the mailer code (the vendor idempotency key), and a feed can fail.
"""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from domain.enums import EventSource
from domain.errors import ValidationError
from domain.types import Event, TextDelta, ToolCall, ToolSpec, Turn, TurnEnd, Usage
from config.params import piece_cost_cents
from seams.address_verifier import AddressVerificationError, VerificationResult
from seams.card_renderer import RenderResult
from seams.directory import Centre, FetchResult, ListCriteria, PlaceRow, write_places
from seams.print_api import ProofResult, SubmissionResult
from seams.snapshot_inbox import InboxObject
from seams.token_registry import TokenRegistryError

_WEBHOOK_STATUS_TO_TYPE = {
    "delivered": "piece.delivered",
    "returned": "piece.returned",
}


class FakePrintApi:
    """Idempotent on mailer_code (a re-submit returns the cached result, never a second
    print). `fail_after` raises once this many distinct pieces have printed — a clean
    way to simulate a crash mid-drop and prove resumability."""

    def __init__(self, fail_after: int | None = None, cost_cents: int | None = None) -> None:
        self.fail_after = fail_after
        self.cost_cents = piece_cost_cents() if cost_cents is None else cost_cents
        self.printed: dict[str, SubmissionResult] = {}
        self.creatives: dict[str, dict[str, Any]] = {}
        self.submit_calls = 0
        self.proof_calls = 0

    def submit_piece(
        self, mailer_code: str, creative: dict[str, Any], recipient=None
    ) -> SubmissionResult:
        if mailer_code in self.printed:
            return self.printed[mailer_code]
        if self.fail_after is not None and len(self.printed) >= self.fail_after:
            raise RuntimeError("print api down")
        self.submit_calls += 1
        result = SubmissionResult(external_id=f"lob_{mailer_code}", cost_cents=self.cost_cents)
        self.printed[mailer_code] = result
        self.creatives[mailer_code] = creative
        return result

    def render_proof(self, creative: dict[str, Any]) -> ProofResult:
        """Deterministic fake proof: the url encodes a checksum of the creative, so a
        test can tell two variants' proofs apart without a vendor."""
        checksum = hashlib.sha256(json.dumps(creative, sort_keys=True).encode()).hexdigest()[:12]
        self.proof_calls += 1
        return ProofResult(pdf_url=f"https://lob.test/proof/{checksum}.pdf")

    def parse_webhook(self, raw: bytes, headers: dict[str, str]) -> Event | None:
        data = json.loads(raw)
        event_type = _WEBHOOK_STATUS_TO_TYPE.get(data["status"])
        if event_type is None:
            return None
        at = datetime.now(UTC)
        return Event(
            id=0,
            source=EventSource.LOB,
            type=event_type,
            occurred_at=at,
            ingested_at=at,
            external_id=data.get("id"),
            payload={"mailer_code": data["mailer_code"]},
        )


@dataclass
class FakeReply:
    text: str
    calls: list[ToolCall] = field(default_factory=list)
    fails: Exception | None = None
    usage: Usage = Usage()


class FakeModel:
    """Follows a script: one FakeReply per call to run_turn, in order. Records what it
    was sent. Fails loudly when the script runs out, so a test that makes one more
    model call than it meant to cannot pass by accident."""

    name = "fake-model"

    def __init__(self, script: list[FakeReply]) -> None:
        self.script = list(script)
        self.sent: list[tuple[str, list[Turn], list[ToolSpec]]] = []

    def run_turn(
        self, system: str, turns: list[Turn], tools: list[ToolSpec]
    ) -> Iterator[TextDelta | ToolCall | TurnEnd]:
        assert len(self.sent) < len(self.script), "the FakeModel's script ran out"
        reply = self.script[len(self.sent)]
        self.sent.append((system, list(turns), list(tools)))
        if reply.text:
            yield TextDelta(reply.text)
        if reply.fails is not None:
            raise reply.fails
        yield from reply.calls
        yield TurnEnd(
            stop="tool" if reply.calls else "end",
            blocks=[
                {"type": "text", "text": reply.text, "fake_reply": len(self.sent)},
                *(
                    {"type": "tool_use", "id": call.id, "name": call.name, "input": call.input}
                    for call in reply.calls
                ),
            ],
            usage=reply.usage,
        )


class FakeRenderer:
    """Returns what it is told for a side's HTML; a side it was not told about fits."""

    def __init__(self, results: dict[str, RenderResult]) -> None:
        self.results = results
        self.calls: list[tuple[str, float, float]] = []

    def render(self, html: str, width_in: float, height_in: float) -> RenderResult:
        self.calls.append((html, width_in, height_in))
        return self.results.get(html, RenderResult(png=b"", overflows=False))


@dataclass
class FakeResponseFeed:
    source: str
    events: list[Event] = field(default_factory=list)
    fail: bool = False

    def pull_events(self, since: datetime) -> Iterator[Event]:
        if self.fail:
            raise RuntimeError(f"{self.source} feed down")
        for event in self.events:
            if event.occurred_at >= since:
                yield event


@dataclass
class FakeMailer:
    """Records what it was asked to send. `fail=True` refuses every send."""

    fail: bool = False
    sent: list[tuple[str, str, str]] = field(default_factory=list)

    def send(self, to: str, subject: str, body: str) -> None:
        if self.fail:
            raise OSError("the mail server refused the message")
        self.sent.append((to, subject, body))


@dataclass
class FakeSender:
    sent: list[tuple[str, str]] = field(default_factory=list)

    def send(self, founder: str, message: str) -> None:
        self.sent.append((founder, message))


class FakeVerifier:
    """Programmable `AddressVerifier` (design §5). Defaults to the happy path —
    deliverable, with standardized components and a delivery point.

    The four cases the job must handle, all reachable from the constructor:
      deliverable-with-components  FakeVerifier()
      no delivery point            FakeVerifier(delivery_point="")
      undeliverable                FakeVerifier(deliverability="undeliverable")
      vendor error                 FakeVerifier(fail=True)

    The last one is the point of the whole seam: a verdict is a result the caller
    stamps and never re-requests, while an error must leave the row unstamped for the
    next run to retry. A fake that could only produce verdicts would let a job that
    conflates them pass its tests.
    """

    def __init__(
        self,
        *,
        deliverability: str = "deliverable",
        delivery_point: str = "01234567890",
        components: bool = True,
        fail: bool = False,
    ) -> None:
        self.deliverability = deliverability
        self.delivery_point = delivery_point
        self.components = components
        self.fail = fail
        self.calls: list[dict[str, str]] = []

    def verify(self, address: dict[str, str]) -> VerificationResult:
        self.calls.append(dict(address))
        if self.fail:
            raise AddressVerificationError("fake vendor error")
        if not self.components:
            return VerificationResult(
                deliverability=self.deliverability,
                delivery_point=self.delivery_point,
            )
        return VerificationResult(
            deliverability=self.deliverability,
            delivery_point=self.delivery_point,
            std_addr_line1=(address.get("addr_line1") or "").upper(),
            std_addr_line2=(address.get("addr_line2") or "").upper(),
            std_addr_city=(address.get("addr_city") or "").upper(),
            std_addr_state=(address.get("addr_state") or "").upper(),
            std_addr_zip=f"{(address.get('addr_zip') or '').strip()[:5]}-1234",
        )


class FakeDncRegistry:
    """Programmable `DncRegistry` (design §6/S-9). One version, per-area-code sets
    of 10-digit national numbers. Delisting between runs is modeled by a second
    instance with a newer version and the number absent — exactly how the real
    registry presents it (full-list diff)."""

    def __init__(self, *, version: str, numbers: dict[str, set[str]]) -> None:
        self._version = version
        self._numbers = {code: frozenset(nums) for code, nums in numbers.items()}
        self.calls: list[str] = []

    def version(self) -> str:
        return self._version

    def listed(self, area_code: str, candidates: frozenset[str]) -> frozenset[str]:
        self.calls.append(area_code)
        return candidates & self._numbers.get(area_code, frozenset())


class FakeCloseFeed:
    """Programmable `CloseFeed` (nmc-close-feed-contract.md). Yields the closes it
    was given, filtered by the watermark the consumer passes — re-serving on
    overlap exactly as the real feed does (§4: re-serving is expected and safe)."""

    def __init__(self, closes: list) -> None:
        self._closes = closes
        self.pulls: list[datetime] = []

    def closes(self, since: datetime):
        self.pulls.append(since)
        for close in sorted(self._closes, key=lambda c: (c.recorded_at, c.id)):
            if close.recorded_at > since:
                yield close


class FakeDemosClient:
    """Programmable `DemosClient` (Stage C2). `fail=True` models an unreachable
    booking-system — the composer must OMIT the section, never placeholder it."""

    def __init__(self, *, partners: list | None = None, fail: bool = False) -> None:
        self._partners = partners or []
        self.fail = fail
        self.windows: list[tuple[datetime, datetime]] = []

    def summary(self, from_: datetime, to: datetime) -> list:
        if self.fail:
            raise OSError("booking-system unreachable")
        self.windows.append((from_, to))
        return list(self._partners)


class FakeSnapshotInbox:
    """Uploads held in memory. `add` is what a partner's client + the Worker would
    have done; `fetch` writes the bytes wherever the job asks, so the job's file
    handling is exercised for real."""

    def __init__(self) -> None:
        self.objects: list[InboxObject] = []
        self.bodies: dict[str, bytes] = {}

    def add(
        self,
        *,
        key: str,
        partner_id: UUID,
        body: bytes,
        uploaded_at: datetime,
        claimed_fetched_at: datetime | None = None,
    ) -> None:
        self.objects.append(
            InboxObject(
                key=key,
                partner_id=partner_id,
                uploaded_at=uploaded_at,
                claimed_fetched_at=claimed_fetched_at,
                size=len(body),
            )
        )
        self.bodies[key] = body

    def pending(self) -> list[InboxObject]:
        return list(self.objects)

    def fetch(self, key: str, dest: Path) -> Path:
        dest.write_bytes(self.bodies[key])
        return dest


class FakeTokenRegistry:
    """Records what reached the edge, in order — the ordering between the edge and
    the database is the property worth pinning, not just the calls themselves."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[tuple[str, str]] = []
        self.published: list[tuple[str, UUID]] = []
        self.revoked: list[str] = []

    def publish(self, token_hash: str, partner_id: UUID) -> None:
        self.calls.append(("publish", token_hash))
        if self.fail:
            raise TokenRegistryError("fake registry unreachable")
        self.published.append((token_hash, partner_id))

    def revoke(self, token_hash: str) -> None:
        self.calls.append(("revoke", token_hash))
        if self.fail:
            raise TokenRegistryError("fake registry unreachable")
        self.revoked.append(token_hash)


class FakeDirectory:
    """A `Directory` over places it is given. It filters by category and, for a
    count or a sample, leaves chains out when the criteria say so; like the real one,
    a fetch brings every match and leaves setting aside to the adapter."""

    name = "overture"
    terms = "Made-up listings for a test, free to use. Nobody has checked them."

    def __init__(
        self, places: list[PlaceRow], release: str = "2026-01-01.0",
        max_rows: int = 1500,
    ) -> None:
        self.places = places
        self._release = release
        self.max_rows = max_rows
        self.fetches: list[ListCriteria] = []

    def release(self) -> str:
        return self._release

    def categories(self) -> list[str]:
        return sorted({place.category for place in self.places if place.category})

    def locate(self, town: str, region: str) -> Centre:
        if not any((place.city or "").lower() == town.lower() for place in self.places):
            raise ValidationError("no_place", f"the directory has no places in {town}, {region}")
        return Centre(lat=34.18, lon=-118.33)

    def _matching(self, criteria: ListCriteria, chains: bool) -> list[PlaceRow]:
        for category in criteria.categories:
            if category not in self.categories():
                raise ValidationError(
                    "bad_category", f"{category!r} is not one of the directory's categories"
                )
        return [
            place for place in self.places
            if place.category in criteria.categories and not (chains and place.brand)
        ]

    def count(self, criteria: ListCriteria) -> int:
        return len(self._matching(criteria, criteria.exclude_chains))

    def sample(self, criteria: ListCriteria, n: int) -> list[PlaceRow]:
        return self._matching(criteria, criteria.exclude_chains)[:n]

    def fetch(self, criteria: ListCriteria, dest_dir: str) -> FetchResult:
        rows = self._matching(criteria, chains=False)
        if len(rows) > self.max_rows:
            raise ValidationError("too_many", f"{len(rows)} places match")
        self.fetches.append(criteria)
        folder = Path(dest_dir) / self._release
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"fetch-{len(self.fetches)}.jsonl"
        write_places(path, rows)
        return FetchResult(release=self._release, rows=len(rows), path=str(path))
