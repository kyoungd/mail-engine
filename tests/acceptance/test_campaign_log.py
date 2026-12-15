"""Stage 14 gate (implementation-plan.md 14.1): THE RECORD OF A CAMPAIGN.

Every tool the guide runs, every sign-off of the owner, a warning gone past and a card
loaded over advice leave a row. Rows are only ever added: the database refuses an
update and a delete. One function writes them, and no tool calls it."""

import ast
import warnings
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from domain.errors import ValidationError
from domain.types import ToolCall
from guide.loop import say
from guide.tools import Context, Kind, registry, run_tool
from seams.fakes import FakeModel, FakeReply
from service.campaigns import (
    approve_mailing,
    create_business,
    create_campaign,
    log_action,
    plan_cycle,
    record_fit_check,
    set_response_mode,
)
from service.cards import load_card, write_card
from service.lists import approve_address_check, decline_check
from service.queries import campaign_log
from service.waves import preview_audience
from tests.cycle_helpers import CARD, day, own_address, ready_campaign

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import app  # noqa: E402

OWNER = "owner@example.test"


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    monkeypatch.setenv("ADDRESS_CHECK_COST_CENTS", "4")


def _campaign():
    return create_campaign(create_business("Acme Plumbing", phone="818 555 0142"), "Spring Push")


def _context(campaign_id) -> Context:
    from service.queries import get_campaign

    return Context(
        campaign_id=campaign_id, business_id=get_campaign(campaign_id).business_id,
        piece_cents=87,
    )


def _call(context: Context, name: str, **given):
    return run_tool(registry(), context, ToolCall(id="c1", name=name, input=given))[0]


def _rows(campaign_id) -> list[tuple[str, str]]:
    return [(entry.actor, entry.action) for entry in campaign_log(campaign_id)]


# --- the one writer --------------------------------------------------------------------


def test_rows_are_kept_in_the_order_they_were_written(clean_db):
    campaign_id = _campaign()
    log_action(campaign_id, "guide", "first", {"n": 1})
    log_action(campaign_id, "owner", "second", {"n": 2}, actor_email=OWNER)
    log_action(campaign_id, "system", "third")
    entries = campaign_log(campaign_id)
    assert [(e.actor, e.actor_email, e.action, e.detail) for e in entries] == [
        ("guide", None, "first", {"n": 1}),
        ("owner", OWNER, "second", {"n": 2}),
        ("system", None, "third", {}),
    ]
    assert [e.id for e in entries] == sorted(e.id for e in entries)
    assert all(e.at is not None for e in entries)


def test_an_unknown_actor_and_an_unknown_campaign_are_refused(clean_db):
    from uuid import uuid4

    campaign_id = _campaign()
    with pytest.raises(ValidationError, check=lambda e: e.code == "bad_actor"):
        log_action(campaign_id, "nobody", "first")
    with pytest.raises(ValidationError, check=lambda e: e.code == "no_campaign"):
        log_action(uuid4(), "guide", "first")
    assert campaign_log(campaign_id) == []


def test_one_campaign_s_log_does_not_show_another_s(clean_db):
    one, other = _campaign(), create_campaign(create_business("Bolt Electric"), "Fall Push")
    log_action(one, "guide", "first")
    log_action(other, "guide", "second")
    assert _rows(one) == [("guide", "first")]
    assert _rows(other) == [("guide", "second")]


@pytest.mark.parametrize("change", [
    "update campaign_log set action = 'rewritten'",
    "update campaign_log set detail = '{}'",
    "delete from campaign_log",
])
def test_the_database_refuses_an_update_and_a_delete(clean_db, owner_url, change):
    campaign_id = _campaign()
    log_action(campaign_id, "guide", "first", {"n": 1})
    with psycopg.connect(owner_url) as conn:
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute(change)
    assert [(e.action, e.detail) for e in campaign_log(campaign_id)] == [("first", {"n": 1})]


# --- every tool the guide runs ---------------------------------------------------------


def test_a_tool_that_ran_is_logged_with_its_name_and_its_inputs(clean_db):
    campaign_id = _campaign()
    assert not _call(_context(campaign_id), "set_response_mode", mode="call").is_error
    (entry,) = campaign_log(campaign_id)
    assert (entry.actor, entry.actor_email, entry.action) == ("guide", None, "set_response_mode")
    assert entry.detail == {"input": {"mode": "call"}, "refused": False}


def test_a_refused_tool_is_logged_as_refused_with_the_reason(clean_db):
    campaign_id = _campaign()
    assert _call(_context(campaign_id), "set_response_mode", mode="email").is_error
    (entry,) = campaign_log(campaign_id)
    assert entry.action == "set_response_mode"
    assert entry.detail["refused"] is True and entry.detail["code"] == "bad_response_mode"
    assert "email" in entry.detail["why"] and entry.detail["input"] == {"mode": "email"}


