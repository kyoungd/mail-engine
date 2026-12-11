"""Phase 0 gate: the Python enums and the DDL enum types cannot drift. This
parses `create type ... as enum (...)` out of migration 0001, adds every
`alter type ... add value` from every migration (implementation-plan.md 5.2), and
asserts each label set exactly equals the corresponding StrEnum's values."""

import re
from pathlib import Path

import pytest

from domain.enums import DDL_ENUM_TYPES

MIGRATIONS = Path(__file__).resolve().parent.parent.parent / "db" / "migrations"
MIGRATION_0001 = MIGRATIONS / "0001.create-schema.sql"

_ENUM_BLOCK = re.compile(
    r"create\s+type\s+(\w+)\s+as\s+enum\s*\((.*?)\)", re.IGNORECASE | re.DOTALL
)
_LABEL = re.compile(r"'([^']*)'")
_ADDED_VALUE = re.compile(
    r"alter\s+type\s+(\w+)\s+add\s+value\s+(?:if\s+not\s+exists\s+)?'([^']*)'",
    re.IGNORECASE,
)


def _labels(migrations: dict[str, str]) -> dict[str, set[str]]:
    labels = {
        name: set(_LABEL.findall(body))
        for name, body in _ENUM_BLOCK.findall(migrations[MIGRATION_0001.name])
    }
    for name in sorted(migrations):
        for type_name, value in _ADDED_VALUE.findall(migrations[name]):
            labels[type_name].add(value)
    return labels


def _ddl_enum_labels() -> dict[str, set[str]]:
    return _labels({path.name: path.read_text() for path in MIGRATIONS.glob("*.sql")})


def test_ddl_and_code_declare_the_same_enum_types():
    assert set(_ddl_enum_labels()) == set(DDL_ENUM_TYPES)


@pytest.mark.parametrize("type_name", list(DDL_ENUM_TYPES))
def test_enum_labels_match_ddl(type_name):
    ddl_labels = _ddl_enum_labels()[type_name]
    code_labels = {member.value for member in DDL_ENUM_TYPES[type_name]}
    assert code_labels == ddl_labels


def test_a_value_added_by_a_later_migration_is_read():
    first = MIGRATION_0001.read_text()
    labels = _labels({MIGRATION_0001.name: first, "9999.x.sql": "alter type event_source add value 'carrier';"})
    assert "carrier" in labels["event_source"]
    assert labels["event_source"] != {member.value for member in DDL_ENUM_TYPES["event_source"]}
