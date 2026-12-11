"""The directory's intake adapter (implementation-plan.md 4.5): made-up places in the
real shape become canonical intake rows, or are set aside with one reason."""

import pytest

from intake.fbn_ca import CANONICAL_FIELDS
from intake.overture import REASONS, convert
from seams.directory import CLOSED, UNSTATED
from tests.places import place


def test_a_clean_place_becomes_a_canonical_intake_row():
    accepted, set_aside = convert([place(1)], threshold=0.1, exclude_chains=True)
    assert set_aside == []
    (row,) = accepted
    assert list(row) == CANONICAL_FIELDS
    assert row["list_key"] == "overture-00000000-0000-4000-8000-000000000001"
    assert row["business_name"] == "Made Up Plumbing 1"
    assert row["phone"] == "+18185550001"
    assert (row["addr_line1"], row["addr_city"], row["addr_state"], row["addr_zip"]) == (
        "101 Example St", "Burbank", "CA", "91505",
    )
    assert row["segment"] == "plumbing"
    assert row["trade"] == "" and row["do_not_mail"] == ""


@pytest.mark.parametrize(
    "changed, reason",
    [
        ({"operating_status": CLOSED}, "closed"),
        ({"phones": ()}, "no_phone"),
        ({"street": None}, "no_address"),
        ({"city": "  "}, "no_address"),
        ({"postcode": None}, "no_address"),
        ({"phones": ("555-0142",)}, "malformed"),
        ({"postcode": "9150"}, "malformed"),
        ({"postcode": "SW1A 1AA"}, "malformed"),
        ({"region": "CA"}, "malformed"),
        ({"confidence": 0.05}, "doubtful"),
        ({"confidence": None}, "doubtful"),
        ({"brand": "Made Up Rooter"}, "chain"),
    ],
)
def test_each_reason_a_place_is_set_aside(changed, reason):
    accepted, set_aside = convert([place(1, **changed)], threshold=0.1, exclude_chains=True)
    assert accepted == []
    assert [why for _, why in set_aside] == [reason]


def test_a_later_place_with_a_phone_already_seen_is_a_duplicate():
    first, second = place(1), place(2, phones=("(818) 555-0001",))
    accepted, set_aside = convert([first, second], threshold=0.1, exclude_chains=True)
    assert [row["list_key"] for row in accepted] == ["overture-" + first.source_id]
    assert set_aside == [(second, "duplicate")]


def test_the_first_phone_is_the_identity():
    accepted, _ = convert(
        [place(1, phones=("+18185550009", "+18185550001"))], threshold=0.1, exclude_chains=True
    )
    assert accepted[0]["phone"] == "+18185550009"


def test_a_chain_is_kept_when_chains_are_not_excluded():
    accepted, set_aside = convert(
        [place(1, brand="Made Up Rooter")], threshold=0.1, exclude_chains=False
    )
    assert len(accepted) == 1 and set_aside == []


def test_a_place_whose_status_is_not_stated_is_not_closed():
    accepted, _ = convert([place(1, operating_status=UNSTATED)], threshold=0.1, exclude_chains=True)
    assert len(accepted) == 1


def test_a_zip_plus_four_is_carried_as_given():
    accepted, _ = convert([place(1, postcode="91505-1234")], threshold=0.1, exclude_chains=True)
    assert accepted[0]["addr_zip"] == "91505-1234"


def test_a_place_has_one_reason_and_the_two_outputs_are_exactly_the_input():
    places = [
        place(1),
        place(2, operating_status=CLOSED, phones=(), street=None),
        place(3, phones=()),
        place(4, city=None),
        place(5, postcode="x"),
        place(6, confidence=0.01),
        place(7, brand="Made Up Rooter"),
        place(8, phones=("+18185550001",)),
        place(9),
    ]
    accepted, set_aside = convert(places, threshold=0.1, exclude_chains=True)
    assert [why for _, why in set_aside] == list(REASONS)
    kept = {row["list_key"].removeprefix("overture-") for row in accepted}
    aside = {row.source_id for row, _ in set_aside}
    assert kept | aside == {p.source_id for p in places}
    assert not kept & aside
    assert len(accepted) + len(set_aside) == len(places)
