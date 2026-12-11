"""The dependency rule (direct-mail-ai-code-layout.md; correction C13), read from the
source: the layers below `guide` never import `guide`, `web` or `jobs`, and a vendor
adapter is constructed only in `web/` and `jobs/`."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LOWER = ("service", "derivation", "resolution", "domain")
UPPER = {"guide", "web", "jobs"}
ADAPTERS = {
    "LobPrintApi", "AnthropicModel", "ChromeRenderer", "LobAddressVerifier", "SmtpMailer",
}
NO_ADAPTERS = (*LOWER, "guide")


def _modules(*packages: str) -> list[Path]:
    return sorted(p for package in packages for p in (ROOT / package).rglob("*.py"))


def _imported(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_the_lower_layers_are_all_here():
    assert all((ROOT / package).is_dir() for package in LOWER)
    assert (ROOT / "guide").is_dir()


@pytest.mark.parametrize("module", _modules(*LOWER), ids=lambda p: str(p.relative_to(ROOT)))
def test_a_lower_layer_does_not_import_guide_web_or_jobs(module: Path):
    assert not _imported(ast.parse(module.read_text())) & UPPER


@pytest.mark.parametrize("module", _modules(*NO_ADAPTERS), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_adapter_is_constructed_below_web_and_jobs(module: Path):
    constructed = {
        node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        for node in ast.walk(ast.parse(module.read_text()))
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
    }
    assert not constructed & ADAPTERS
