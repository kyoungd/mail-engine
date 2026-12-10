"""The model tier's runner notes (implementation-plan.md 3.2): what the run cost, and
how many tests were covered against skipped."""

import pytest

_usages: list = []


@pytest.fixture()
def record_cost():
    return _usages.append


def pytest_terminal_summary(terminalreporter, config) -> None:
    if config.getoption("-m") != "model":
        return
    stats = terminalreporter.stats
    covered = len(stats.get("passed", [])) + len(stats.get("failed", []))
    skipped = stats.get("skipped", [])
    terminalreporter.write_line(f"model tier — covered: {covered} / skipped: {len(skipped)}")
    for report in skipped:
        terminalreporter.write_line(f"  skipped: {report.longrepr[2]}")
    if _usages:
        terminalreporter.write_line(
            "tokens — "
            f"input: {sum(u.input_tokens for u in _usages)}, "
            f"output: {sum(u.output_tokens for u in _usages)}, "
            f"cache read: {sum(u.cache_read_tokens for u in _usages)}, "
            f"cache write: {sum(u.cache_write_tokens for u in _usages)}"
        )
