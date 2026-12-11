"""Stage 4 gate: the address check on a list (implementation-plan.md 4.8). A paid act:
the owner's button starts it, for the count they were shown, and only their list is
checked.

The verifier here gives each address its own delivery point. The stock fake gives
every address the same one, which would collapse the list to a single contact."""

import hashlib
import warnings

import pytest
from fastapi.testclient import TestClient

from domain.errors import ValidationError
from jobs.verify_addresses import verify_addresses
from seams.address_verifier import VerificationResult
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory, FakeVerifier
from service.campaign_jobs import campaign_jobs, open_job
from service.campaigns import create_business, create_campaign
from service.lists import (
    address_check_cost,
    fetch_and_build,
    latest_list,
    list_report,
    unchecked_members,
)
from service.waves import resolve_audience
from tests.factories import new_contact
from tests.places import phone, place
from web.background import start_job_inline

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import _address_verifier, _job_starter, app  # noqa: E402

client = TestClient(app)
CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))


class EachAddressVerifier:
    def __init__(self, undeliverable: tuple[str, ...] = ()) -> None:
        self.undeliverable = undeliverable
        self.calls: list[dict[str, str]] = []

    def verify(self, address: dict[str, str]) -> VerificationResult:
        self.calls.append(dict(address))
        line = address["addr_line1"]
        return VerificationResult(
            deliverability="undeliverable" if line in self.undeliverable else "deliverable",
            delivery_point=hashlib.sha256(line.encode()).hexdigest()[:12],
            std_addr_line1=line.upper(),
            std_addr_city=address["addr_city"].upper(),
            std_addr_state=address["addr_state"],
            std_addr_zip=f"{address['addr_zip'][:5]}-0001",
        )


@pytest.fixture()
def verifier():
    fake = EachAddressVerifier()
    app.dependency_overrides[_address_verifier] = lambda: fake
    app.dependency_overrides[_job_starter] = lambda: start_job_inline
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture()
def listed(clean_db, campaigns_root, tmp_path, monkeypatch):
    """A campaign with a list of five, and the made-up price of four cents."""
    monkeypatch.setenv("ADDRESS_CHECK_COST_CENTS", "4")
    campaign = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    fetch_and_build(campaign, FakeDirectory([place(n) for n in range(1, 6)]), CRITERIA, str(tmp_path))
    list_id = latest_list(campaign)
    assert list_id is not None
    return campaign, list_id


def _check(campaign, list_id, count: int):
    return client.post(
        f"/campaigns/{campaign}/check/{list_id}", data={"count": str(count)}, follow_redirects=False
    )


def _verified(conn, table: str = "intake_overture") -> int:
    with conn.cursor() as cur:
        cur.execute(f"select count(*) from {table} where std_verified_at is not null")  # noqa: S608
        row = cur.fetchone()
        assert row is not None
        return row[0]


def test_the_cost_is_the_unchecked_count_times_the_price(listed):
    _, list_id = listed
    assert len(unchecked_members(list_id)) == 5
    assert address_check_cost(list_id) == 20


def test_without_a_price_there_is_no_cost(listed, monkeypatch):
    monkeypatch.delenv("ADDRESS_CHECK_COST_CENTS")
    with pytest.raises(ValidationError) as refused:
        address_check_cost(listed[1])
    assert refused.value.code == "no_price"


def test_the_pane_shows_the_count_and_the_cost(listed, verifier):
    campaign, list_id = listed
    page = client.get(f"/campaigns/{campaign}/pane/check/{list_id}")
    assert page.status_code == 200
    assert "<strong>5</strong> addresses" in page.text
    assert "$0.20" in page.text
    assert 'name="count" value="5"' in page.text


def test_only_the_list_s_contacts_are_checked(listed, verifier, owner_conn, tmp_path):
    campaign, list_id = listed
    with owner_conn.cursor() as cur:
        outsider = new_contact(cur, phone_e164=phone(99), addr_line1="9 Other St")
    owner_conn.commit()
    other_campaign = create_campaign(create_business("Best Roofing"), "Summer Push")
    fetch_and_build(
        other_campaign, FakeDirectory([place(n) for n in range(50, 53)]),
        ListCriteria(("plumbing",), postcodes=("91506",)), str(tmp_path / "other"),
    )

    assert _check(campaign, list_id, 5).status_code == 303
    assert sorted(call["addr_line1"] for call in verifier.calls) == [
        f"{100 + n} Example St" for n in range(1, 6)
    ]
    assert _verified(owner_conn) == 5
    assert _verified(owner_conn, "intake_cslb_ca") == 0
    with owner_conn.cursor() as cur:
        cur.execute("select addr_validated_at from contacts where id = %s", (outsider,))
        row = cur.fetchone()
        assert row is not None and row[0] is None


def test_a_checked_address_is_copied_onto_its_contact(listed, verifier, owner_conn):
    campaign, list_id = listed
    _check(campaign, list_id, 5)
    with owner_conn.cursor() as cur:
        cur.execute(
            "select addr_line1, addr_zip from contacts where phone_e164 = %s", (phone(1),)
        )
        assert cur.fetchone() == ("101 EXAMPLE ST", "91505-0001")