def test_a_tool_that_does_not_exist_is_logged_as_refused(clean_db):
    campaign_id = _campaign()
    assert _call(_context(campaign_id), "no_such_tool").is_error
    (entry,) = campaign_log(campaign_id)
    assert (entry.action, entry.detail["refused"], entry.detail["code"]) == (
        "no_such_tool", True, "no_tool",
    )


def test_a_tool_that_only_reads_is_logged_too(clean_db):
    campaign_id = _campaign()
    _call(_context(campaign_id), "get_campaign")
    assert _rows(campaign_id) == [("guide", "get_campaign")]


def test_phones_to_leave_out_are_logged_as_a_count_never_the_numbers(clean_db):
    campaign_id = _campaign()
    _call(
        _context(campaign_id), "fetch_list", categories=["plumbing"], lat=None, lon=None,
        radius_miles=None, postcodes=["91505"], exclude_chains=True,
        exclude_phones=["818 555 0101", "818 555 0102"],
    )
    (entry,) = campaign_log(campaign_id)
    assert entry.detail["input"]["exclude_phones"] == {"count": 2}
    assert "0101" not in str(entry.detail)


def test_a_scripted_conversation_leaves_its_rows_in_order(clean_db):
    campaign_id = _campaign()
    model = FakeModel([
        FakeReply("", [ToolCall(id="c1", name="set_response_mode", input={"mode": "call"})]),
        FakeReply("", [
            ToolCall(id="c2", name="fit_check", input={"worth_cents": 4000}),
            ToolCall(id="c3", name="set_response_mode", input={"mode": "email"}),
        ]),
        FakeReply("", [ToolCall(id="c4", name="record_fit_check", input={
            "worth_cents": 4000, "question": "Does it pay?",
            "warning": "One customer in 46 cards is a lot to ask.",
        })]),
        FakeReply("Recorded."),
    ])
    list(say(campaign_id, "by phone; a customer is worth $40; go on anyway", model))
    entries = campaign_log(campaign_id)
    assert [(e.actor, e.action, e.detail.get("refused")) for e in entries] == [
        ("guide", "set_response_mode", False),
        ("guide", "fit_check", False),
        ("guide", "set_response_mode", True),
        ("owner", "fit_warning_passed", None),
        ("guide", "record_fit_check", False),
    ]
    assert entries[3].detail == {
        "warning": "One customer in 46 cards is a lot to ask.", "worth_cents": 4000,
    }


def test_the_guide_can_read_the_log_and_cannot_write_it(clean_db):
    campaign_id = _campaign()
    log_action(campaign_id, "owner", "address_check_declined", {"list_id": "x"}, actor_email=OWNER)
    tool = next(tool for tool in registry() if tool.name == "read_log")
    assert tool.kind is Kind.LOOK
    assert tool.input_schema["properties"] == {}
    result = _call(_context(campaign_id), "read_log")
    assert not result.is_error
    assert "address_check_declined" in result.content and OWNER in result.content


def test_no_tool_writes_the_log_directly():
    """`run_tool` is the one place in the guide that writes the log. A handler that
    logged for itself could say what it liked about what it did."""
    for module in Path("guide").glob("*.py"):
        tree = ast.parse(module.read_text())
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            names = {
                node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", None)
                for node in ast.walk(function)
                if isinstance(node, ast.Attribute | ast.Name)
            }
            if "log_action" in names:
                assert (module.name, function.name) == ("tools.py", "run_tool")
        assert "campaign_log" not in module.read_text().replace("queries.campaign_log", "")


# --- a warning gone past, and advice ----------------------------------------------------


def test_a_fit_check_with_no_warning_leaves_no_row(clean_db):
    campaign_id = _campaign()
    record_fit_check(campaign_id, 40000, "Does it pay?")
    assert campaign_log(campaign_id) == []


def test_a_card_loaded_over_advice_is_logged_with_the_advice(clean_db, campaigns_root):
    campaign_id = _campaign()
    record_fit_check(campaign_id, 40000, "Does it pay?")
    set_response_mode(campaign_id, "call")
    side = "<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt'>{}</body></html>"
    write_card(
        campaign_id, "small-print", side.format("<h1>A leak will not wait.</h1>"),
        side.format(
            "<p>Call (818) 555-0142 and mention LEAK49</p>"
            "<p style='font-size:9pt'>Lic. 000000</p>"
        ),
        {"size": "6x9", "offer_code": "LEAK49"},
    )
    load_card(campaign_id, "small-print")
    (entry,) = campaign_log(campaign_id)
    assert (entry.actor, entry.action) == ("guide", "loaded_over_advice")
    assert entry.detail == {"card_name": "small-print", "advice": ["type_too_small"]}


def test_a_card_loaded_with_no_advice_leaves_no_row(clean_db, campaigns_root, tmp_path):
    ready = ready_campaign(campaigns_root, tmp_path)
    assert campaign_log(ready.campaign_id) == []


# --- the owner's sign-offs ---------------------------------------------------------------


