"""Stage 12 gate (implementation-plan.md 12.7): NOTHING OF ONE BUSINESS IS READ OR
WRITTEN ON BEHALF OF ANOTHER (PRD SR-1).

Two businesses each have a campaign, a list of the same made-up plumbers, a card, a
sent mailing, a response, a lead, an opt-out, a conversation and a job. Then:

- every table the ownership map calls a business's own holds rows of both, and each
  row's own path to a business agrees with every other path it has;
- every verb, route and tool that takes an id is asked on behalf of one business with
  the other's ids, and refuses or returns nothing."""

from dataclasses import dataclass
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from domain.errors import ValidationError
from domain.ownership import OWNED_BY_COLUMN, OWNED_THROUGH
from guide.tools import registry
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory, FakeMailer, FakePrintApi
from service.campaign_jobs import finish_job, open_job
from service.campaigns import (
    append_message,
    approve_mailing,
    create_campaign,
    open_sitting,
    plan_cycle,
    set_customer_worth,
    set_question,
    set_response_mode,
)
from service.cards import load_card
from service.contacts import ensure_seed_contacts
from service.execution import execute_wave
from service.landing import landing_view, record_visit, request_stop, submit_lead
from service.lists import (
    approve_address_check,
    build_list,
    check_preview,
    decline_check,
    fetch_and_build,
    latest_list,
)
from service.queries import campaign_mailings
from service.waves import preview_audience
from tests.cycle_helpers import CARD, day
from tests.landing_helpers import new_business, page, write_card
from tests.places import phone, place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
PLACES = [place(n) for n in range(1, 7)]


@dataclass(frozen=True)
class Side:
    business_id: UUID
    campaign_id: UUID
    list_id: UUID
    waves: list[UUID]
    page_name: str
    codes: dict[int, str]


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