def test_a_contact_checked_before_is_not_paid_for_twice(listed, verifier, owner_conn):
    campaign, list_id = listed
    with owner_conn.cursor() as cur:
        cur.execute(
            "update intake_overture set std_verified_at = now(), deliverability = 'deliverable' "
            "where phone_e164 = any(%s)", ([phone(1), phone(2)],),
        )
    owner_conn.commit()
    assert address_check_cost(list_id) == 12
    assert _check(campaign, list_id, 3).status_code == 303
    assert len(verifier.calls) == 3
    (job,) = campaign_jobs(campaign)
    assert job.cost_cents == 12
    assert _check(campaign, list_id, 0).json()["code"] == "nothing_to_check"


def test_a_contact_marked_do_not_mail_is_not_paid_for(listed, verifier, owner_conn):
    campaign, list_id = listed
    with owner_conn.cursor() as cur:
        cur.execute("update contacts set do_not_mail = true where phone_e164 = %s", (phone(1),))
    owner_conn.commit()
    assert address_check_cost(list_id) == 16
    _check(campaign, list_id, 4)
    assert len(verifier.calls) == 4


def test_a_failed_address_is_left_out_of_the_audience_and_counted(listed, verifier, owner_conn):
    campaign, list_id = listed
    verifier.undeliverable = ("102 Example St",)
    _check(campaign, list_id, 5)
    report = list_report(list_id)
    assert (report.undeliverable, report.ready) == (1, 4)
    with owner_conn.cursor() as cur:
        audience = resolve_audience(cur, {"list": str(list_id)}).ids
        cur.execute("select id from contacts where phone_e164 = %s", (phone(2),))
        row = cur.fetchone()
        assert row is not None and row[0] not in audience


def test_a_changed_count_is_refused(listed, verifier, owner_conn):
    campaign, list_id = listed
    response = _check(campaign, list_id, 4)
    assert response.status_code == 409
    assert response.json()["code"] == "stale_preview"
    assert verifier.calls == []
    assert campaign_jobs(campaign) == []


def test_a_second_check_while_one_runs_is_refused(listed, verifier):
    campaign, list_id = listed
    open_job(campaign, "address_check")
    response = _check(campaign, list_id, 5)
    assert response.status_code == 409
    assert response.json()["code"] == "already_running"
    assert verifier.calls == []


@pytest.mark.parametrize("key, code", [("test_0123456789abcdef", "test_key"), ("", "no_key")])
def test_a_test_key_or_no_key_is_refused(listed, monkeypatch, owner_conn, key, code):
    campaign, list_id = listed
    app.dependency_overrides.pop(_address_verifier, None)
    monkeypatch.setenv("LOB_AV_API_KEY", key)
    response = _check(campaign, list_id, 5)
    assert response.status_code == 409
    assert response.json()["code"] == code
    assert campaign_jobs(campaign) == []
    assert _verified(owner_conn) == 0


def test_the_job_row_carries_the_approver_and_the_cost(listed, verifier):
    campaign, list_id = listed
    _check(campaign, list_id, 5)
    (job,) = campaign_jobs(campaign)
    assert (job.kind, job.status, job.approved_by, job.cost_cents) == (
        "address_check", "done", "owner@example.test", 20,
    )
    assert job.result == {"checked": 5, "could_not_be_checked": 0}


def test_a_decline_is_recorded_and_checks_nothing(listed, verifier, owner_conn):
    campaign, list_id = listed
    response = client.post(
        f"/campaigns/{campaign}/check/{list_id}/decline", follow_redirects=False
    )
    assert response.status_code == 303
    assert list_report(list_id).check_declined_at is not None
    assert verifier.calls == [] and campaign_jobs(campaign) == []
    assert "You skipped the check" in client.get(response.headers["location"]).text


def test_another_campaign_s_list_cannot_be_checked_or_declined(listed, verifier):
    _, list_id = listed
    other = create_campaign(create_business("Best Roofing"), "Summer Push")
    assert _check(other, list_id, 5).json()["code"] == "no_list"
    declined = client.post(f"/campaigns/{other}/check/{list_id}/decline")
    assert declined.json()["code"] == "no_list"
    assert client.get(f"/campaigns/{other}/pane/check/{list_id}").json()["code"] == "no_list"
    assert verifier.calls == []


def test_the_nightly_sweep_still_leaves_a_directory_list_alone(listed, owner_conn):
    with owner_conn.cursor() as cur:
        new_contact(cur, phone_e164=phone(99), addr_line1="9 Other St")
    owner_conn.commit()
    stock = FakeVerifier()
    report = verify_addresses(stock)
    assert report.stamped == 1
    assert _verified(owner_conn) == 0
    assert _verified(owner_conn, "intake_cslb_ca") == 1


def test_checking_given_contacts_leaves_every_other_row_unchecked(listed, owner_conn):
    _, list_id = listed
    with owner_conn.cursor() as cur:
        new_contact(cur, phone_e164=phone(99), addr_line1="9 Other St")
    owner_conn.commit()
    two = unchecked_members(list_id)[:2]
    fake = EachAddressVerifier()
    report = verify_addresses(fake, contact_ids=two)
    assert (report.stamped, report.inherited) == (2, 2)
    assert _verified(owner_conn) == 2
    assert _verified(owner_conn, "intake_cslb_ca") == 0


def test_running_the_check_after_skipping_it_clears_the_skip(listed, verifier):
    campaign, list_id = listed
    client.post(f"/campaigns/{campaign}/check/{list_id}/decline", follow_redirects=False)
    assert list_report(list_id).check_declined_at is not None
    _check(campaign, list_id, 5)
    assert unchecked_members(list_id) == []
    assert list_report(list_id).check_declined_at is None
