"""The card renderer seam: one side of a card, drawn at its print size, and whether
its content runs off the card (implementation-plan.md 2.5).

The real renderer is the machine's Chrome, headless, with a throwaway profile. It is
handed only a side the card checker did not refuse, so the measuring script appended
to the temporary copy is the only script that can run. The script is never in the
creative.
"""

import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

_CHROME_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
_CSS_PIXELS_PER_INCH = 96
_TOLERANCE_PIXELS = 1
_VERDICT = re.compile(r'data-card-overflows="(true|false)"')
_MEASURE = """<script>
(function () {
  var limit = {width: %(width)d + %(tolerance)d, height: %(height)d + %(tolerance)d};
  var over = document.documentElement.scrollWidth > limit.width
    || document.documentElement.scrollHeight > limit.height;
  var all = document.body.getElementsByTagName('*');
  for (var i = 0; i < all.length && !over; i++) {
    var box = all[i].getBoundingClientRect();
    if (box.width === 0 && box.height === 0) continue;
    if (box.right > limit.width || box.bottom > limit.height || box.left < -%(tolerance)d
        || box.top < -%(tolerance)d) over = true;
  }
  document.documentElement.setAttribute('data-card-overflows', over ? 'true' : 'false');
})();
</script>"""


@dataclass(frozen=True)
class RenderResult:
    png: bytes
    overflows: bool


class CardRenderer(Protocol):
    def render(self, html: str, width_in: float, height_in: float) -> RenderResult:
        """Draw one side at `width_in` x `height_in` inches and say whether any of its
        content falls outside that area."""
        ...


def find_chrome() -> str | None:
    for name in _CHROME_NAMES:
        path = shutil.which(name)
        if path:
            return path
    return None


class ChromeRenderer:
    def __init__(self, chrome_path: str, timeout_seconds: int = 60) -> None:
        self.chrome_path = chrome_path
        self.timeout_seconds = timeout_seconds

    def render(self, html: str, width_in: float, height_in: float) -> RenderResult:
        width = round(width_in * _CSS_PIXELS_PER_INCH)
        height = round(height_in * _CSS_PIXELS_PER_INCH)
        measure = _MEASURE % {
            "width": width, "height": height, "tolerance": _TOLERANCE_PIXELS,
        }
        with tempfile.TemporaryDirectory() as work:
            page = Path(work) / "side.html"
            page.write_text(html + measure)
            shot = Path(work) / "side.png"
            base = [
                self.chrome_path,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--hide-scrollbars",
                f"--user-data-dir={Path(work) / 'profile'}",
                f"--window-size={width},{height}",
            ]
            dom = subprocess.run(
                [*base, "--dump-dom", page.as_uri()],
                capture_output=True, text=True, timeout=self.timeout_seconds, check=True,
            ).stdout
            subprocess.run(
                [*base, f"--screenshot={shot}", page.as_uri()],
                capture_output=True, timeout=self.timeout_seconds, check=True,
            )
            verdict = _VERDICT.search(dom)
            if verdict is None:
                raise RuntimeError("Chrome returned the side without a measurement")
            return RenderResult(png=shot.read_bytes(), overflows=verdict.group(1) == "true")
