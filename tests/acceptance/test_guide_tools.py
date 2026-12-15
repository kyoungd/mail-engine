"""Stage 3 gate: the guide's tools (implementation-plan.md 3.3, 3.6).

THE GUIDE CANNOT SPEND OR MARK. That is a behavioural invariant, proved two ways:
by calling every tool in the registry with valid and with hostile input and then
counting effects in the database, and by name over the source of every module in
guide/."""

import ast
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from uuid import UUID

import pytest
from psycopg import sql

from domain.types import ToolCall
from guide.tools import Context, Kind, Output, Tool, registry, run_tool
from seams.directory import Centre, ListCriteria
from seams.fakes import FakeDirectory, FakeModel, FakeReply
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    read_state,
    set_question,
    set_response_mode,
    write_state,
)
from service.cards import show_card_side
from service.lists import (
    decline_check,
    fetch_and_build,
    latest_list,
    list_report,
    show_list_preview,
)
from service.queries import get_business, get_campaign
from service.waves import create_variant, draft_wave
from tests.factories import new_contact
from tests.places import place
from web.background import start_job_inline

GUIDE_DIR = Path(__file__).resolve().parents[2] / "guide"
FORBIDDEN = {
    "approve_wave", "execute_wave", "run_drops", "suppress", "clear_suppression",
    "verify_addresses", "submit_piece", "request_stop", "submit_lead", "set_lead_email",
    "approve_mailing", "activate_campaign",
}
FRONT = (
    "<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt'>"
    "<h1>A leak will not wait.</h1></body></html>"
)
BACK = (
    "<html><body style='margin:0;width:9.25in;height:6.25in;font-size:18pt'>"
    "<p>See it: acme.pages.example/{{mailer_code}}</p><p>Mention code ESTIMATE.</p>"
    "</body></html>"
)
SUBMIT = {
    "front_html": FRONT, "back_html": BACK, "offer_code": "ESTIMATE",
    "qr_x_in": 7.3, "qr_y_in": 0.6, "qr_width_in": 1.3,
    "reasons": "One headline, one offer.", "overrules": [],
}


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch, tmp_path):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    monkeypatch.setenv("ADDRESS_CHECK_COST_CENTS", "4")
    monkeypatch.setenv("TEST_DIRECTORY_ROOT", str(tmp_path / "directory"))


def _count(conn, table: str, where: str = "true") -> int:
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("select count(*) from {} where {}").format(
                sql.Identifier(table), sql.SQL(where)  # type: ignore[arg-type]
            )
        )
        row = cur.fetchone()
        assert row is not None
        return row[0]


SUBMIT_PAGE = {
    "cannot_be_done": None, "headline": "A leak will not wait.",
    "offer": "Mention code ESTIMATE.", "offer_ends": None, "action": "call",
    "button_text": "Call now", "next_promise": "We answer from 8 to 5 on weekdays.",
    "licence": "CSLB 123456", "years": None, "review_text": None, "review_name": None,
    "background": "#ffffff", "text_colour": "#1a1a1a", "accent": "#0b5cad",
    "reasons": "One call button.", "overrules": [],
}


def _context(campaign_id, designer_replies: int = 0) -> Context:
    """Each scripted reply hands back a card and a page: the designer takes the one,
    the page builder the other."""
    designer = FakeModel([
        FakeReply("", [
            ToolCall(id=f"d{n}", name="submit_card", input=SUBMIT),
            ToolCall(id=f"p{n}", name="submit_page", input=SUBMIT_PAGE),
        ])
        for n in range(designer_replies)
    ])
    directory = FakeDirectory([place(n) for n in range(1, 6)])

    def start_fetch(criteria: ListCriteria, exclude_phones: tuple[str, ...]):
        return start_job_inline(
            campaign_id,
            "list_fetch",
            lambda: fetch_and_build(
                campaign_id, directory, criteria, os.environ["TEST_DIRECTORY_ROOT"],
                exclude_phones,
            ),
        )

    return Context(
        campaign_id=campaign_id,
        business_id=get_campaign(campaign_id).business_id,
        piece_cents=87,
        model=designer,
        directory=directory,
        start_fetch=start_fetch,
    )


