"""Stage 15 gate (implementation-plan.md 15.1, 15.5; PRD section 6): SIX RULES HELD BY
CODE, so that they hold even when the guide slips. Each is refused with a code the
guide can explain, and allowed once the earlier step is on record.

Code does not read the conversation. It checks what was shown and recorded: a preview
or a card counts as shown when the pane served it, which writes a row in the log."""

import json
import os
import warnings

import pytest
from fastapi.testclient import TestClient

from domain.errors import ValidationError
from domain.types import ToolCall
from guide.tools import Context, Kind, registry, run_tool
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory, FakeModel, FakePrintApi, FakeReply
from service.campaigns import (
    approve_mailing,
    claim_page_name,
    create_business,
    create_campaign,
    plan_cycle,
    record_fit_check,
    record_monthly_amount,
    set_question,
    set_response_mode,
)
from service.cards import load_card, write_card
from service.contacts import ensure_seed_contacts
from service.lists import decline_check, fetch_and_build, latest_list, show_list_preview
from service.queries import campaign_log, campaign_mailings, get_campaign, monthly_amount
from service.waves import preview_audience
from tests.acceptance.test_guide_tools import BACK, FRONT
from tests.cycle_helpers import CARD, day, ready_campaign
from tests.places import place
from web.background import start_job_inline

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import _directory, _proof_client, app  # noqa: E402

OWNER = "owner@example.test"
SEED = {"name": "Owner", "line1": "1 Acme Way", "city": "Burbank", "state": "CA", "zip": "91505"}
CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
FETCH = {
    "categories": ["plumbing"], "lat": None, "lon": None, "radius_miles": None,
    "postcodes": ["91505"], "exclude_chains": True, "exclude_phones": [],
}


@pytest.fixture(autouse=True)
def settings(monkeypatch, tmp_path):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    monkeypatch.setenv("ADDRESS_CHECK_COST_CENTS", "4")
    monkeypatch.setenv("TEST_DIRECTORY_ROOT", str(tmp_path / "directory"))


@pytest.fixture()
def client():
    directory = FakeDirectory([place(n) for n in range(1, 6)])
    app.dependency_overrides[_directory] = lambda: directory
    app.dependency_overrides[_proof_client] = lambda: FakePrintApi()
    yield TestClient(app, follow_redirects=False)
    app.dependency_overrides.pop(_directory, None)
    app.dependency_overrides.pop(_proof_client, None)


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def _campaign(worth: bool = True):
    business_id = create_business("Acme Plumbing", phone="818 555 0142", town="Burbank")
    claim_page_name(business_id, "acme")
    campaign_id = create_campaign(business_id, "Spring Push")
    if worth:
        record_fit_check(campaign_id, 40000, "Does a $49 inspection pay?")
    else:
        set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "call")
    return campaign_id


def _context(campaign_id) -> Context:
    directory = FakeDirectory([place(n) for n in range(1, 6)])

    def start_fetch(criteria: ListCriteria, exclude_phones: tuple[str, ...]):
        return start_job_inline(
            campaign_id, "list_fetch",
            lambda: fetch_and_build(
                campaign_id, directory, criteria, os.environ["TEST_DIRECTORY_ROOT"],
                exclude_phones,
            ),
        )

    return Context(
        campaign_id=campaign_id, business_id=get_campaign(campaign_id).business_id,
        piece_cents=87, model=FakeModel([]), directory=directory, start_fetch=start_fetch,
    )


def _directory_of(context: Context) -> FakeDirectory:
    assert isinstance(context.directory, FakeDirectory)
    return context.directory


def _model_of(context: Context) -> FakeModel:
    assert isinstance(context.model, FakeModel)
    return context.model


def _call(context: Context, name: str, /, **given):
    return run_tool(registry(), context, ToolCall(id="c", name=name, input=given))[0]


def _code(result) -> str | None:
    return result.content.split(":")[0] if result.is_error else None


def _actions(campaign_id) -> list[str]:
    return [entry.action for entry in campaign_log(campaign_id)]


# --- rule 1: no card work before the fit check ------------------------------------------


