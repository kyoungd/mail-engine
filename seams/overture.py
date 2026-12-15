"""The Overture open directory, read with the `duckdb` command-line tool
(implementation-plan.md 4.2; list-flow.md step 5).

DuckDB is a standalone tool, not a dependency. It reads the directory's public files
where they sit; no account is needed and nothing is charged.

DuckDB's SQL can read and write local files, and the criteria reach this module from a
model. So every value is checked BEFORE a query is built: a category must be one the
directory itself lists, a postcode is five digits, numbers are numbers, and a town and
a region never enter the query text at all: they are handed to the tool as
environment values and read there with getenv(). The command is an argument list;
no shell is involved.

Record shape verified against release 2026-11-18.0 on 2026-12-10: the useful
category is `taxonomy.primary` (`plumbing`, `hvac_service`), `basic_category` is
coarse (`home_service`); `operating_status` is `open`, `permanently_closed`,
`temporarily_closed`, or absent; a region is `US-CA`.
"""

import hashlib
import json
import math
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from domain.errors import ValidationError
from seams.directory import (
    CLOSED,
    OPEN,
    UNSTATED,
    Centre,
    DirectoryError,
    FetchResult,
    ListCriteria,
    PlaceRow,
    write_places,
)

SOURCE_NAME = "overture"
_FILES = "s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
_RELEASE = re.compile(r"\d{4}-\d{2}-\d{2}\.\d+")
_CATEGORY = re.compile(r"[a-z0-9_]+")
_POSTCODE = re.compile(r"\d{5}")
_PLACE_NAME = re.compile(r"[A-Za-z][A-Za-z '\-]*")
_US = "bbox.xmin between -125 and -66 and bbox.ymin between 24 and 50"
_MILES_PER_DEGREE = 69.0
_EARTH_RADIUS_MILES = 3958.8
MAX_RADIUS_MILES = 100
MAX_SAMPLE = 50
_COLUMNS = (
    'id, names."primary" as name, phones, addresses[1].freeform as street, '
    "addresses[1].locality as city, addresses[1].region as region, "
    'addresses[1].postcode as postcode, taxonomy."primary" as category, confidence, '
    'operating_status, brand.names."primary" as brand, '
    "sources[1].license as source_licence"
)
_STATUS = {"open": OPEN, "permanently_closed": CLOSED, "temporarily_closed": CLOSED, None: UNSTATED}

Runner = Callable[[list[str], dict[str, str]], str]


def _run(command: list[str], extra_env: dict[str, str]) -> str:
    done = subprocess.run(  # noqa: S603
        command, capture_output=True, text=True, check=False, env={**os.environ, **extra_env}
    )
    if done.returncode != 0:
        lines = done.stderr.strip().splitlines()
        raise DirectoryError(lines[0] if lines else "the directory query failed")
    return done.stdout


def place_row(record: dict[str, Any]) -> PlaceRow:
    """One of the directory's records in our shape. An operating status we do not
    know is an error: guessing whether a business is open is how a closed one gets
    mailed."""
    status = record.get("operating_status")
    if status not in _STATUS:
        raise DirectoryError(f"unrecognized operating status {status!r}")
    return PlaceRow(
        source_id=record["id"],
        name=record.get("name"),
        phones=tuple(record.get("phones") or ()),
        street=record.get("street"),
        city=record.get("city"),
        region=record.get("region"),
        postcode=record.get("postcode"),
        category=record.get("category"),
        confidence=record.get("confidence"),
        operating_status=_STATUS[status],
        brand=record.get("brand"),
        source_licence=record.get("source_licence"),
    )