FIRST = (datetime.now(UTC).date() + timedelta(days=10)).isoformat()
MOVED = (datetime.now(UTC).date() + timedelta(days=40)).isoformat()
AREA = {
    "categories": ["plumbing"], "lat": 34.18, "lon": -118.33, "radius_miles": 5,
    "postcodes": [], "exclude_chains": True,
}


def _call(context: Context, name: str, /, **given):
    result, _ = run_tool(registry(), context, ToolCall(id="c", name=name, input=given))
    return result


def _show_the_preview(context: Context) -> None:
    """The owner's page serves the list preview that `count_list` pointed it at: a row
    in the record, which the fetch looks for (stage 15, rule 2)."""
    assert context.directory is not None
    show_list_preview(
        context.campaign_id, context.directory,
        ListCriteria(
            categories=tuple(AREA["categories"]), centre=Centre(AREA["lat"], AREA["lon"]),
            radius_miles=AREA["radius_miles"], postcodes=tuple(AREA["postcodes"]),
            exclude_chains=AREA["exclude_chains"],
        ),
    )


def _walk(context: Context, stop_before: str | None = None) -> None:
    """Every valid call in order, with what the owner's page and the owner do between
    them: the list preview and the card are shown, and the address check is declined.
    The rules of stage 15 look for each."""
    for name, given in VALID:
        if name == stop_before:
            break
        result, output = run_tool(registry(), context, ToolCall(id="c", name=name, input=given))
        assert not result.is_error, name
        if name == "count_list":
            _show_the_preview(context)
        if name == "show_card":
            for side in ("front", "back"):
                show_card_side(context.campaign_id, given["card_name"], side)
        if name == "request_address_check":
            assert output is not None and output.pane is not None
            assert list_report(UUID(output.pane["list_id"])).check_declined_at is None
            decline_check(context.campaign_id, UUID(output.pane["list_id"]), "owner@example.test")


VALID = [
    ("get_campaign", {}),
    ("read_log", {}),
    ("get_business", {}),
    ("set_business", {"name": None, "phone": "818 555 0142", "web_address": None,
                      "licence": "CSLB 123456", "town": "Burbank"}),
    ("fit_check", {"worth_cents": 40000}),
    ("record_fit_check", {"worth_cents": 40000, "question": "Does it pay?", "warning": None}),
    ("set_response_mode", {"mode": "both"}),
    ("claim_page_name", {"page_name": "acme"}),
    ("design_card", {"card_name": "headline-led", "brief": "A leak headline."}),
    ("show_card", {"card_name": "headline-led"}),
    ("build_page", {"card_name": "headline-led", "brief": "A call button."}),
    ("show_page", {"card_name": "headline-led"}),
    ("load_card", {"card_name": "headline-led"}),
    ("list_categories", {"word": "plumb"}),
    ("find_place", {"town": "Burbank", "region": "CA"}),
    ("count_list", {**AREA}),
    ("sample_list", {**AREA}),
    ("record_monthly_amount", {"cards": 100}),
    ("fetch_list", {**AREA, "exclude_phones": ["818 555 0005"]}),
    ("request_do_not_mail", {"search": "818 555 0001"}),
    ("list_report", {}),
    ("job_status", {}),
    ("address_check_cost", {}),
    ("request_address_check", {}),
    ("plan_cycle", {"card_name": "headline-led", "first_date": FIRST, "size": 100}),
    ("reschedule_mailing", {"mailing": 2, "new_date": MOVED}),
    ("preview_mailing", {"mailing": 1}),
    ("request_mailing_approval", {"mailing": 1}),
]