def test_no_card_is_designed_before_the_fit_check_is_recorded(clean_db):
    campaign_id = _campaign(worth=False)
    context = _context(campaign_id)
    refused = _call(context, "design_card", card_name="headline-led", brief="One headline.")
    assert _code(refused) == "no_fit_check"
    assert _model_of(context).sent == []

    record_fit_check(campaign_id, 40000, "Does a $49 inspection pay?")
    _model_of(context).script += [FakeReply("no card")] * 5
    after = _call(context, "design_card", card_name="headline-led", brief="One headline.")
    assert _code(after) != "no_fit_check" and len(_model_of(context).sent) >= 1


def test_no_card_is_loaded_before_the_fit_check_is_recorded(clean_db, campaigns_root):
    campaign_id = _campaign(worth=False)
    write_card(campaign_id, "headline-led", FRONT, BACK, {"size": "6x9", "offer_code": "ESTIMATE"})
    with _refused("no_fit_check"):
        load_card(campaign_id, "headline-led")
    record_fit_check(campaign_id, 40000, "Does a $49 inspection pay?")
    assert load_card(campaign_id, "headline-led") is not None


# --- rule 2: no fetch before the list is agreed -----------------------------------------


def test_no_list_is_fetched_before_its_preview_was_shown_and_the_amount_recorded(clean_db):
    campaign_id = _campaign()
    context = _context(campaign_id)
    assert _code(_call(context, "fetch_list", **FETCH)) == "list_not_agreed"

    record_monthly_amount(campaign_id, 300)
    assert _code(_call(context, "fetch_list", **FETCH)) == "list_not_agreed"
    assert latest_list(campaign_id) is None

    show_list_preview(campaign_id, _directory_of(context), CRITERIA)
    assert not _call(context, "fetch_list", **FETCH).is_error
    assert latest_list(campaign_id) is not None


def test_a_preview_with_no_monthly_amount_is_not_enough(clean_db):
    campaign_id = _campaign()
    context = _context(campaign_id)
    show_list_preview(campaign_id, _directory_of(context), CRITERIA)
    refused = _call(context, "fetch_list", **FETCH)
    assert _code(refused) == "list_not_agreed" and "monthly amount" in refused.content


def test_changed_criteria_are_refused_until_they_are_previewed_again(clean_db):
    campaign_id = _campaign()
    context = _context(campaign_id)
    record_monthly_amount(campaign_id, 300)
    show_list_preview(campaign_id, _directory_of(context), CRITERIA)
    wider = {**FETCH, "postcodes": ["91505", "91506"]}
    refused = _call(context, "fetch_list", **wider)
    assert _code(refused) == "list_not_agreed" and "preview" in refused.content
    show_list_preview(
        campaign_id, _directory_of(context), ListCriteria(("plumbing",), postcodes=("91505", "91506"))
    )
    assert not _call(context, "fetch_list", **wider).is_error


def test_the_order_of_the_postcodes_does_not_matter(clean_db):
    campaign_id = _campaign()
    context = _context(campaign_id)
    record_monthly_amount(campaign_id, 300)
    show_list_preview(
        campaign_id, _directory_of(context), ListCriteria(("plumbing",), postcodes=("91506", "91505"))
    )
    assert not _call(context, "fetch_list", **{**FETCH, "postcodes": ["91505", "91506"]}).is_error


def test_the_agreed_fetch_is_logged_with_the_source_its_release_and_its_terms(clean_db):
    campaign_id = _campaign()
    context = _context(campaign_id)
    record_monthly_amount(campaign_id, 300)
    show_list_preview(campaign_id, _directory_of(context), CRITERIA)
    _call(context, "fetch_list", **FETCH)
    (agreed,) = [e for e in campaign_log(campaign_id) if e.action == "list_fetch_agreed"]
    assert agreed.detail["source"] == "overture"
    assert agreed.detail["release"] == "2026-01-01.0"
    assert agreed.detail["terms"] == _directory_of(context).terms and agreed.detail["terms"]
    assert agreed.detail["criteria"] == CRITERIA.as_dict()


def test_counting_a_list_puts_its_preview_in_the_pane(clean_db):
    campaign_id = _campaign()
    result, output = run_tool(
        registry(), _context(campaign_id),
        ToolCall(id="c", name="count_list", input={k: v for k, v in FETCH.items() if k != "exclude_phones"}),
    )
    assert json.loads(result.content) == {"matching": 5}
    assert output is not None and output.pane == {
        "show": "list_preview", "criteria": CRITERIA.as_dict(),
    }
    assert "list_preview_shown" not in _actions(campaign_id)


