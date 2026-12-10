"""`make <target> DB=<name>` repoints both database addresses; without DB nothing
changes. The recipe's own shell prefix is run against a made-up .env, with the real
command replaced by an echo."""

import subprocess
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
ENV = (
    "OWNER_DATABASE_URL=postgresql://o:pw@db.example:5432/from_env\n"
    "READONLY_DATABASE_URL=postgresql://r:pw@db.example:5432/from_env\n"
)
TARGETS = ["migrate", "run", "console", "seed-contacts"]


def _addresses(tmp_path: Path, target: str, *make_args: str) -> list[str]:
    recipe = subprocess.run(
        ["make", "-n", "-C", str(PROJECT_ROOT), target, *make_args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    recipe = "".join(
        line for line in recipe.splitlines(keepends=True) if not line.startswith("make")
    ).replace("\\\n", " ")
    cut = min(i for i in (recipe.find("uv run"), recipe.find("PYTHONPATH=")) if i >= 0)
    script = recipe[:cut] + 'echo "$OWNER_DATABASE_URL $READONLY_DATABASE_URL"'
    (tmp_path / ".env").write_text(ENV)
    out = subprocess.run(
        ["bash", "-c", script], cwd=tmp_path, capture_output=True, text=True, check=True
    ).stdout
    return out.split()


@pytest.mark.parametrize("target", TARGETS)
def test_without_db_the_env_addresses_are_used(tmp_path, target):
    assert _addresses(tmp_path, target) == [
        "postgresql://o:pw@db.example:5432/from_env",
        "postgresql://r:pw@db.example:5432/from_env",
    ]


@pytest.mark.parametrize("target", TARGETS)
def test_db_replaces_the_database_name_in_both(tmp_path, target):
    assert _addresses(tmp_path, target, "DB=mailengine_chatbox_dev") == [
        "postgresql://o:pw@db.example:5432/mailengine_chatbox_dev",
        "postgresql://r:pw@db.example:5432/mailengine_chatbox_dev",
    ]
