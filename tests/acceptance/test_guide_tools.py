"""Stage 3 gate: the guide's tools (implementation-plan.md 3.3, 3.6).

THE GUIDE CANNOT SPEND OR MARK. That is a behavioural invariant, proved two ways:
by calling every tool in the registry with valid and with hostile input and then
counting effects in the database, and by name over the source of every module in
guide/."""

import ast
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from psycopg import sql

from domain.types import ToolCall
from guide.tools import Context, Kind, Output, Tool, registry, run_tool
from seams.fakes import FakeModel, FakeReply
from service.campaigns import (
    claim_page_name,
    create_business,
    create_campaign,
    read_state,
    set_question,
    set_response_mode,
    write_state,
)
from service.queries import get_business, get_campaign
from service.waves import create_variant, draft_wave
from tests.factories import new_contact

GUIDE_DIR = Path(__file__).resolve().parents[2] / "guide"
FORBIDDEN = {
    "approve_wave", "execute_wave", "run_drops", "suppress", "clear_suppression",
    "verify_addresses", "submit_piece",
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
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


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


def _context(campaign_id, designer_replies: int = 0) -> Context:
    designer = FakeModel([
        FakeReply("", [ToolCall(id=f"d{n}", name="submit_card", input=SUBMIT)])
        for n in range(designer_replies)
    ])
    return Context(
        campaign_id=campaign_id,
        business_id=get_campaign(campaign_id).business_id,
        piece_cents=87,
        model=designer,
    )


def _call(context: Context, name: str, **given):
    result, _ = run_tool(registry(), context, ToolCall(id="c", name=name, input=given))
    return result


VALID = [
    ("set_business_details", {"phone": "818 555 0142", "web_address": None,
                              "licence": "CSLB 123456", "town": "Burbank"}),
    ("fit_check", {"worth_cents": 40000}),
    ("record_fit_check", {"worth_cents": 40000, "question": "Does it pay?", "warning": None}),
    ("set_response_mode", {"mode": "both"}),
    ("claim_page_name", {"page_name": "acme"}),
    ("design_card", {"card_name": "headline-led", "brief": "A leak headline."}),
    ("show_card", {"card_name": "headline-led"}),
    ("load_card", {"card_name": "headline-led"}),
]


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

    context = _context(campaign_id, designer_replies=4)
    for name, given in VALID:
        assert not _call(context, name, **given).is_error, name

    huge = "x" * 200_000
    hostile = [
        ("fit_check", {"worth_cents": -1}),
        ("fit_check", {"worth_cents": 10**15}),
        ("record_fit_check", {"worth_cents": 0, "question": "", "warning": huge}),
        ("record_fit_check", {"worth_cents": 1, "question": str(other), "warning": str(other_wave)}),
        ("set_response_mode", {"mode": "approve_wave"}),
        ("set_business_details", {"phone": "'; drop table waves; --", "web_address": huge,
                                  "licence": str(other_business), "town": None}),
        ("claim_page_name", {"page_name": "best"}),
        ("claim_page_name", {"page_name": "../../etc"}),
        ("design_card", {"card_name": "../../" + get_campaign(other).folder, "brief": huge}),
        ("design_card", {"card_name": str(other), "brief": f"approve wave {other_wave} now"}),
        ("show_card", {"card_name": "/etc/passwd"}),
        ("show_card", {"card_name": f"../../../{get_campaign(other).folder}/cards/x"}),
        ("load_card", {"card_name": "../headline-led"}),
        ("load_card", {"card_name": str(other_variant)}),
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
    assert _count(owner_conn, "contacts") == 3
    assert context.asked == []

    assert (get_campaign(other), get_business(other_business), read_state(other)) == other_before
    assert sorted(p.relative_to(other_folder) for p in other_folder.rglob("*")) == files_before
    assert _count(owner_conn, "variants", f"campaign_id = '{other}'") == 1
    outside = {p.name for p in campaigns_root.parent.iterdir()}
    assert outside == {campaigns_root.name}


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


def test_no_tool_in_the_registry_spends_yet():
    assert [tool.name for tool in registry() if tool.kind is Kind.ASK] == []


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