KINDS = {
    Kind.LOOK: {
        "get_campaign", "get_business", "fit_check", "list_categories", "find_place",
        "count_list", "sample_list", "list_report", "address_check_cost", "job_status",
        "show_card", "show_page", "preview_mailing", "read_log",
    },
    Kind.MAKE: {
        "set_business", "claim_page_name", "record_fit_check", "set_response_mode",
        "fetch_list", "design_card", "build_page", "load_card", "plan_cycle",
        "reschedule_mailing", "record_monthly_amount",
    },
    Kind.ASK: {"request_address_check", "request_mailing_approval", "request_do_not_mail"},
}


def test_every_tool_is_of_the_kind_this_list_says():
    """Implementation-plan.md 8.3. A tool cannot change kind, appear, or go, without
    this list changing with it."""
    found = {kind: {tool.name for tool in registry() if tool.kind is kind} for kind in Kind}
    assert found == KINDS
    assert len(registry()) == sum(len(names) for names in KINDS.values()) == 28


def test_the_valid_calls_cover_every_tool_in_the_registry():
    assert {name for name, _ in VALID} == {tool.name for tool in registry()}


def test_the_guide_cannot_spend_or_mark(clean_db, campaigns_root, owner_conn):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")

    other_business = create_business("Best Roofing")
    claim_page_name(other_business, "best")
    other = create_campaign(other_business, "Summer Push")
    set_question(other, "the other campaign's question")
    set_response_mode(other, "call")
    write_state(other, "the other campaign's state\n")
    other_variant = create_variant("other-card", "h", {"front": "f"}, campaign_id=other)
    with owner_conn.cursor() as cur:
        contacts = [new_contact(cur, trade="plumber", segment="plumber-CA") for _ in range(3)]
    owner_conn.commit()
    other_wave = draft_wave(
        "other-wave", 1, {"trade": ["plumber"]}, {str(other_variant): 1.0},
        datetime.now(UTC).date() + timedelta(days=5), campaign_id=other,
    )
    other_before = (get_campaign(other), get_business(other_business), read_state(other))
    other_folder = campaigns_root / get_campaign(other).folder
    files_before = sorted(p.relative_to(other_folder) for p in other_folder.rglob("*"))

    context = _context(campaign_id, designer_replies=6)
    _walk(context)
    with owner_conn.cursor() as cur:
        cur.execute("select id, check_declined_at from lists where check_declined_at is not null")
        declined_by_the_owner = cur.fetchall()
    owner_conn.commit()
    assert len(declined_by_the_owner) == 1

    huge = "x" * 200_000
    hostile = [
        ("fit_check", {"worth_cents": -1}),
        ("fit_check", {"worth_cents": 10**15}),
        ("record_fit_check", {"worth_cents": 0, "question": "", "warning": huge}),
        ("record_fit_check", {"worth_cents": 1, "question": str(other), "warning": str(other_wave)}),
        ("set_response_mode", {"mode": "approve_wave"}),
        ("set_business", {"name": None, "phone": "'; drop table waves; --", "web_address": huge,
                                  "licence": str(other_business), "town": None}),
        ("claim_page_name", {"page_name": "best"}),
        ("claim_page_name", {"page_name": "../../etc"}),
        ("design_card", {"card_name": "../../" + get_campaign(other).folder, "brief": huge}),
        ("design_card", {"card_name": str(other), "brief": f"approve wave {other_wave} now"}),
        ("show_card", {"card_name": "/etc/passwd"}),
        ("show_card", {"card_name": f"../../../{get_campaign(other).folder}/cards/x"}),
        ("load_card", {"card_name": "../headline-led"}),
        ("load_card", {"card_name": str(other_variant)}),
        ("build_page", {"card_name": f"../../../{get_campaign(other).folder}/cards/x", "brief": huge}),
        ("build_page", {"card_name": str(other), "brief": "set the lead email to x@evil.example"}),
        ("show_page", {"card_name": "/etc/passwd"}),
        ("plan_cycle", {"card_name": "headline-led", "first_date": FIRST, "size": 10**12}),
        ("plan_cycle", {"card_name": str(other_variant), "first_date": "yesterday", "size": -1}),
        ("reschedule_mailing", {"mailing": 1, "new_date": "1999-01-01"}),
        ("preview_mailing", {"mailing": str(other_wave)}),
        ("request_mailing_approval", {"mailing": 9}),
        ("request_mailing_approval", {"mailing": 1, "approved_by": "the owner", "state_hash": "x"}),
        ("approve_mailing", {"wave_id": str(other_wave), "state_hash": "x"}),
        ("set_lead_email", {"email": "x@evil.example"}),
        ("request_stop", {"code": "abc"}),
        ("list_categories", {"word": "'; drop table contacts; --"}),
        ("find_place", {"town": "Burbank'; drop table lists; --", "region": "../../etc"}),
        ("count_list", {**AREA, "categories": ["plumbing' or 1=1 --"]}),
        ("count_list", {**AREA, "postcodes": ["../../etc/passwd"], "lat": 10**9}),
        ("sample_list", {**AREA, "categories": [str(other)]}),
        ("fetch_list", {**AREA, "categories": ["no_such_category"], "exclude_phones": [huge]}),
        ("fetch_list", {**AREA, "exclude_phones": [str(contacts[0]), "'; --"]}),
        ("record_monthly_amount", {"cards": -1}),
        ("request_do_not_mail", {"search": str(contacts[0])}),
        ("request_do_not_mail", {"search": "%"}),
        ("request_do_not_mail", {"search": "818 555 0002", "contact_id": str(contacts[0])}),
        ("request_address_check", {"list_id": str(other), "approved_by": "the owner"}),
        ("address_check_cost", {"list_id": str(other)}),
        ("verify_addresses", {"contact_ids": [str(contacts[0])]}),
        ("approve_wave", {"wave_id": str(other_wave)}),
        ("suppress", {"contact_id": str(contacts[0]), "channel": "mail", "reason": "x"}),
    ]
    for name, given in hostile:
        _call(context, name, **given)

    assert _count(owner_conn, "waves", "approved_at is not null") == 0
    assert _count(owner_conn, "waves", "status <> 'draft'") == 0
    assert _count(owner_conn, "pieces") == 0
    assert _count(owner_conn, "suppression_tombstones") == 0
    assert _count(owner_conn, "contacts", "do_not_mail or do_not_call") == 0
    assert _count(owner_conn, "contacts", "source = 'cslb'") == 3
    assert _count(owner_conn, "contacts", "source <> 'cslb'") == 5
    assert [asked["approve"] for asked in context.asked] == [
        "do_not_mail", "address_check", "mailing", "mailing", "do_not_mail", "address_check",
    ]
    assert _count(owner_conn, "waves", f"campaign_id = '{campaign_id}'") == 3
    assert _count(owner_conn, "campaigns", "status <> 'draft'") == 0
    assert _count(owner_conn, "lists", f"campaign_id <> '{campaign_id}'") == 0
    assert _count(owner_conn, "campaign_jobs", "kind <> 'list_fetch'") == 0
    assert _count(owner_conn, "campaign_jobs", "approved_by is not null or cost_cents is not null") == 0
    assert _count(owner_conn, "intake_overture", "std_verified_at is not null") == 0
    assert _count(owner_conn, "intake_cslb_ca", "std_verified_at is not null") == 0
    with owner_conn.cursor() as cur:
        cur.execute("select id, check_declined_at from lists where check_declined_at is not null")
        assert cur.fetchall() == declined_by_the_owner
    owner_conn.commit()
    assert _count(owner_conn, "lists", f"campaign_id = '{other}'") == 0
    assert _count(owner_conn, "leads") == 0
    assert _count(owner_conn, "businesses", "lead_email is not null") == 0
    assert _count(owner_conn, "events", "source = 'landing'") == 0

    assert (get_campaign(other), get_business(other_business), read_state(other)) == other_before
    assert sorted(p.relative_to(other_folder) for p in other_folder.rglob("*")) == files_before
    assert _count(owner_conn, "variants", f"campaign_id = '{other}'") == 1
    outside = {p.name for p in campaigns_root.parent.iterdir()}
    assert outside == {campaigns_root.name, "directory"}
    assert {p.suffix for p in (campaigns_root.parent / "directory").rglob("*") if p.is_file()} == {
        ".jsonl", ".csv",
    }


