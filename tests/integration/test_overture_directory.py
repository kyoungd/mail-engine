"""The real open directory, read-only (implementation-plan.md 4.2). Skipped when the
`duckdb` tool is missing or the directory cannot be reached; a reachable directory
that answers in another shape FAILS. Asserts the contract, never specific businesses:
the directory's contents change with every release."""

import os
import shutil

import pytest

from seams.directory import OPERATING_STATUSES, DirectoryError, ListCriteria
from seams.overture import OvertureDirectory

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def directory(request: pytest.FixtureRequest) -> OvertureDirectory:
    def skip(reason: str) -> None:
        if request.config.getoption("--integration-strict"):
            pytest.fail(f"--integration-strict: would have skipped — {reason}", pytrace=False)
        pytest.skip(reason)

    release = os.environ.get("OVERTURE_RELEASE", "")
    if not release:
        skip("OVERTURE_RELEASE not set in .env — name a release to cover the directory seam")
    if shutil.which("duckdb") is None:
        skip("the duckdb command-line tool is not on PATH")
    found = OvertureDirectory(release)
    try:
        found.count(ListCriteria(("plumbing",), postcodes=("00000",)))
    except DirectoryError as error:
        skip(f"the directory could not be reached: {error}")
    return found


def test_a_small_real_area_counts_and_samples_cleanly(directory: OvertureDirectory):
    centre = directory.locate("Burbank", "CA")
    assert 34.0 < centre.lat < 34.4 and -118.6 < centre.lon < -118.1
    criteria = ListCriteria(("plumbing",), centre, 3)
    assert "plumbing" in directory.categories()
    assert directory.count(criteria) > 0
    rows = directory.sample(criteria, 5)
    assert rows
    for row in rows:
        assert row.source_id and row.category == "plumbing"
        assert row.operating_status in OPERATING_STATUSES
        assert row.region == "US-CA"