def test_the_preview_pane_shows_the_count_a_sample_the_source_and_its_terms_and_logs_it(
    clean_db, client
):
    campaign_id = _campaign()
    response = client.get(
        f"/campaigns/{campaign_id}/pane/list-preview",
        params={"criteria": json.dumps(CRITERIA.as_dict())},
    )
    assert response.status_code == 200
    page = response.text
    assert "<strong>5</strong>" in page and place(1).name in page
    assert "Overture" in page and "2026-01-01.0" in page
    assert FakeDirectory([]).terms in page
    (shown,) = [e for e in campaign_log(campaign_id) if e.action == "list_preview_shown"]
    assert (shown.actor, shown.detail["criteria"], shown.detail["count"]) == (
        "system", CRITERIA.as_dict(), 5,
    )
    client.get(
        f"/campaigns/{campaign_id}/pane/list-preview",
        params={"criteria": json.dumps(CRITERIA.as_dict())},
    )
    assert _actions(campaign_id).count("list_preview_shown") == 1


@pytest.mark.parametrize("criteria", ["not json", "{}", '{"categories": "plumbing"}'])
def test_the_preview_pane_refuses_criteria_it_cannot_read(clean_db, client, criteria):
    campaign_id = _campaign()
    response = client.get(
        f"/campaigns/{campaign_id}/pane/list-preview", params={"criteria": criteria}
    )
    assert response.status_code == 409
    assert campaign_log(campaign_id) == []


def test_the_monthly_amount_is_recorded_by_the_guide_s_tool_and_read_back(clean_db):
    campaign_id = _campaign()
    assert monthly_amount(campaign_id) is None
    context = _context(campaign_id)
    assert not _call(context, "record_monthly_amount", cards=300).is_error
    assert monthly_amount(campaign_id) == 300
    assert not _call(context, "record_monthly_amount", cards=250).is_error
    assert monthly_amount(campaign_id) == 250
    for bad in (0, -5):
        assert _code(_call(context, "record_monthly_amount", cards=bad)) == "bad_amount"
    assert monthly_amount(campaign_id) == 250
    tool = next(tool for tool in registry() if tool.name == "record_monthly_amount")
    assert tool.kind is Kind.MAKE


def test_a_cycle_takes_its_size_from_the_monthly_amount_unless_one_is_given(
    clean_db, campaigns_root, tmp_path
):
    ready = ready_campaign(campaigns_root, tmp_path)
    with _refused("no_monthly_amount"):
        plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10))
    record_monthly_amount(ready.campaign_id, 4)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10))
    assert preview_audience(waves[0]).count == 4


# --- rules 3, 4 and 5: before an approval is asked for ------------------------------------


@pytest.fixture()
def planned(clean_db, campaigns_root, tmp_path):
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    return ready, waves


def _show_card(client, campaign_id, card_name: str = CARD) -> None:
    for side in ("front", "back"):
        assert client.get(f"/campaigns/{campaign_id}/pane/card/{card_name}/{side}").status_code == 200


def _ask(campaign_id):
    return _call(_context(campaign_id), "request_mailing_approval", mailing=1)


def test_no_approval_is_asked_before_the_address_check_is_done_or_declined(planned, client):
    ready, _ = planned
    _show_card(client, ready.campaign_id)
    assert _code(_ask(ready.campaign_id)) == "check_not_decided"
    decline_check(ready.campaign_id, ready.list_id, OWNER)
    assert not _ask(ready.campaign_id).is_error


def test_a_list_with_every_address_checked_needs_no_decision(planned, client, owner_conn):
    ready, _ = planned
    _show_card(client, ready.campaign_id)
    with owner_conn.cursor() as cur:
        cur.execute(
            "update intake_overture set std_verified_at = now(), deliverability = 'deliverable'"
        )
    owner_conn.commit()
    assert not _ask(ready.campaign_id).is_error


def test_no_approval_is_asked_before_the_card_as_loaded_was_shown(planned, client):
    ready, _ = planned
    decline_check(ready.campaign_id, ready.list_id, OWNER)
    assert _code(_ask(ready.campaign_id)) == "proof_not_shown"
    client.get(f"/campaigns/{ready.campaign_id}/pane/card/{CARD}/front")
    assert _code(_ask(ready.campaign_id)) == "proof_not_shown"
    client.get(f"/campaigns/{ready.campaign_id}/pane/card/{CARD}/back")
    asked = _ask(ready.campaign_id)
    assert not asked.is_error
    assert _actions(ready.campaign_id).count("card_shown") == 2