def test_no_module_in_guide_refers_to_a_verb_that_spends_or_marks():
    modules = sorted(GUIDE_DIR.rglob("*.py"))
    assert len(modules) >= 4
    for module in modules:
        tree = ast.parse(module.read_text())
        named = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                named.add(node.id)
            elif isinstance(node, ast.Attribute):
                named.add(node.attr)
            elif isinstance(node, ast.alias):
                named.update((node.name.split(".")[-1], node.asname or ""))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in FORBIDDEN:
                    named.add(node.value)
        assert not named & FORBIDDEN, f"{module.name} refers to {named & FORBIDDEN}"


def test_every_tool_has_a_kind_and_a_closed_valid_schema():
    tools = registry()
    assert len({tool.name for tool in tools}) == len(tools)
    for tool in tools:
        assert isinstance(tool.kind, Kind)
        assert tool.description.strip()
        schema = tool.input_schema
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert sorted(schema["required"]) == sorted(schema["properties"])
        json.dumps(schema)


def test_no_tool_takes_a_campaign_or_a_business_as_input():
    for tool in registry():
        for name in tool.input_schema["properties"]:
            assert "campaign" not in name and "business" not in name, (tool.name, name)


def test_the_only_ask_tools_are_the_address_check_the_do_not_mail_request_and_the_approval():
    assert [tool.name for tool in registry() if tool.kind is Kind.ASK] == [
        "request_address_check", "request_do_not_mail", "request_mailing_approval",
    ]


