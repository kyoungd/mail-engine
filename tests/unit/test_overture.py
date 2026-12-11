"""The directory seam's Overture adapter (implementation-plan.md 4.2), with the
`duckdb` command replaced by a recorder: what query is built, what is refused before
any command runs, and how a record in the real shape maps."""

import json
import re

import pytest

from domain.errors import ValidationError
from seams.directory import CLOSED, OPEN, UNSTATED, Centre, DirectoryError, ListCriteria, read_places
from seams.overture import OvertureDirectory, place_row

RAW = {
    "id": "a82ff2f8-0000-4000-8000-46ab5aa2f370",
    "name": "Made Up Plumbing",
    "phones": ["+18185550142"],
    "street": "123 Example St",
    "city": "Burbank",
    "region": "US-CA",
    "postcode": "91505",
    "category": "plumbing",
    "confidence": 0.77,
    "operating_status": None,
    "brand": None,
    "source_licence": "Apache-2.0",
}
BURBANK = Centre(lat=34.179, lon=-118.325)


def _directory(count: int = 42, max_rows: int = 1500, **kwargs):
    calls: list[tuple[list[str], dict[str, str]]] = []

    def runner(command: list[str], env: dict[str, str]) -> str:
        calls.append((command, env))
        sql = command[-1]
        if "select distinct" in sql:
            return 'primary\nhvac_service\nplumbing\n'
        if "median(" in sql:
            return "c,lon,lat\n12,-118.3251571,34.1789970\n"
        if "copy (" in sql:
            found = re.search(r"to '([^']+)'", sql)
            assert found is not None
            with open(found.group(1), "w") as handle:
                json.dump([RAW, {**RAW, "id": "b", "operating_status": "permanently_closed"}], handle)
            return ""
        if "select count(*)" in sql:
            return f"count_star()\n{count}\n"
        return json.dumps([RAW])

    return OvertureDirectory("2026-11-18.0", max_rows=max_rows, runner=runner, **kwargs), calls


def test_the_command_is_an_argument_list_for_the_duckdb_tool():
    directory, calls = _directory()
    directory.count(ListCriteria(("plumbing",), BURBANK, 5))
    command, _ = calls[-1]
    assert command[:2] == ["duckdb", "-no-agent"]
    assert command[-2] == "-c"
    assert "release/2026-11-18.0/theme=places/type=place" in command[-1]


def test_a_radius_becomes_a_box_and_a_distance():
    directory, calls = _directory()
    assert directory.count(ListCriteria(("plumbing",), BURBANK, 5)) == 42
    sql = calls[-1][0][-1]
    assert "bbox.xmin between -118.412" in sql
    assert "bbox.ymin between 34.106" in sql
    assert "<= 5.000" in sql
    assert "taxonomy.\"primary\" in ('plumbing')" in sql


def test_postcodes_are_matched_on_their_first_five_digits():
    directory, calls = _directory()
    directory.count(ListCriteria(("plumbing",), postcodes=("91506", "91505")))
    sql = calls[-1][0][-1]
    assert "left(addresses[1].postcode, 5) in ('91505', '91506')" in sql
    assert "bbox.xmin between -125 and -66" in sql


def test_several_categories_are_one_clause():
    directory, calls = _directory()
    directory.count(ListCriteria(("plumbing", "hvac_service"), BURBANK, 5))
    assert "in ('hvac_service', 'plumbing')" in calls[-1][0][-1]


def test_a_count_leaves_chains_out_only_when_asked():
    directory, calls = _directory()
    directory.count(ListCriteria(("plumbing",), BURBANK, 5, exclude_chains=True))
    assert 'brand.names."primary" is null' in calls[-1][0][-1]
    directory.count(ListCriteria(("plumbing",), BURBANK, 5, exclude_chains=False))
    assert "brand" not in calls[-1][0][-1]


def test_a_town_is_handed_over_as_a_value_and_never_enters_the_query():
    directory, calls = _directory()
    assert directory.locate("Burbank", "CA") == Centre(lat=34.179, lon=-118.32516)
    command, env = calls[-1]
    assert env == {"ME_TOWN": "Burbank", "ME_REGION": "CA"}
    assert "Burbank" not in command[-1]
    assert "getenv('ME_TOWN')" in command[-1]


def test_a_town_the_directory_does_not_have_is_refused():
    calls = []

    def runner(command, env):
        calls.append(command)
        return "c,lon,lat\n0,,\n"

    with pytest.raises(ValidationError) as refused:
        OvertureDirectory("2026-11-18.0", runner=runner).locate("Nowhere", "CA")
    assert refused.value.code == "no_place"


def test_a_record_in_the_real_shape_maps_to_a_place():
    row = place_row(RAW)
    assert row.source_id == RAW["id"]
    assert row.phones == ("+18185550142",)
    assert (row.street, row.city, row.region, row.postcode) == (
        "123 Example St", "Burbank", "US-CA", "91505",
    )
    assert row.category == "plumbing"
    assert row.confidence == 0.77
    assert row.operating_status == UNSTATED
    assert row.source_licence == "Apache-2.0"


@pytest.mark.parametrize(
    "theirs, ours",
    [("open", OPEN), ("permanently_closed", CLOSED), ("temporarily_closed", CLOSED), (None, UNSTATED)],
)
def test_each_operating_status_we_know(theirs, ours):
    assert place_row({**RAW, "operating_status": theirs}).operating_status == ours


