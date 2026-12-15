"""Stage 12 gate (implementation-plan.md 12.3, 12.6): the load path and the fetches,
for two businesses that want the same plumbers. The same directory record held for
two customers is two unrelated records (PRD SR-1). Every place here is made up."""

from pathlib import Path

import pytest

from domain.errors import ValidationError
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory
from service.campaigns import create_business, create_campaign
from service.contacts import load_list
from service.lists import build_list, fetch_and_build, find_fetch, latest_list, record_fetch
from tests.places import phone, place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
RELEASE = "2026-01-01.0"
HEADER = (
    "list_key,business_name,contact_name,trade,trades,license_class,phone,email,"
    "addr_line1,addr_line2,addr_city,addr_state,addr_zip,segment,do_not_mail\n"
)


@pytest.fixture()
def two(clean_db, campaigns_root):
    one, other = create_business("Acme Plumbing"), create_business("Bolt Electric")
    return (one, create_campaign(one, "Spring Push")), (other, create_campaign(other, "Spring Push"))


def _rows(conn, query: str, params: tuple = ()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _contacts(conn, business_id) -> set:
    return {r[0] for r in _rows(
        conn, "select id from contacts where business_id is not distinct from %s", (business_id,)
    )}


def _members(conn, campaign_id) -> set:
    return {r[0] for r in _rows(
        conn, "select contact_id from list_members where list_id = %s", (latest_list(campaign_id),)
    )}


def _build(campaign_id, places, root: Path, release: str = RELEASE) -> dict:
    return fetch_and_build(campaign_id, FakeDirectory(places, release=release), CRITERIA, str(root))


def _file(path: Path, n: int, do_not_mail: str = "") -> str:
    path.write_text(
        HEADER + f"overture-{n},Made Up Co {n},,,,,{phone(n)},,{n} A St,,Burbank,CA,91505,"
        f"plumbing,{do_not_mail}\n"
    )
    return str(path)


# --- 12.3 the load path -----------------------------------------------------------


def test_the_same_places_for_two_businesses_are_two_sets_of_contacts(two, tmp_path, owner_conn):
    (one, first), (other, second) = two
    places = [place(1), place(2), place(3)]
    _build(first, places, tmp_path)
    result = _build(second, places, tmp_path)

    assert (result["found"], result["ready"]) == (3, 3)
    mine, theirs = _contacts(owner_conn, one), _contacts(owner_conn, other)
    assert (len(mine), len(theirs)) == (3, 3) and mine.isdisjoint(theirs)
    assert _contacts(owner_conn, None) == set()
    assert _members(owner_conn, first) == mine
    assert _members(owner_conn, second) == theirs
    assert _rows(
        owner_conn,
        "select count(*) from intake_overture i join contacts c on c.id = i.contact_id "
        "where i.business_id = c.business_id",
    ) == [(6,)]


def test_a_second_business_s_load_is_not_counted_as_duplicates(two, tmp_path):
    (one, _), (other, _) = two
    path = _file(tmp_path / "x.csv", 1)
    assert load_list(path, f"overture-{RELEASE}", business_id=one).loaded == 1
    report = load_list(path, f"overture-{RELEASE}", business_id=other)
    assert (report.loaded, report.deduped) == (1, 0)


def test_loading_twice_for_one_business_attaches_and_does_not_duplicate(two, tmp_path, owner_conn):
    (one, first), _ = two
    places = [place(1), place(2), place(3)]
    _build(first, places, tmp_path)
    before = _contacts(owner_conn, one)
    _build(first, places, tmp_path, release="2026-02-01.0")
    assert _contacts(owner_conn, one) == before
    assert _members(owner_conn, first) == before


def test_a_do_not_mail_row_for_one_business_does_not_mark_the_other_s_contact(
    two, tmp_path, owner_conn
):
    (one, _), (other, _) = two
    load_list(_file(tmp_path / "clean.csv", 1), f"overture-{RELEASE}", business_id=other)
    load_list(_file(tmp_path / "marked.csv", 1, "true"), f"overture-{RELEASE}", business_id=one)
    assert _rows(
        owner_conn, "select business_id, do_not_mail from contacts order by do_not_mail"
    ) == [(other, False), (one, True)]


def test_a_later_marked_file_for_one_business_leaves_the_other_s_contact_alone(
    two, tmp_path, owner_conn
):
    """The loader's attach merges a do-not-mail mark onto the contact it finds by phone.
    It must find only its own business's contact."""
    (one, _), (other, _) = two
    for business_id in (one, other):
        load_list(_file(tmp_path / "a.csv", 1), f"overture-{RELEASE}", business_id=business_id)
    path = tmp_path / "b.csv"
    path.write_text(
        HEADER + f"overture-9,Made Up Co 1,,,,,{phone(1)},,1 A St,,Burbank,CA,91505,plumbing,true\n"
    )
    load_list(str(path), "overture-2026-02-01.0", business_id=one)
    assert _rows(
        owner_conn, "select business_id, do_not_mail from contacts order by do_not_mail"
    ) == [(other, False), (one, True)]


def test_a_load_with_no_business_behaves_as_before(two, tmp_path, owner_conn):
    path = _file(tmp_path / "x.csv", 1)
    assert load_list(path, f"overture-{RELEASE}").loaded == 1
    again = load_list(path, f"overture-{RELEASE}")
    assert (again.loaded, again.deduped) == (0, 1)
    assert _rows(owner_conn, "select business_id from contacts") == [(None,)]
    assert _rows(owner_conn, "select business_id from intake_overture") == [(None,)]


def test_an_older_source_cannot_be_loaded_for_a_business(two, tmp_path, owner_conn):
    (one, _), _ = two
    path = tmp_path / "x.csv"
    path.write_text(
        HEADER + f"cslb-1,Made Up Co,,plumber,plumber,C36,{phone(1)},,1 A St,,Burbank,CA,91505,,\n"
    )
    with pytest.raises(ValidationError) as refused:
        load_list(str(path), "cslb-ca", business_id=one)
    assert refused.value.code == "source_not_for_business"
    assert _rows(owner_conn, "select count(*) from contacts") == [(0,)]


def test_a_list_cannot_be_built_from_another_business_s_fetch(two, tmp_path, owner_conn):
    (one, first), (_, second) = two
    _build(first, [place(1), place(2)], tmp_path)
    fetch_id = _rows(owner_conn, "select id from list_fetches where business_id = %s", (one,))[0][0]
    with pytest.raises(ValidationError) as refused:
        build_list(second, fetch_id)
    assert refused.value.code == "not_your_fetch"
    assert latest_list(second) is None
    assert _rows(owner_conn, "select count(*) from contacts") == [(2,)]


# --- 12.6 fetches and files -------------------------------------------------------


def test_a_fetch_is_found_again_only_for_the_same_business(two):
    (one, _), (other, _) = two
    fetch_id = record_fetch("overture", RELEASE, CRITERIA.as_dict(), 12, "/x/y.jsonl", one)
    assert find_fetch("overture", RELEASE, CRITERIA.as_dict(), one) == fetch_id
    assert find_fetch("overture", RELEASE, CRITERIA.as_dict(), other) is None
    assert find_fetch("overture", RELEASE, CRITERIA.as_dict()) is None


def test_the_same_criteria_for_a_second_business_fetch_again_into_its_own_folder(
    two, tmp_path, owner_conn
):
    (one, first), (other, second) = two
    directory = FakeDirectory([place(1), place(2)])
    root = tmp_path / "directory"
    fetch_and_build(first, directory, CRITERIA, str(root))
    again = fetch_and_build(first, directory, CRITERIA, str(root))
    theirs = fetch_and_build(second, directory, CRITERIA, str(root))

    assert (again["reused_an_earlier_fetch"], theirs["reused_an_earlier_fetch"]) == (True, False)
    assert len(directory.fetches) == 2
    paths = dict(_rows(owner_conn, "select business_id, path from list_fetches"))
    assert set(paths) == {one, other} and paths[one] != paths[other]
    folders = {business_id: Path(path).parents[1] for business_id, path in paths.items()}
    assert folders[one] != folders[other]
    for folder in folders.values():
        assert folder.parent == root and folder.is_dir()