def test_a_card_changed_after_it_was_shown_is_refused_until_it_is_shown_again(
    planned, client, campaigns_root
):
    from tests.landing_helpers import page
    from tests.landing_helpers import write_card as write_whole_card

    ready, _ = planned
    decline_check(ready.campaign_id, ready.list_id, OWNER)
    _show_card(client, ready.campaign_id)
    assert not _ask(ready.campaign_id).is_error

    write_whole_card(
        campaigns_root, ready.campaign_id, "acme.pages.example",
        page(headline="A different headline."), headline="A different headline.",
    )
    load_card(ready.campaign_id, CARD)
    assert _code(_ask(ready.campaign_id)) == "proof_not_shown"
    _show_card(client, ready.campaign_id)
    assert not _ask(ready.campaign_id).is_error


def test_showing_the_same_card_twice_writes_one_row_for_each_side(planned, client):
    ready, _ = planned
    _show_card(client, ready.campaign_id)
    _show_card(client, ready.campaign_id)
    shown = [e for e in campaign_log(ready.campaign_id) if e.action == "card_shown"]
    assert sorted(e.detail["side"] for e in shown) == ["back", "front"]
    assert all(e.actor == "system" and e.detail["card_name"] == CARD for e in shown)


def test_no_approval_is_asked_before_the_way_of_answering_is_decided(planned, client, owner_conn):
    ready, _ = planned
    decline_check(ready.campaign_id, ready.list_id, OWNER)
    _show_card(client, ready.campaign_id)
    with owner_conn.cursor() as cur:
        cur.execute("update campaigns set response_mode = null where id = %s", (ready.campaign_id,))
    owner_conn.commit()
    assert _code(_ask(ready.campaign_id)) == "no_response_mode"


def test_a_refused_request_shows_no_sign_off(planned):
    ready, _ = planned
    context = _context(ready.campaign_id)
    result, output = run_tool(
        registry(), context, ToolCall(id="c", name="request_mailing_approval", input={"mailing": 1})
    )
    assert result.is_error and output is None and context.asked == []


# --- rule 6: every mailing includes a card to the owner's own address ---------------------


def test_no_mailing_is_approved_while_the_business_has_no_address_of_its_own(planned):
    ready, waves = planned
    shown = preview_audience(waves[0]).state_hash
    with _refused("no_seed"):
        approve_mailing(ready.campaign_id, waves[0], OWNER, shown)
    assert [m.status for m in campaign_mailings(ready.campaign_id)] == ["draft"] * 3

    ensure_seed_contacts([SEED], ready.business_id)
    approve_mailing(ready.campaign_id, waves[0], OWNER, preview_audience(waves[0]).state_hash)
    assert campaign_mailings(ready.campaign_id)[0].status == "approved"


def test_another_business_s_own_address_does_not_count(planned):
    from tests.landing_helpers import new_business

    ready, waves = planned
    ensure_seed_contacts([SEED], new_business("Bolt Electric", "bolt"))
    with _refused("no_seed"):
        approve_mailing(ready.campaign_id, waves[0], OWNER, preview_audience(waves[0]).state_hash)


# --- after the stage check ------------------------------------------------------------------


def test_a_check_that_ran_and_could_not_check_every_address_is_decided(planned, client):
    """The owner paid for the check; an address the post office could not answer for
    stays unchecked, and that must not read as the check never having been run."""
    ready, _ = planned
    _show_card(client, ready.campaign_id)
    assert _code(_ask(ready.campaign_id)) == "check_not_decided"
    start_job_inline(
        ready.campaign_id, "address_check",
        lambda: {"checked": 4, "could_not_be_checked": 2}, OWNER, 24,
    )
    assert not _ask(ready.campaign_id).is_error


def test_a_check_that_failed_is_not_a_decision(planned, client):
    ready, _ = planned
    _show_card(client, ready.campaign_id)

    def fails() -> dict[str, int]:
        raise RuntimeError("the post office did not answer")

    start_job_inline(ready.campaign_id, "address_check", fails, OWNER, 24)
    assert _code(_ask(ready.campaign_id)) == "check_not_decided"