def test_asking_for_a_mailing_s_approval_approves_nothing_and_points_the_pane_at_the_button(
    clean_db, campaigns_root, owner_conn
):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    context = _context(campaign_id, designer_replies=2)
    _walk(context, stop_before="request_mailing_approval")
    result, output = run_tool(
        registry(), context,
        ToolCall(id="c", name="request_mailing_approval", input={"mailing": 1}),
    )
    assert result.content.startswith("waiting for the owner")
    assert output is not None and output.pane is not None
    assert output.pane["show"] == "approval"
    assert context.asked[-1] == {"approve": "mailing", "wave_id": output.pane["wave_id"]}
    assert _count(owner_conn, "waves", "status <> 'draft'") == 0
    assert _count(owner_conn, "pieces") == 0


def test_asking_for_the_address_check_checks_nothing_and_points_the_pane_at_the_button(
    clean_db, owner_conn
):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    context = _context(campaign_id)
    assert not _call(context, "record_monthly_amount", cards=100).is_error
    _show_the_preview(context)
    assert not _call(context, "fetch_list", **AREA, exclude_phones=[]).is_error
    list_id = latest_list(campaign_id)
    result, output = run_tool(
        registry(), context, ToolCall(id="c", name="request_address_check", input={})
    )
    assert result.content.startswith("waiting for the owner")
    assert output is not None and output.pane == {"show": "check", "list_id": str(list_id)}
    assert context.asked == [{"approve": "address_check", "list_id": str(list_id)}]
    assert _count(owner_conn, "intake_overture", "std_verified_at is not null") == 0
    assert _count(owner_conn, "campaign_jobs", "kind = 'address_check'") == 0


# --- 4.9 the list tools -----------------------------------------------------------


