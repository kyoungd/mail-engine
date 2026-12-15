"""The business-directory seam (implementation-plan.md 4.2; list-flow.md steps 2-5).

Our own types. The vendor's names stop at its adapter (`seams/overture.py`); what a
fetch leaves on disk is a file of `PlaceRow`s in this module's shape, so the layers
above read a fetched file without knowing which directory it came from.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

OPEN = "open"
CLOSED = "closed"
#: The directory does not say. Not the same fact as closed.
UNSTATED = "unstated"
OPERATING_STATUSES = frozenset({OPEN, CLOSED, UNSTATED})


class DirectoryError(Exception):
    """The directory could not be read, or answered in a shape we do not know."""


@dataclass(frozen=True)
class Centre:
    lat: float
    lon: float


@dataclass(frozen=True)
class ListCriteria:
    """What a list is asked for. Either a centre and a radius, or postcodes, or both
    (the postcodes then trim the circle)."""

    categories: tuple[str, ...]
    centre: Centre | None = None
    radius_miles: float | None = None
    postcodes: tuple[str, ...] = ()
    exclude_chains: bool = True

    def as_dict(self) -> dict:
        return {
            "categories": sorted(self.categories),
            "centre": [self.centre.lat, self.centre.lon] if self.centre else None,
            "radius_miles": self.radius_miles,
            "postcodes": sorted(self.postcodes),
            "exclude_chains": self.exclude_chains,
        }

    @classmethod
    def from_dict(cls, given: dict) -> "ListCriteria":
        centre = given.get("centre")
        return cls(
            categories=tuple(given["categories"]),
            centre=Centre(centre[0], centre[1]) if centre else None,
            radius_miles=given.get("radius_miles"),
            postcodes=tuple(given.get("postcodes") or ()),
            exclude_chains=bool(given.get("exclude_chains", True)),
        )


@dataclass(frozen=True)
class PlaceRow:
    source_id: str
    name: str | None
    phones: tuple[str, ...]
    street: str | None
    city: str | None
    region: str | None
    postcode: str | None
    category: str | None
    confidence: float | None
    operating_status: str
    brand: str | None
    source_licence: str | None


@dataclass(frozen=True)
class FetchResult:
    release: str
    rows: int
    path: str


@runtime_checkable
class Directory(Protocol):
    name: str
    # The source's terms of use in one or two plain sentences, shown to the owner
    # before a list is fetched (PRD FR-3).
    terms: str

    def release(self) -> str: ...

    def categories(self) -> list[str]: ...

    def locate(self, town: str, region: str) -> Centre: ...

    def count(self, criteria: ListCriteria) -> int: ...

    def sample(self, criteria: ListCriteria, n: int) -> list[PlaceRow]: ...

    def fetch(self, criteria: ListCriteria, dest_dir: str) -> FetchResult: ...


def write_places(path: Path, rows: list[PlaceRow]) -> None:
    with open(path, "w") as handle:
        for row in rows:
            handle.write(json.dumps(asdict(row)) + "\n")


def read_places(path: str) -> list[PlaceRow]:
    rows: list[PlaceRow] = []
    with open(path) as handle:
        for line in handle:
            if line.strip():
                given = json.loads(line)
                given["phones"] = tuple(given["phones"])
                rows.append(PlaceRow(**given))
    return rows
