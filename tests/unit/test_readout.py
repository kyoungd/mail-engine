"""The fit check's arithmetic (implementation-plan.md 3.6)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from derivation.readout import cards_per_customer


def test_the_use_cases_own_figure():
    assert cards_per_customer(40000, 87) == 460


@pytest.mark.parametrize(
    ("worth", "piece", "cards"),
    [(87, 87, 1), (100, 100, 1), (150, 100, 2), (149, 100, 1), (1, 87, 0), (8700, 87, 100)],
)
def test_it_rounds_to_the_nearest_card(worth, piece, cards):
    assert cards_per_customer(worth, piece) == cards


@pytest.mark.parametrize("piece", [0, -1])
def test_never_a_division_by_nothing(piece):
    with pytest.raises(ValueError):
        cards_per_customer(40000, piece)


@pytest.mark.parametrize("worth", [0, -1])
def test_a_worth_that_is_not_positive_is_refused(worth):
    with pytest.raises(ValueError):
        cards_per_customer(worth, 87)


@given(st.integers(1, 10**9), st.integers(1, 10**5))
def test_the_count_is_within_half_a_card_of_the_exact_ratio(worth, piece):
    count = cards_per_customer(worth, piece)
    assert count >= 0
    assert abs(count * piece - worth) * 2 <= piece


@given(st.integers(1, 10**9), st.integers(1, 10**5), st.integers(1, 10**6))
def test_a_customer_worth_more_never_pays_for_fewer_cards(worth, piece, more):
    assert cards_per_customer(worth + more, piece) >= cards_per_customer(worth, piece)