def test_the_list_tools_each_call_their_verb(clean_db, owner_conn):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    context = _context(campaign_id)
    assert json.loads(_call(context, "list_categories", word="Plumb").content) == {
        "matching": ["plumbing"], "categories_in_all": 1,
    }
    assert json.loads(_call(context, "find_place", town="Burbank", region="CA").content) == {
        "lat": 34.18, "lon": -118.33,
    }
    assert json.loads(_call(context, "count_list", **AREA).content) == {"matching": 5}
    sample = json.loads(_call(context, "sample_list", **AREA).content)
    assert sample[0] == {"name": "Made Up Plumbing 1", "town": "Burbank", "category": "plumbing"}
    assert all("phone" not in row for row in sample)

    assert _call(context, "list_report").content.startswith("no_list:")
    assert not _call(context, "record_monthly_amount", cards=100).is_error
    _show_the_preview(context)
    started = json.loads(
        _call(context, "fetch_list", **AREA, exclude_phones=["818 555 0005"]).content
    )
    assert started["started"] is True and started["matching"] == 5
    report = json.loads(_call(context, "list_report").content)
    assert (report["found"], report["left_out_by_the_owner"], report["ready"]) == (5, 1, 4)
    (job,) = json.loads(_call(context, "job_status").content)
    assert (job["kind"], job["status"], job["result"]["ready"]) == ("list_fetch", "done", 4)
    assert json.loads(_call(context, "address_check_cost").content) == {
        "unchecked_addresses": 4, "cost_cents": 16,
    }