def _number(value: Any, low: float, high: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValidationError("bad_criteria", f"{what} must be a number")
    if not low <= value <= high:
        raise ValidationError("bad_criteria", f"{what} must be between {low} and {high}")
    return float(value)


class OvertureDirectory:
    name = SOURCE_NAME
    terms = (
        "Business listings from the Overture Maps Foundation's open places data, which "
        "is published for anyone to use, in business too, under an open data licence. "
        "Each listing keeps the name and licence of where it came from. Nobody has "
        "checked the listings for us: some are out of date."
    )

    def __init__(
        self, release: str, max_rows: int = 1500, duckdb: str = "duckdb",
        runner: Runner = _run, cache_dir: str | None = None,
    ) -> None:
        if not _RELEASE.fullmatch(release):
            raise ValueError(f"a release looks like 2026-11-18.0, got {release!r}")
        self._release = release
        self.max_rows = max_rows
        self._duckdb = duckdb
        self._runner = runner
        self._categories: list[str] | None = None
        self._cache = Path(cache_dir).resolve() / release if cache_dir else None

    @classmethod
    def from_env(cls) -> "OvertureDirectory":
        release = os.environ.get("OVERTURE_RELEASE", "")
        if not release:
            raise ValueError("OVERTURE_RELEASE is not set")
        return cls(
            release,
            max_rows=int(os.environ.get("FETCH_MAX_ROWS", "1500")),
            cache_dir=os.environ.get("DIRECTORY_ROOT") or None,
        )

    def release(self) -> str:
        return self._release

    def _query(self, sql: str, output: str, env: dict[str, str] | None = None) -> str:
        return self._runner(
            [self._duckdb, "-no-agent", output, "-c", f"install httpfs; load httpfs; {sql}"],
            env or {},
        )

    @property
    def _places(self) -> str:
        return f"read_parquet('{_FILES.format(release=self._release)}', hive_partitioning=1)"

    def categories(self) -> list[str]:
        cached = self._cache / "categories.txt" if self._cache else None
        if self._categories is None and cached is not None and cached.exists():
            self._categories = cached.read_text().split()
        if self._categories is None:
            out = self._query(
                f'select distinct taxonomy."primary" from {self._places} '
                f'where {_US} and taxonomy."primary" is not null order by 1;',
                "-csv",
            )
            self._categories = [line.strip() for line in out.splitlines()[1:] if line.strip()]
            if cached is not None:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text("\n".join(self._categories) + "\n")
        return list(self._categories)

    def locate(self, town: str, region: str) -> Centre:
        for value, what in ((town, "town"), (region, "region")):
            if not isinstance(value, str) or not _PLACE_NAME.fullmatch(value) or len(value) > 60:
                raise ValidationError(
                    "bad_place", f"a {what} is letters, spaces, hyphens and apostrophes"
                )
        cached = self._cache / "places.json" if self._cache else None
        known: dict[str, list[float]] = (
            json.loads(cached.read_text()) if cached is not None and cached.exists() else {}
        )
        key = f"{town.strip().lower()}|{region.strip().lower()}"
        if key in known:
            return Centre(lat=known[key][0], lon=known[key][1])
        out = self._query(
            "select count(*), median((bbox.xmin + bbox.xmax) / 2), "
            f"median((bbox.ymin + bbox.ymax) / 2) from {self._places} where {_US} "
            "and lower(addresses[1].locality) = lower(getenv('ME_TOWN')) "
            "and addresses[1].region = 'US-' || upper(getenv('ME_REGION'));",
            "-csv",
            {"ME_TOWN": town, "ME_REGION": region},
        )
        count, lon, lat = out.splitlines()[1].split(",")
        if int(count) == 0:
            raise ValidationError("no_place", f"the directory has no places in {town}, {region}")
        centre = Centre(lat=round(float(lat), 5), lon=round(float(lon), 5))
        if cached is not None:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps({**known, key: [centre.lat, centre.lon]}))
        return centre

    def _where(self, criteria: ListCriteria, chains: bool) -> str:
        """The filter for the criteria. Every value is checked here, before any text
        is built."""
        if not criteria.categories:
            raise ValidationError("bad_category", "a list needs at least one category")
        for category in criteria.categories:
            if not isinstance(category, str) or not _CATEGORY.fullmatch(category):
                raise ValidationError("bad_category", f"{category!r} is not a category")
        for postcode in criteria.postcodes:
            if not isinstance(postcode, str) or not _POSTCODE.fullmatch(postcode):
                raise ValidationError("bad_postcode", f"{postcode!r} is not a five-digit postcode")
        if criteria.centre is None and not criteria.postcodes:
            raise ValidationError("bad_criteria", "a list needs a centre and a radius, or postcodes")
        if (criteria.centre is None) != (criteria.radius_miles is None):
            raise ValidationError("bad_criteria", "a centre and a radius go together")

        clauses: list[str] = []
        if criteria.centre is not None:
            lat = _number(criteria.centre.lat, 18, 72, "the latitude")
            lon = _number(criteria.centre.lon, -180, -60, "the longitude")
            radius = _number(criteria.radius_miles, 0.1, MAX_RADIUS_MILES, "the radius in miles")
            dlat = radius / _MILES_PER_DEGREE
            dlon = radius / (_MILES_PER_DEGREE * math.cos(math.radians(lat)))
            clauses.append(
                f"bbox.xmin between {lon - dlon:.6f} and {lon + dlon:.6f} "
                f"and bbox.ymin between {lat - dlat:.6f} and {lat + dlat:.6f}"
            )
            clauses.append(
                f"{_EARTH_RADIUS_MILES} * 2 * asin(sqrt("
                f"pow(sin(radians(bbox.ymin - {lat:.6f}) / 2), 2) + "
                f"cos(radians({lat:.6f})) * cos(radians(bbox.ymin)) * "
                f"pow(sin(radians(bbox.xmin - {lon:.6f}) / 2), 2))) <= {radius:.3f}"
            )
        else:
            clauses.append(_US)
        clauses.append("addresses[1].country = 'US'")
        if criteria.postcodes:
            listed = ", ".join(f"'{p}'" for p in sorted(criteria.postcodes))
            clauses.append(f"left(addresses[1].postcode, 5) in ({listed})")

        known = set(self.categories())
        for category in criteria.categories:
            if category not in known:
                raise ValidationError(
                    "bad_category", f"{category!r} is not one of the directory's categories"
                )
        listed = ", ".join(f"'{c}'" for c in sorted(criteria.categories))
        clauses.append(f'taxonomy."primary" in ({listed})')
        if chains:
            clauses.append('brand.names."primary" is null')
        return " and ".join(clauses)

    def _count(self, criteria: ListCriteria, chains: bool) -> int:
        out = self._query(
            f"select count(*) from {self._places} where {self._where(criteria, chains)};", "-csv"
        )
        return int(out.splitlines()[1])

    def count(self, criteria: ListCriteria) -> int:
        """How many places match. Chains are left out of this number when the criteria
        say so; a fetch still brings them, and the adapter sets them aside by name."""
        return self._count(criteria, criteria.exclude_chains)

    def sample(self, criteria: ListCriteria, n: int) -> list[PlaceRow]:
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= MAX_SAMPLE:
            raise ValidationError("bad_criteria", f"a sample is 1 to {MAX_SAMPLE} places")
        out = self._query(
            f"select {_COLUMNS} from {self._places} "
            f"where {self._where(criteria, criteria.exclude_chains)} order by id limit {n};",
            "-json",
        )
        return [place_row(record) for record in json.loads(out or "[]")]

    def fetch(self, criteria: ListCriteria, dest_dir: str) -> FetchResult:
        found = self._count(criteria, chains=False)
        if found > self.max_rows:
            raise ValidationError(
                "too_many",
                f"{found} places match and a list is at most {self.max_rows}; narrow the "
                "area or the categories",
            )
        folder = Path(dest_dir).resolve() / self._release
        name = hashlib.sha256(
            json.dumps(criteria.as_dict(), sort_keys=True).encode()
        ).hexdigest()[:16]
        raw = folder / f"{name}.raw.json"
        if "'" in str(raw):
            raise DirectoryError(f"cannot write a fetch under {folder}")
        folder.mkdir(parents=True, exist_ok=True)
        self._query(
            f"copy (select {_COLUMNS} from {self._places} "
            f"where {self._where(criteria, chains=False)} order by id) "
            f"to '{raw}' (format json, array true);",
            "-csv",
        )
        rows = [place_row(record) for record in json.loads(raw.read_text() or "[]")]
        path = folder / f"{name}.jsonl"
        write_places(path, rows)
        return FetchResult(release=self._release, rows=len(rows), path=str(path))
