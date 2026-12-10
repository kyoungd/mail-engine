"""The card renderer seam (implementation-plan.md 2.5). The fake is pinned always.
The real one needs Chrome on this machine: absent, the tests skip and say so; present,
they pin hard — the pattern of test_dnc_file_registry.py."""

import json
from pathlib import Path

import pytest

from seams.card_renderer import ChromeRenderer, RenderResult, find_chrome
from seams.fakes import FakeRenderer

CREATIVE_DIR = Path(__file__).resolve().parents[2] / "creative"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _side(inner: str) -> str:
    return (
        "<html><body style='margin:0;width:9.25in;height:6.25in;box-sizing:border-box;"
        f"padding:0.6in;font-family:Helvetica,Arial,sans-serif;font-size:18pt'>{inner}"
        "</body></html>"
    )


def test_the_fake_returns_what_it_is_told_and_records_the_call():
    told = RenderResult(png=b"png", overflows=True)
    fake = FakeRenderer({"<p>a</p>": told})
    assert fake.render("<p>a</p>", 9.25, 6.25) == told
    assert fake.calls == [("<p>a</p>", 9.25, 6.25)]


def test_the_fake_says_a_side_it_was_not_told_about_fits():
    assert FakeRenderer({}).render("<p>b</p>", 9.25, 6.25).overflows is False


@pytest.fixture(scope="module")
def chrome() -> ChromeRenderer:
    path = find_chrome()
    if path is None:
        pytest.skip("no Chrome or Chromium on this machine: the real renderer is not pinned")
    return ChromeRenderer(path)


def test_chrome_renders_a_side_that_fits(chrome):
    result = chrome.render(_side("<h1>A leak will not wait.</h1>"), 9.25, 6.25)
    assert result.png.startswith(PNG_MAGIC)
    assert result.overflows is False


def test_chrome_sees_text_that_is_far_too_long(chrome):
    result = chrome.render(_side("<p>A leak will not wait. </p>" * 400), 9.25, 6.25)
    assert result.overflows is True


def test_chrome_sees_text_that_runs_off_the_side(chrome):
    result = chrome.render(
        _side("<p style='white-space:nowrap'>" + "A leak will not wait. " * 40 + "</p>"),
        9.25, 6.25,
    )
    assert result.overflows is True


def test_the_measuring_script_is_not_left_in_the_side(chrome):
    html = _side("<h1>A leak will not wait.</h1>")
    chrome.render(html, 9.25, 6.25)
    assert "<script" not in html


@pytest.mark.parametrize(
    "folder",
    sorted(p.parent for p in (CREATIVE_DIR / "starting").glob("*/variant.json")),
    ids=lambda p: p.name,
)
@pytest.mark.parametrize("side", ["front", "back"])
def test_a_starting_layout_does_not_overflow(chrome, folder: Path, side: str):
    assert json.loads((folder / "variant.json").read_text())["size"] == "6x9"
    html = (folder / f"{side}.html").read_text()
    assert chrome.render(html, 9.25, 6.25).overflows is False