def test_approving_a_mailing_logs_the_fingerprint_the_count_and_the_price(
    clean_db, campaigns_root, tmp_path
):
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    own_address(ready.business_id)
    shown = preview_audience(waves[0])
    approve_mailing(ready.campaign_id, waves[0], OWNER, shown.state_hash)
    (entry,) = campaign_log(ready.campaign_id)
    assert (entry.actor, entry.actor_email, entry.action) == ("owner", OWNER, "mailing_approved")
    assert entry.detail == {
        "wave_id": str(waves[0]), "fingerprint": shown.state_hash, "count": 7,
        "price_cents": 87, "total_cents": 7 * 87,
    }


def test_a_refused_approval_leaves_no_row(clean_db, campaigns_root, tmp_path):
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    with pytest.raises(ValidationError):
        approve_mailing(ready.campaign_id, waves[0], OWNER, "not-the-fingerprint")
    assert campaign_log(ready.campaign_id) == []


def test_the_address_check_s_two_answers_are_logged(clean_db, campaigns_root, tmp_path):
    ready = ready_campaign(campaigns_root, tmp_path)
    decline_check(ready.campaign_id, ready.list_id, OWNER)
    approve_address_check(ready.campaign_id, ready.list_id, 6, OWNER)
    assert [(e.actor, e.actor_email, e.action, e.detail) for e in campaign_log(ready.campaign_id)] == [
        ("owner", OWNER, "address_check_declined", {"list_id": str(ready.list_id)}),
        ("owner", OWNER, "address_check_approved",
         {"list_id": str(ready.list_id), "count": 6, "cost_cents": 24}),
    ]


def test_the_sign_off_buttons_log_the_signed_in_address(clean_db, campaigns_root, tmp_path):
    from seams.fakes import FakePrintApi
    from web.api import _proof_client

    app.dependency_overrides[_proof_client] = lambda: FakePrintApi()
    client = TestClient(app, follow_redirects=False)
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    own_address(ready.business_id)
    base = f"/campaigns/{ready.campaign_id}"
    assert client.post(f"{base}/check/{ready.list_id}/decline").status_code == 303
    assert client.post(
        f"{base}/approve/{waves[0]}", data={"state_hash": preview_audience(waves[0]).state_hash}
    ).status_code == 303
    app.dependency_overrides.pop(_proof_client, None)
    assert [(e.actor, e.actor_email, e.action) for e in campaign_log(ready.campaign_id)] == [
        ("owner", OWNER, "address_check_declined"),
        ("owner", OWNER, "mailing_approved"),
    ]


# --- after the stage check ----------------------------------------------------------------


def test_the_approval_and_its_row_are_one_act(clean_db, campaigns_root, tmp_path, monkeypatch):
    """A row that could not be written leaves the mailing a draft: there is never an
    approved mailing with nothing in the record."""
    import service.campaigns as campaigns
    from service.queries import campaign_mailings

    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    own_address(ready.business_id)

    def broken(*args, **kwargs):
        raise RuntimeError("the log could not be written")

    monkeypatch.setattr(campaigns, "log_action", broken)
    with pytest.raises(RuntimeError):
        approve_mailing(ready.campaign_id, waves[0], OWNER, preview_audience(waves[0]).state_hash)
    assert [m.status for m in campaign_mailings(ready.campaign_id)] == ["draft", "draft", "draft"]


def test_a_tool_that_crashes_is_logged_before_the_crash_goes_on(clean_db):
    from guide.tools import Output, Tool

    def broken(context: Context, given: dict) -> Output:
        raise RuntimeError("something nobody expected")

    campaign_id = _campaign()
    tools = [Tool("broken", "broken", {"type": "object", "properties": {}}, Kind.MAKE, broken)]
    with pytest.raises(RuntimeError):
        run_tool(tools, _context(campaign_id), ToolCall(id="c1", name="broken", input={}))
    (entry,) = campaign_log(campaign_id)
    assert (entry.action, entry.detail["refused"], entry.detail["code"]) == (
        "broken", True, "crashed",
    )
    assert "something nobody expected" not in str(entry.detail)


def test_the_address_check_button_logs_the_signed_in_address(clean_db, campaigns_root, tmp_path):
    from seams.fakes import FakeVerifier
    from web.api import _address_verifier, _job_starter
    from web.background import start_job_inline

    app.dependency_overrides[_address_verifier] = lambda: FakeVerifier()
    app.dependency_overrides[_job_starter] = lambda: start_job_inline
    client = TestClient(app, follow_redirects=False)
    ready = ready_campaign(campaigns_root, tmp_path)
    response = client.post(
        f"/campaigns/{ready.campaign_id}/check/{ready.list_id}", data={"count": "6"}
    )
    app.dependency_overrides.clear()
    assert response.status_code == 303
    (entry,) = campaign_log(ready.campaign_id)
    assert (entry.actor, entry.actor_email, entry.action) == (
        "owner", OWNER, "address_check_approved",
    )
    assert entry.detail == {"list_id": str(ready.list_id), "count": 6, "cost_cents": 24}