def test_an_unknown_operating_status_is_an_error():
    with pytest.raises(DirectoryError, match="operating status"):
        place_row({**RAW, "operating_status": "seasonal"})


@pytest.mark.parametrize(
    "criteria",
    [
        ListCriteria(("plumb'ing",), BURBANK, 5),
        ListCriteria(("plumbing' or 1=1 --",), BURBANK, 5),
        ListCriteria(("../../etc/passwd",), BURBANK, 5),
        ListCriteria((), BURBANK, 5),
        ListCriteria(("plumbing",), postcodes=("91505'; copy x to '/tmp/x",)),
        ListCriteria(("plumbing",), postcodes=("/etc/passwd",)),
        ListCriteria(("plumbing",), postcodes=("9150",)),
        ListCriteria(("plumbing",)),
        ListCriteria(("plumbing",), BURBANK, None),
        ListCriteria(("plumbing",), BURBANK, 5000),
        ListCriteria(("plumbing",), BURBANK, float("nan")),
        ListCriteria(("plumbing",), Centre(lat="34; drop", lon=-118.3), 5),  # type: ignore[arg-type]
        ListCriteria(("plumbing",), Centre(lat=True, lon=-118.3), 5),
    ],
)
def test_bad_criteria_are_refused_before_any_command_runs(criteria):
    for act in ("count", "sample", "fetch"):
        directory, calls = _directory()
        with pytest.raises(ValidationError):
            if act == "count":
                directory.count(criteria)
            elif act == "sample":
                directory.sample(criteria, 5)
            else:
                directory.fetch(criteria, "/tmp/never-written")
        assert calls == []


@pytest.mark.parametrize(
    "town, region",
    [("Burbank; drop table x", "CA"), ("Burbank", "CA' or '1'='1"), ("../etc", "CA"),
     ("Burbank", "/tmp"), ("", "CA"), ("Burbank", "")],
)
def test_a_bad_town_or_region_is_refused_before_any_command_runs(town, region):
    directory, calls = _directory()
    with pytest.raises(ValidationError) as refused:
        directory.locate(town, region)
    assert refused.value.code == "bad_place"
    assert calls == []


def test_a_category_the_directory_does_not_list_is_refused():
    directory, calls = _directory()
    with pytest.raises(ValidationError) as refused:
        directory.count(ListCriteria(("dog_walker",), BURBANK, 5))
    assert refused.value.code == "bad_category"
    assert all("select count(*)" not in command[-1] for command, _ in calls)


def test_a_sample_size_must_be_a_small_number():
    directory, calls = _directory()
    for n in (0, 51, "5; drop", True):
        with pytest.raises(ValidationError):
            directory.sample(ListCriteria(("plumbing",), BURBANK, 5), n)  # type: ignore[arg-type]
    assert directory.sample(ListCriteria(("plumbing",), BURBANK, 5), 5) == [place_row(RAW)]
    assert "limit 5" in calls[-1][0][-1]


def test_a_fetch_over_the_cap_is_refused_and_nothing_is_written(tmp_path):
    directory, calls = _directory(count=1501)
    with pytest.raises(ValidationError) as refused:
        directory.fetch(ListCriteria(("plumbing",), BURBANK, 5), str(tmp_path / "d"))
    assert refused.value.code == "too_many"
    assert all("copy (" not in command[-1] for command, _ in calls)
    assert not (tmp_path / "d").exists()


def test_the_cap_counts_chains_too_because_a_fetch_brings_them(tmp_path):
    directory, calls = _directory()
    directory.fetch(ListCriteria(("plumbing",), BURBANK, 5, exclude_chains=True), str(tmp_path))
    assert all("brand" not in command[-1].split(" where ", 1)[1] for command, _ in calls
               if "select count(*)" in command[-1] or "copy (" in command[-1])


def test_a_fetch_writes_a_file_of_places_in_a_folder_named_for_the_release(tmp_path):
    directory, _ = _directory()
    result = directory.fetch(ListCriteria(("plumbing",), BURBANK, 5), str(tmp_path))
    assert result.release == "2026-11-18.0"
    assert result.rows == 2
    assert result.path.startswith(str(tmp_path / "2026-11-18.0"))
    rows = read_places(result.path)
    assert [row.operating_status for row in rows] == [UNSTATED, CLOSED]
    assert rows[0] == place_row(RAW)


def test_the_same_criteria_fetch_to_the_same_file(tmp_path):
    directory, _ = _directory()
    first = directory.fetch(ListCriteria(("plumbing",), BURBANK, 5), str(tmp_path))
    again = directory.fetch(ListCriteria(("plumbing",), BURBANK, 5), str(tmp_path))
    other = directory.fetch(ListCriteria(("plumbing",), BURBANK, 6), str(tmp_path))
    assert first.path == again.path != other.path


def test_the_categories_and_a_town_are_remembered_on_disk(tmp_path):
    directory, calls = _directory(cache_dir=str(tmp_path))
    assert directory.categories() == ["hvac_service", "plumbing"]
    directory.locate("Burbank", "CA")
    asked = len(calls)
    again, later = _directory(cache_dir=str(tmp_path))
    assert again.categories() == ["hvac_service", "plumbing"]
    assert again.locate("burbank", "ca") == Centre(lat=34.179, lon=-118.32516)
    assert later == [] and asked == 2


def test_a_release_must_look_like_one():
    with pytest.raises(ValueError, match="release"):
        OvertureDirectory("latest'; --")