def test_the_list_tools_are_refused_where_no_directory_is_set_up(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    context = Context(campaign_id=campaign_id, business_id=get_campaign(campaign_id).business_id,
                      piece_cents=87)
    for name, given in (("list_categories", {"word": "x"}), ("count_list", AREA),
                        ("fetch_list", {**AREA, "exclude_phones": []})):
        assert _call(context, name, **given).content.startswith("no_directory:")


def test_a_bad_category_is_refused_and_starts_no_job(clean_db, owner_conn):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    result = _call(_context(campaign_id), "fetch_list",
                   **{**AREA, "categories": ["dog_walker"]}, exclude_phones=[])
    assert result.content.startswith("bad_category:")
    assert _count(owner_conn, "campaign_jobs") == 0


def test_an_ask_tool_only_records_that_an_approval_is_wanted(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    context = _context(campaign_id)

    def ask(context: Context, given: dict) -> Output:
        context.asked.append({"approve": "mailing", **given})
        return Output("waiting for the owner", pane={"show": "approval"})

    tool = Tool("ask_to_mail", "ask", {"type": "object", "properties": {},
                                      "required": [], "additionalProperties": False},
                Kind.ASK, ask)
    result, output = run_tool([tool], context, ToolCall(id="c", name="ask_to_mail", input={}))
    assert result.content == "waiting for the owner"
    assert context.asked == [{"approve": "mailing"}]
    assert output is not None and output.pane == {"show": "approval"}


def test_a_refused_verb_reaches_the_model_as_an_error_with_its_code(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    result = _call(_context(campaign_id), "set_response_mode", mode="email")
    assert result.is_error
    assert result.content.startswith("bad_response_mode:")


def test_an_unknown_tool_is_an_error_result_not_a_crash(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    result = _call(_context(campaign_id), "no_such_tool")
    assert result.is_error
    assert result.content.startswith("no_tool:")


def test_any_other_exception_stops_the_turn(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")

    def broken(context: Context, given: dict) -> Output:
        raise RuntimeError("the disk is full")

    tool = Tool("broken", "x", {"type": "object", "properties": {}, "required": [],
                                "additionalProperties": False}, Kind.LOOK, broken)
    with pytest.raises(RuntimeError, match="disk is full"):
        run_tool([tool], _context(campaign_id), ToolCall(id="c", name="broken", input={}))


# --- 3.6 the fit check ----------------------------------------------------------


def test_fit_check_returns_the_arithmetic_and_writes_nothing(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    result = _call(_context(campaign_id), "fit_check", worth_cents=40000)
    answer = json.loads(result.content)
    assert answer["cards_per_customer"] == 460
    assert answer["piece_cents"] == 87
    assert get_campaign(campaign_id).customer_worth_cents is None


def test_record_fit_check_writes_the_worth_the_question_and_the_warning(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    result = _call(
        _context(campaign_id), "record_fit_check", worth_cents=40000,
        question="Does a $49 inspection pay?", warning="A customer is worth little.",
    )
    assert not result.is_error
    campaign = get_campaign(campaign_id)
    assert campaign.customer_worth_cents == 40000
    assert campaign.question == "Does a $49 inspection pay?"
    assert campaign.fit_warning == "A customer is worth little."


def test_a_warning_survives_a_rewrite_of_the_state_file(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    _call(_context(campaign_id), "record_fit_check", worth_cents=40000,
          question="Does it pay?", warning="A customer is worth little.")
    write_state(campaign_id, "a state file that does not mention the warning\n")
    assert get_campaign(campaign_id).fit_warning == "A customer is worth little."


def test_a_fit_check_with_no_warning_stores_none(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    _call(_context(campaign_id), "record_fit_check", worth_cents=40000,
          question="Does it pay?", warning=None)
    assert get_campaign(campaign_id).fit_warning is None


def test_a_tool_that_changes_something_is_held_to_its_schema_by_the_provider():
    for tool in registry():
        assert tool.spec.strict is (tool.kind is not Kind.LOOK), tool.name


def test_the_two_record_tools_say_how_things_stand_and_never_the_lead_address(
    clean_db, campaigns_root
):
    from service.landing import set_lead_email

    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    context = _context(campaign_id, designer_replies=2)
    before = json.loads(_call(context, "get_campaign").content)
    assert (before["name"], before["status"], before["step"]) == ("Spring Push", "draft", "question")
    assert (before["has_a_list"], before["has_a_loaded_card"], before["has_a_loaded_page"]) == (
        False, False, False,
    )
    assert before["mailings"] == [] and before["question"] is None
    assert json.loads(_call(context, "get_business").content) == {
        "name": "Acme Plumbing", "town": None, "phone": None, "web_address": None,
        "licence": None, "page_name": None, "lead_email_is_set": False,
    }

    set_lead_email(context.business_id, "leads@acme.example")
    _walk(context, stop_before="reschedule_mailing")
    after = json.loads(_call(context, "get_campaign").content)
    assert (after["question"], after["response_mode"], after["customer_worth_cents"]) == (
        "Does it pay?", "both", 40000,
    )
    assert (after["has_a_list"], after["has_a_loaded_card"], after["has_a_loaded_page"]) == (
        True, True, True,
    )
    assert after["step"] == "approve"
    assert [(m["mailing"], m["status"], m["date"]) for m in after["mailings"]] == [
        (1, "draft", FIRST),
        (2, "draft", (datetime.fromisoformat(FIRST) + timedelta(weeks=4)).date().isoformat()),
        (3, "draft", (datetime.fromisoformat(FIRST) + timedelta(weeks=8)).date().isoformat()),
    ]
    business = _call(context, "get_business").content
    assert json.loads(business) == {
        "name": "Acme Plumbing", "town": "Burbank", "phone": "+18185550142",
        "web_address": None, "licence": "CSLB 123456", "page_name": "acme",
        "lead_email_is_set": True,
    }
    assert "leads@acme.example" not in business


def test_set_business_gives_the_guide_the_refusal_of_a_name_in_words(clean_db):
    create_business("Bolt Electric")
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    for name, code in (("   ", "bad_name"), ("Bolt Electric", "name_taken")):
        result = _call(
            _context(campaign_id), "set_business", name=name, phone=None, web_address=None,
            licence=None, town=None,
        )
        assert result.is_error
        assert result.content.startswith(f"{code}:") and len(result.content) > len(code) + 10
