"""Stage 6 gate: the approval in the pane (implementation-plan.md 6.4). The owner's
button approves exactly what the pane showed, for a mailing of this campaign, in a
campaign that is ready; anything else leaves the mailing a draft. Approving does not
send."""

import warnings

import pytest
from fastapi.testclient import TestClient

from seams.fakes import FakePrintApi
from service.campaigns import plan_cycle
from service.queries import campaign_mailings, get_campaign
from service.waves import preview_audience
from tests.cycle_helpers import CARD, day, own_address, ready_campaign
from tests.landing_helpers import HEADLINE, page, write_card
from service.cards import load_card

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import _printer_maker, _proof_client, app  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def printer():
    fake = FakePrintApi()
    app.dependency_overrides[_proof_client] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture()
def planned(clean_db, campaigns_root, tmp_path, printer):
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    return ready, waves


def _pane(campaign_id, wave_id) -> str:
    return f"/campaigns/{campaign_id}/pane/approval/{wave_id}"


def _approve(campaign_id, wave_id, state_hash: str):
    return client.post(
        f"/campaigns/{campaign_id}/approve/{wave_id}", data={"state_hash": state_hash},
        follow_redirects=False,
    )


def _statuses(campaign_id) -> list[str]:
    return [m.status for m in campaign_mailings(campaign_id)]


def test_the_pane_shows_what_the_preview_returns(planned, printer):
    ready, waves = planned
    preview = preview_audience(waves[0])
    response = client.get(_pane(ready.campaign_id, waves[0]))
    assert response.status_code == 200
    assert f"<strong>{preview.count}</strong> cards on <strong>{day(10)}</strong>" in response.text
    assert preview.count == 6 and preview.estimated_cost_cents == 6 * 87
    assert "Estimated cost <strong>$5.22</strong>" in response.text
    assert f'name="state_hash" value="{preview.state_hash}"' in response.text
    assert "Made Up Plumbing 1" in response.text
    assert printer.proof_calls == 1
    assert printer.render_proof(
        {**_creative(ready)}
    ).pdf_url in response.text
    assert "Approving does not send." in response.text


def _creative(ready) -> dict:
    from service.queries import get_variant

    return get_variant(ready.variant_id).creative


def test_approving_with_the_shown_fingerprint_approves_and_activates(planned):
    ready, waves = planned
    assert get_campaign(ready.campaign_id).status == "draft"
    own_address(ready.business_id)
    response = _approve(ready.campaign_id, waves[0], preview_audience(waves[0]).state_hash)
    assert response.status_code == 303
    assert response.headers["location"] == _pane(ready.campaign_id, waves[0])
    assert _statuses(ready.campaign_id) == ["approved", "draft", "draft"]
    assert get_campaign(ready.campaign_id).status == "active"
    (first, _, _) = campaign_mailings(ready.campaign_id)
    assert first.approved_by == "owner@example.test"
    shown = client.get(response.headers["location"]).text
    assert "<strong>approved</strong>" in shown and "Nothing has been sent yet." in shown
    assert "<form" not in shown


def test_approving_sends_nothing(planned, owner_conn, printer):
    ready, waves = planned
    own_address(ready.business_id)
    _approve(ready.campaign_id, waves[0], preview_audience(waves[0]).state_hash)
    with owner_conn.cursor() as cur:
        cur.execute("select count(*) from pieces")
        row = cur.fetchone()
    assert row is not None and row[0] == 0
    assert printer.submit_calls == 0


def test_approving_after_the_card_changed_is_refused_and_the_pane_shows_it_again(
    planned, campaigns_root
):
    ready, waves = planned
    own_address(ready.business_id)
    shown = preview_audience(waves[0]).state_hash
    write_card(
        campaigns_root, ready.campaign_id, "acme.pages.example",
        page(button_text="Book it"),
    )
    load_card(ready.campaign_id, CARD)
    response = _approve(ready.campaign_id, waves[0], shown)
    assert response.status_code == 303
    assert response.headers["location"] == _pane(ready.campaign_id, waves[0]) + "?stale=true"
    assert _statuses(ready.campaign_id) == ["draft", "draft", "draft"]
    assert get_campaign(ready.campaign_id).status == "draft"
    again = client.get(response.headers["location"]).text
    assert "nothing was approved" in again
    assert f'value="{preview_audience(waves[0]).state_hash}"' in again and shown not in again
    assert HEADLINE


def test_a_mailing_of_another_campaign_is_refused(planned, campaigns_root, tmp_path):
    ready, waves = planned
    other = ready_campaign(
        campaigns_root, tmp_path, name="Summer Push", business_id=ready.business_id,
        first_place=20,
    )
    response = _approve(other.campaign_id, waves[0], preview_audience(waves[0]).state_hash)
    assert response.status_code == 409 and response.json()["code"] == "no_mailing"
    shown = client.get(_pane(other.campaign_id, waves[0]))
    assert shown.status_code == 409 and shown.json()["code"] == "no_mailing"
    assert _statuses(ready.campaign_id) == ["draft", "draft", "draft"]


def test_a_campaign_with_no_customer_worth_is_refused_and_the_mailing_stays_a_draft(
    clean_db, campaigns_root, tmp_path, printer
):
    ready = ready_campaign(campaigns_root, tmp_path, worth=False)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    response = _approve(ready.campaign_id, waves[0], preview_audience(waves[0]).state_hash)
    assert response.status_code == 409 and response.json()["code"] == "not_ready"
    assert "customer worth" in response.json()["detail"]
    assert _statuses(ready.campaign_id) == ["draft", "draft", "draft"]
    assert get_campaign(ready.campaign_id).status == "draft"


def test_the_drop_builds_no_printer_until_the_password_is_right(planned, monkeypatch):
    """The live printer is built from the live key. A wrong password, or no password
    configured, must never get that far."""
    built = []

    def make():
        built.append(1)
        return FakePrintApi()

    app.dependency_overrides[_printer_maker] = lambda: make
    as_of = {"as_of": day(10).isoformat()}

    monkeypatch.delenv("DROP_PASSWORD", raising=False)
    assert client.post("/drops/run", data={"password": "x", **as_of}).status_code == 503
    monkeypatch.setenv("DROP_PASSWORD", "right")
    assert client.post("/drops/run", data={"password": "wrong", **as_of}).status_code == 401
    assert built == []
    assert client.post("/drops/run", data={"password": "right", **as_of}).status_code == 200
    assert built == [1]
