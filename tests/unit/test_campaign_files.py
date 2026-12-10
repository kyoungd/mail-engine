"""A campaign file is replaced whole: written beside the target, then renamed over it
(implementation-plan.md 1.4). A temporary file on another filesystem cannot be renamed
into place, so "beside the target" is the behaviour pinned here."""

import os
from pathlib import Path

from service import campaigns


def test_the_temporary_file_is_beside_the_target(tmp_path, monkeypatch):
    target = tmp_path / "current-state.md"
    target.write_text("old\n")
    renames: list[tuple[Path, Path]] = []
    real_replace = os.replace

    def recording_replace(src, dst, **kwargs):
        renames.append((Path(src), Path(dst)))
        real_replace(src, dst, **kwargs)

    monkeypatch.setattr(os, "replace", recording_replace)
    campaigns.write_whole(target, "new\n")

    assert target.read_text() == "new\n"
    assert len(renames) == 1
    source, destination = renames[0]
    assert destination == target
    assert source.parent == target.parent
    assert source != target


def test_a_write_leaves_no_temporary_file_behind(tmp_path):
    folder = tmp_path / "spring-push"
    folder.mkdir()
    target = folder / "current-state.md"
    campaigns.write_whole(target, "new\n")
    assert [p.name for p in folder.iterdir()] == ["current-state.md"]
