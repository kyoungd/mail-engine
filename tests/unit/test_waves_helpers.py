"""Pure-helper unit tests for service/waves.py — no DB, no I/O."""

import pytest

from service.waves import _state_hash


def test_state_hash_folds_in_creative_checksums():
    ids, split = ["a", "b"], {"v1": 1.0}
    # A creative change (same audience, same split) must move the hash — this is what
    # makes "approve exactly what you proofed" cover the creative, not just the audience.
    assert _state_hash(ids, split, {"v1": "chk-A"}, 87) != _state_hash(ids, split, {"v1": "chk-B"}, 87)
    # ...and it is stable for identical inputs.
    assert _state_hash(ids, split, {"v1": "chk-A"}, 87) == _state_hash(ids, split, {"v1": "chk-A"}, 87)
    # A changed price for each card moves it too: the owner approves a price.
    assert _state_hash(ids, split, {"v1": "chk-A"}, 87) != _state_hash(ids, split, {"v1": "chk-A"}, 95)


def test_the_one_price_is_read_from_the_setting_and_unset_is_an_error(monkeypatch):
    from config.params import piece_cost_cents

    monkeypatch.setenv("LOB_COST_CENTS", "99")
    assert piece_cost_cents() == 99
    monkeypatch.delenv("LOB_COST_CENTS")
    with pytest.raises(RuntimeError):
        piece_cost_cents()
