"""The fit check's arithmetic (PRD FR-2; implementation-plan.md 3.6). Pure. The guide
states this number; it does not work it out."""


def cards_per_customer(worth_cents: int, piece_cents: int) -> int:
    """How many cards one customer's worth pays for, to the nearest card. Mail pays if
    one customer comes from this many cards or fewer."""
    if piece_cents <= 0:
        raise ValueError("a card's price must be more than zero")
    if worth_cents <= 0:
        raise ValueError("a customer's worth must be more than zero")
    return (2 * worth_cents + piece_cents) // (2 * piece_cents)
