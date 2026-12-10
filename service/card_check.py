"""Print rules for a card's creative, checked by reading its HTML. A problem either
refuses the card (it would not print as a trackable card) or is advice the owner may
overrule. Whether text overflows the card is not decided here: that needs a render."""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

BLEED_INCHES = {"4x6": (6.25, 4.25), "6x9": (9.25, 6.25)}
MIN_TYPE_POINTS = 12.0
_SIDES = ("front", "back")
_KNOWN_MERGE_VARIABLES = {"mailer_code"}

_MERGE_VARIABLE = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
_CODE_IN_ADDRESS = re.compile(
    r"[\w-]+(?:\.[\w-]+)+[^\s<>\"']*\{\{\s*mailer_code\s*\}\}"
)
_FONT_SIZE = re.compile(r"font-size\s*:\s*([\d.]+)\s*(pt|px)", re.IGNORECASE)
_INCHES = r"\s*:\s*([\d.]+)\s*in\b"
_CSS_URL = re.compile(r"url\(\s*['\"]?\s*(?:https?:)?//", re.IGNORECASE)
_REMOTE = re.compile(r"^\s*(?:https?:)?//", re.IGNORECASE)
_RESOURCE_ATTRIBUTE = {"script": "src", "img": "src", "link": "href"}


@dataclass(frozen=True)
class Problem:
    name: str
    side: str | None
    refuses: bool
    detail: str


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.body_style: str | None = None
        self.external: list[str] = []
        self.css: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        if tag == "body" and self.body_style is None:
            self.body_style = values.get("style", "")
        if tag == "style":
            self._in_style = True
        if "style" in values:
            self.css.append(values["style"])
        resource = values.get(_RESOURCE_ATTRIBUTE.get(tag, ""), "")
        if _REMOTE.match(resource):
            self.external.append(f"<{tag}> {resource}")

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.css.append(data)


def _dimension(style: str, name: str) -> float | None:
    match = re.search(rf"(?:^|;)\s*{name}{_INCHES}", style, re.IGNORECASE)
    return float(match.group(1)) if match else None


def _points(value: str, unit: str) -> float:
    return float(value) * (0.75 if unit.lower() == "px" else 1.0)


def _check_side(side: str, html: str, size: str | None) -> list[Problem]:
    problems: list[Problem] = []
    reader = _Reader()
    reader.feed(html)

    if size is not None:
        want = BLEED_INCHES[size]
        style = reader.body_style or ""
        have = (_dimension(style, "width"), _dimension(style, "height"))
        if have != want:
            problems.append(
                Problem(
                    "wrong_dimensions",
                    side,
                    True,
                    f"a {size} card's body must be {want[0]}in x {want[1]}in; found {have}",
                )
            )

    for variable in sorted(set(_MERGE_VARIABLE.findall(html)) - _KNOWN_MERGE_VARIABLES):
        problems.append(
            Problem(
                "unknown_merge_variable",
                side,
                True,
                f"nothing fills {{{{{variable}}}}}; only mailer_code is supplied",
            )
        )

    css = "\n".join(reader.css)
    small = sorted({_points(v, u) for v, u in _FONT_SIZE.findall(css)})
    small = [points for points in small if points < MIN_TYPE_POINTS]
    if small:
        problems.append(
            Problem(
                "type_too_small",
                side,
                False,
                f"type below {MIN_TYPE_POINTS:g}pt: {', '.join(f'{p:g}pt' for p in small)}",
            )
        )

    external = list(reader.external)
    if _CSS_URL.search(css):
        external.append("a url() in the styles")
    if external:
        problems.append(
            Problem(
                "external_resource",
                side,
                False,
                "loads from another site: " + "; ".join(external),
            )
        )
    return problems


def check_card(creative: dict[str, Any]) -> list[Problem]:
    problems: list[Problem] = []
    size = creative.get("size")
    if size not in BLEED_INCHES:
        problems.append(
            Problem(
                "unknown_size",
                None,
                True,
                f"size {size!r} is not one of {sorted(BLEED_INCHES)}",
            )
        )
        size = None

    for side in _SIDES:
        html = creative.get(side) or ""
        if not html.strip():
            problems.append(Problem("missing_side", side, True, f"the {side} is empty"))
            continue
        problems.extend(_check_side(side, html, size))

    back = creative.get("back") or ""
    if back.strip() and not _CODE_IN_ADDRESS.search(back):
        problems.append(
            Problem(
                "no_mailer_code",
                "back",
                True,
                "the back has no web address carrying {{mailer_code}}",
            )
        )
    return problems
