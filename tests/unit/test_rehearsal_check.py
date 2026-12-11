"""The rehearsal's address check (implementation-plan.md 9.1) passes every address
with its own delivery point, and runs nowhere but a rehearsal database."""

from uuid import uuid4

import pytest

from jobs.rehearsal_check import EveryAddressPasses, main


def _address(line: str, zip_code: str = "91505") -> dict[str, str]:
    return {"addr_line1": line, "addr_city": "Burbank", "addr_state": "CA", "addr_zip": zip_code}


def test_every_address_passes_with_its_own_delivery_point():
    verifier = EveryAddressPasses()
    first = verifier.verify(_address("101 Example St"))
    second = verifier.verify(_address("102 Example St"))
    same_street_other_zip = verifier.verify(_address("101 Example St", "93001"))
    assert first.deliverability == second.deliverability == "deliverable"
    assert len({first.delivery_point, second.delivery_point,
                same_street_other_zip.delivery_point}) == 3
    assert verifier.verify(_address("101 Example St")).delivery_point == first.delivery_point
    assert first.std_addr_line1 == "101 Example St"


@pytest.mark.parametrize("database", [
    "mailengine_prod", "mailengine_dev", "mailengine_test", "mailengine_chatbox_dev",
    "mailengine_chatbox_rehearsal_2",
])
def test_it_refuses_a_database_that_is_not_a_rehearsal(monkeypatch, database):
    monkeypatch.setenv("OWNER_DATABASE_URL", f"postgresql://nobody@127.0.0.1:1/{database}")
    with pytest.raises(SystemExit) as refused:
        main([str(uuid4()), "--by", "owner@example.test"])
    assert "not a rehearsal database" in str(refused.value)
