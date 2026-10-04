"""Taking back a rep's contacts keeps the rep's own (request-take-back-keeps-reps-own.md,
T1-T4; decision 6.3)."""

import pytest

from config.params import HOUSE_PARTNER_ID
from domain.errors import ValidationError
from jobs import assignment_cli
from service import calls, zones
from service.assignment import reclaim
from tests.acceptance import test_api
from tests.acceptance.test_api import (
    LA_ZONE, WK, _act, _batch, _claim, _contact, _now, _ok, _owner, _own, _sql,
)

api, reps = test_api.api, test_api.reps

def _worked(owner_conn, rep, contact) -> None:
    """A call with an outcome, a memo and a zone, so the contact has state and history."""
    _sql(owner_conn, "update contacts set dnc_checked_at = now() - interval '1 hour' "
                     "where id = %s", (contact,))
    at = _now()
    call = calls.open_call(rep.id, contact, at, confirm_outside_hours=True)
    calls.record_outcome(rep.id, contact, "no_answer", at, call_id=call.call_id,
                         memo="left it ringing")
    calls.add_memo(rep.id, contact, "call back Tuesday", at)
    zones.set_zone(contact, LA_ZONE, at, rep=rep.id)


def _everything(owner_conn, contact) -> dict:
    """Every row that says who holds the contact and what happened to it."""
    return {
        table: _sql(owner_conn, f"select * from {table} where contact_id = %s order by 1",
                    (contact,))
        for table in ("events", "contact_state", "calls", "memos", "vouches",
                      "contact_zones", "intake_rep")
    } | {"contacts": _sql(owner_conn, "select * from contacts where id = %s", (contact,))}


def _reclaims(owner_conn, contact) -> list:
    return _sql(owner_conn, "select payload->>'reason', payload->>'actor' from events "
                            "where contact_id = %s and type = 'contact.reclaimed'", (contact,))


def _holding(owner_conn, rep):
    """A rep holding NMC's by a batch, NMC's claimed through door B, and two of their own."""
    batched, claimed = _contact(owner_conn), _contact(owner_conn)
    _batch(rep, batched)
    _claim(owner_conn, rep, claimed)
    own, worked = _own(rep, "+18185557101"), _own(rep, "+18185557102")
    _worked(owner_conn, rep, worked)
    return [batched, claimed], [own, worked]


@pytest.mark.parametrize("status", ["active", "inactive"])
def test_a_take_back_returns_nmc_s_and_keeps_the_rep_s_own(reps, owner_conn, status):
    rep = reps()
    nmc, own = _holding(owner_conn, rep)
    if status == "inactive":
        _sql(owner_conn, "update partners set status = 'inactive' where id = %s", (rep.id,))
    before = {c: _everything(owner_conn, c) for c in own}

    assert reclaim(rep.id, "partnership ended", "young") == 2

    for c in nmc:
        assert _owner(owner_conn, c) == HOUSE_PARTNER_ID
        assert _reclaims(owner_conn, c) == [("partnership ended", "young")]
    for c in own:
        assert _everything(owner_conn, c) == before[c]
        assert _owner(owner_conn, c) == rep.id


def test_a_take_back_of_a_rep_holding_only_their_own_moves_nothing(reps, owner_conn):
    rep = reps()
    own = [_own(rep, "+18185557103"), _own(rep, "+18185557104")]
    before = {c: _everything(owner_conn, c) for c in own}

    assert reclaim(rep.id, "partnership ended", "young") == 0

    for c in own:
        assert _everything(owner_conn, c) == before[c]


def test_a_take_back_still_needs_its_reason(reps, owner_conn):
    rep = reps()
    own = _own(rep, "+18185557105")
    with pytest.raises(ValidationError) as err:
        reclaim(rep.id, "  ", "young")
    assert err.value.code == "bad_reason"
    assert _owner(owner_conn, own) == rep.id


def test_the_admin_route_answers_nmc_s_count_and_keeps_the_own(api, reps, owner_conn):
    rep = reps()
    nmc, own = _holding(owner_conn, rep)

    assert _ok(_act(api, f"/admin/reps/{rep.sid}/reclaim", {"reason": "done"},
                    key=WK, admin="young")) == {"result": 2}

    assert [_owner(owner_conn, c) for c in nmc] == [HOUSE_PARTNER_ID] * 2
    assert [_owner(owner_conn, c) for c in own] == [rep.id] * 2
    assert all(_reclaims(owner_conn, c) == [] for c in own)


def test_the_operator_cli_takes_back_only_nmc_s(reps, owner_conn, capsys):
    rep = reps()
    nmc, own = _holding(owner_conn, rep)

    assert assignment_cli.main(["reclaim", rep.name, "--reason", "partnership ended"]) == 0

    assert "reclaimed 2 contact(s)" in capsys.readouterr().out
    assert [_owner(owner_conn, c) for c in nmc] == [HOUSE_PARTNER_ID] * 2
    assert [_owner(owner_conn, c) for c in own] == [rep.id] * 2