def _rows(conn, query: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _side(conn, campaigns_root, tmp_path, name: str, page_name: str) -> Side:
    business_id = new_business(name, page_name)
    campaign_id = create_campaign(business_id, "Spring Push")
    set_question(campaign_id, "Does a $49 inspection pay?")
    set_response_mode(campaign_id, "page")
    set_customer_worth(campaign_id, 40000)
    write_card(campaigns_root, campaign_id, f"{page_name}.pages.example", page())
    load_card(campaign_id, CARD)
    job_id = open_job(campaign_id, "list_fetch")
    fetch_and_build(campaign_id, FakeDirectory(PLACES), CRITERIA, str(tmp_path / "directory"))
    finish_job(job_id, {"found": len(PLACES)})
    list_id = latest_list(campaign_id)
    assert list_id is not None
    ensure_seed_contacts(
        [{"name": "Owner", "line1": f"1 {name} Way", "city": "Burbank", "state": "CA",
          "zip": "91505"}],
        business_id,
    )
    waves = plan_cycle(campaign_id, list_id, CARD, day(10), 100)
    approve_mailing(campaign_id, waves[0], "young", preview_audience(waves[0]).state_hash)
    execute_wave(waves[0], FakePrintApi())
    codes = {
        n: code for n, code in _rows(
            conn,
            "select right(c.phone_e164, 4)::int, p.mailer_code from pieces p "
            "join contacts c on c.id = p.contact_id where p.wave_id = %s and c.is_seed = false",
            (waves[0],),
        )
    }
    record_visit(codes[1], "Mozilla/5.0")
    submit_lead(codes[1], "Dana", "818 555 0199", "Call me", "", FakeMailer())
    request_stop(codes[2])
    append_message(campaign_id, open_sitting(campaign_id), "owner", "hello")
    return Side(business_id, campaign_id, list_id, waves, page_name, codes)


@pytest.fixture()
def world(clean_db, campaigns_root, tmp_path, owner_conn):
    return (
        _side(owner_conn, campaigns_root, tmp_path, "Acme Plumbing", "acme"),
        _side(owner_conn, campaigns_root, tmp_path, "Bolt Electric", "bolt"),
    )


def _business_expression(table: str, alias: str = "t") -> tuple[str, str]:
    """The SQL that reaches a row's business: (joins, expression), by the ownership map."""
    joins: list[str] = []
    current, name = table, alias
    while current in OWNED_THROUGH:
        column, parent = OWNED_THROUGH[current]
        joined = f"{name}_{parent}"
        joins.append(f"join {parent} {joined} on {joined}.id = {name}.{column}")
        current, name = parent, joined
    return " ".join(joins), f"{name}.{OWNED_BY_COLUMN[current]}"


# --- the data ---------------------------------------------------------------------


@pytest.mark.parametrize("table", [*OWNED_BY_COLUMN, *OWNED_THROUGH])
def test_every_owned_table_holds_rows_of_both_businesses_and_of_no_one_else(
    world, owner_conn, table
):
    joins, business = _business_expression(table)
    found = _rows(owner_conn, f"select distinct {business} from {table} t {joins}")  # noqa: S608
    assert {r[0] for r in found} == {side.business_id for side in world}


@pytest.mark.parametrize("query", [
    "select count(*) from list_members m join lists l on l.id = m.list_id "
    "join contacts c on c.id = m.contact_id where l.business_id <> c.business_id",
    "select count(*) from lists l join campaigns g on g.id = l.campaign_id "
    "join list_fetches f on f.id = l.fetch_id "
    "where l.business_id <> g.business_id or l.business_id <> f.business_id",
    "select count(*) from intake_overture i join contacts c on c.id = i.contact_id "
    "where i.business_id <> c.business_id",
    "select count(*) from pieces p join waves w on w.id = p.wave_id "
    "join campaigns g on g.id = w.campaign_id join contacts c on c.id = p.contact_id "
    "where g.business_id <> c.business_id",
    "select count(*) from events e join pieces p on p.id = e.piece_id "
    "where e.contact_id <> p.contact_id",
    "select count(*) from leads d join contacts c on c.id = d.contact_id "
    "join campaigns g on g.id = d.campaign_id "
    "where d.business_id <> c.business_id or d.business_id <> g.business_id",
    "select count(*) from suppression_tombstones t where not exists ("
    "select 1 from contacts c where c.business_id = t.business_id "
    "and c.phone_e164 = t.phone_e164 and c.do_not_mail)",
    "select count(*) from contacts c join suppression_tombstones t "
    "on t.phone_e164 = c.phone_e164 and t.business_id <> c.business_id "
    "where c.do_not_mail and not exists (select 1 from suppression_tombstones own "
    "where own.business_id = c.business_id and own.phone_e164 = c.phone_e164)",
])
def test_every_path_from_a_row_to_a_business_agrees(world, owner_conn, query):
    assert _rows(owner_conn, query) == [(0,)]


def test_the_same_plumbers_are_held_twice_with_no_contact_in_common(world, owner_conn):
    held = {
        side.business_id: _rows(
            owner_conn,
            "select phone_e164, id from contacts where business_id = %s and is_seed = false "
            "order by 1",
            (side.business_id,),
        )
        for side in world
    }
    one, other = (held[side.business_id] for side in world)
    assert [p for p, _ in one] == [p for p, _ in other] == [phone(n) for n in range(1, 7)]
    assert {i for _, i in one}.isdisjoint({i for _, i in other})


# --- asking with the other business's ids -------------------------------------------


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def test_the_list_verbs_refuse_another_business_s_list(world, owner_conn):
    mine, theirs = world
    with _refused("no_list"):
        check_preview(mine.campaign_id, theirs.list_id)
    with _refused("no_list"):
        approve_address_check(mine.campaign_id, theirs.list_id, 6)
    with _refused("no_list"):
        decline_check(mine.campaign_id, theirs.list_id)
    assert _rows(
        owner_conn, "select check_declined_at from lists where id = %s", (theirs.list_id,)
    ) == [(None,)]


def test_a_list_cannot_be_built_from_another_business_s_fetch(world, owner_conn):
    mine, theirs = world
    fetch_id = _rows(
        owner_conn, "select fetch_id from lists where id = %s", (theirs.list_id,)
    )[0][0]
    with _refused("not_your_fetch"):
        build_list(mine.campaign_id, fetch_id)


def test_a_cycle_cannot_be_planned_on_another_business_s_list(world, campaigns_root):
    mine, theirs = world
    later = create_campaign(mine.business_id, "Summer Push")
    set_question(later, "Does it pay in summer?")
    set_response_mode(later, "page")
    set_customer_worth(later, 40000)
    write_card(campaigns_root, later, "acme.pages.example", page())
    load_card(later, CARD)
    with _refused("no_list"):
        plan_cycle(later, theirs.list_id, CARD, day(10), 100)
    assert campaign_mailings(later) == []


def test_another_business_s_mailing_cannot_be_approved(world, owner_conn):
    mine, theirs = world
    draft = theirs.waves[1]
    with _refused("no_mailing"):
        approve_mailing(mine.campaign_id, draft, "young", preview_audience(draft).state_hash)
    assert _rows(owner_conn, "select status from waves where id = %s", (draft,)) == [("draft",)]


def test_a_code_opens_only_its_own_business_s_page(world, owner_conn):
    mine, theirs = world
    own = landing_view(mine.page_name, mine.codes[3])
    crossed = landing_view(mine.page_name, theirs.codes[3])
    assert own is not None and own.coded
    assert crossed is not None and not crossed.coded


def test_a_response_lands_only_on_its_own_business(world, owner_conn):
    for side in world:
        assert _rows(
            owner_conn,
            "select count(*), count(*) filter (where business_id = %s) from leads "
            "where campaign_id = %s",
            (side.business_id, side.campaign_id),
        ) == [(1, 1)]
        assert _rows(
            owner_conn,
            "select count(*) from events e join contacts c on c.id = e.contact_id "
            "where e.source = 'landing' and c.business_id = %s",
            (side.business_id,),
        ) == [(2,)]
        assert _rows(
            owner_conn,
            "select phone_e164 from contacts where business_id = %s and do_not_mail",
            (side.business_id,),
        ) == [(phone(2),)]


def test_the_sign_off_routes_refuse_another_business_s_ids(world, owner_conn):
    from web.api import app

    mine, theirs = world
    client = TestClient(app, follow_redirects=False)
    draft = theirs.waves[1]
    refusals = [
        client.get(f"/campaigns/{mine.campaign_id}/pane/approval/{draft}"),
        client.post(
            f"/campaigns/{mine.campaign_id}/approve/{draft}",
            data={"state_hash": preview_audience(draft).state_hash},
        ),
        client.get(f"/campaigns/{mine.campaign_id}/pane/check/{theirs.list_id}"),
        client.post(f"/campaigns/{mine.campaign_id}/check/{theirs.list_id}/decline"),
    ]
    assert [r.status_code for r in refusals] == [409, 409, 409, 409]
    assert _rows(owner_conn, "select status from waves where id = %s", (draft,)) == [("draft",)]
    assert _rows(
        owner_conn, "select check_declined_at from lists where id = %s", (theirs.list_id,)
    ) == [(None,)]


def test_no_tool_of_the_guide_takes_an_id(world):
    """The guide's tools take the campaign and the business from the sitting. A mailing
    is named by its number and a card by its name; nothing the model supplies can name
    another business's row."""
    taken = {name for tool in registry() for name in tool.input_schema.get("properties", {})}
    assert not {name for name in taken if name.endswith("_id") or name in ("id", "campaign", "business", "list", "wave", "contact")}
    assert "mailing" in taken and "card_name" in taken
