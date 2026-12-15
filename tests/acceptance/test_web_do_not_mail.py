"""Stage 15 gate (implementation-plan.md 15.3; PRD FR-7): THE OWNER RECORDS A REQUEST
NOT TO BE MAILED.

A reader who phones the business is told to ask it. The guide finds the contact and
puts it in front of the owner; only the owner's button marks it. A mark is only ever
added: nothing here removes one."""

import json
import warnings

import pytest
from fastapi.testclient import TestClient

from domain.types import ToolCall
from guide.tools import Context, Kind, registry, run_tool
from seams.directory import ListCriteria
from seams.fakes import FakeDirectory
from service.campaigns import create_campaign
from service.lists import fetch_and_build
from service.queries import campaign_log
from tests.cycle_helpers import contact_id, ready_campaign
from tests.landing_helpers import new_business
from tests.places import phone, place

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import app  # noqa: E402

OWNER = "owner@example.test"
client = TestClient(app, follow_redirects=False)


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def ready(clean_db, campaigns_root, tmp_path):
    return ready_campaign(campaigns_root, tmp_path)


class _Other:
    def __init__(self, tmp_path):
        self.business_id = new_business("Bolt Electric", "bolt")
        self.campaign_id = create_campaign(self.business_id, "Fall Push")
        fetch_and_build(
            self.campaign_id, FakeDirectory([place(20), place(21)]),
            ListCriteria(("plumbing",), postcodes=("91505",)), str(tmp_path / "other"),
        )


def _q(conn, query: str, params=()) -> list[tuple]:
    with conn.cursor() as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    conn.commit()
    return rows


def _ask(ready, search: str):
    context = Context(campaign_id=ready.campaign_id, business_id=ready.business_id, piece_cents=87)
    result, output = run_tool(
        registry(), context, ToolCall(id="c", name="request_do_not_mail", input={"search": search})
    )
    return result, output, context


def _marked(conn) -> list[tuple]:
    return _q(conn, "select id from contacts where do_not_mail order by id")


# --- the guide finds the contact; it marks nothing -----------------------------------------


def test_the_tool_only_asks(ready):
    tool = next(tool for tool in registry() if tool.name == "request_do_not_mail")
    assert tool.kind is Kind.ASK


@pytest.mark.parametrize("search", [phone(3), "(818) 555-" + phone(3)[-4:], "Made Up Plumbing 3"])
def test_one_match_by_phone_or_by_name_is_put_in_front_of_the_owner(ready, owner_conn, search):
    wanted = contact_id(owner_conn, 3)
    result, output, context = _ask(ready, search)
    assert not result.is_error
    assert output is not None and output.pane == {"show": "do_not_mail", "contact_id": str(wanted)}
    assert context.asked == [{"approve": "do_not_mail", "contact_id": str(wanted)}]
    assert _marked(owner_conn) == []


def test_nobody_found_is_a_refusal_in_words(ready, owner_conn):
    result, output, _ = _ask(ready, "Nobody By This Name")
    assert result.is_error and result.content.startswith("no_contact:") and output is None


def test_several_matches_are_listed_for_the_guide_to_narrow_and_none_is_shown(ready, owner_conn):
    shared = "Made Up"
    result, output, context = _ask(ready, shared)
    found = json.loads(result.content)
    assert not result.is_error and context.asked == []
    assert output is not None and output.pane is None
    assert len(found["matches"]) > 1 and all("phone" not in match for match in found["matches"])
    assert _marked(owner_conn) == []


def test_another_business_s_contact_is_not_found(ready, owner_conn, tmp_path):
    other = _Other(tmp_path)
    result, output, _ = _ask(ready, phone(20))
    assert result.is_error and result.content.startswith("no_contact:") and output is None
    assert not _ask(other, phone(20))[0].is_error


# --- the owner's button -----------------------------------------------------------------------


def test_the_pane_shows_who_and_what_the_mark_does(ready, owner_conn):
    wanted = contact_id(owner_conn, 3)
    pane = client.get(f"/campaigns/{ready.campaign_id}/pane/do-not-mail/{wanted}")
    assert pane.status_code == 200
    assert "Made Up Plumbing 3" in pane.text and "<form" in pane.text
    assert "cannot be undone" in pane.text
    assert _marked(owner_conn) == []


def test_the_button_marks_the_contact_writes_the_tombstone_and_logs_it(ready, owner_conn):
    wanted = contact_id(owner_conn, 3)
    path = f"/campaigns/{ready.campaign_id}/do-not-mail/{wanted}"
    pressed = client.post(path)
    assert pressed.status_code == 303
    assert pressed.headers["location"] == f"/campaigns/{ready.campaign_id}/pane/do-not-mail/{wanted}"

    assert _marked(owner_conn) == [(wanted,)]
    assert _q(
        owner_conn, "select business_id, phone_e164, channel from suppression_tombstones"
    ) == [(ready.business_id, phone(3), "mail")]
    (entry,) = [e for e in campaign_log(ready.campaign_id) if e.action == "do_not_mail_recorded"]
    assert (entry.actor, entry.actor_email, entry.detail) == (
        "owner", OWNER, {"contact_id": str(wanted)},
    )
    after = client.get(pressed.headers["location"]).text
    assert "<form" not in after and "will not be mailed" in after


def test_pressing_twice_changes_nothing_more(ready, owner_conn):
    wanted = contact_id(owner_conn, 3)
    path = f"/campaigns/{ready.campaign_id}/do-not-mail/{wanted}"
    assert client.post(path).status_code == 303
    assert client.post(path).status_code == 303
    assert _marked(owner_conn) == [(wanted,)]
    assert len(_q(owner_conn, "select 1 from suppression_tombstones")) == 1
    assert [e.action for e in campaign_log(ready.campaign_id)].count("do_not_mail_recorded") == 1


def test_another_business_s_contact_is_refused_by_the_pane_and_by_the_button(
    ready, owner_conn, tmp_path
):
    _Other(tmp_path)
    theirs = contact_id(owner_conn, 20)
    assert client.get(f"/campaigns/{ready.campaign_id}/pane/do-not-mail/{theirs}").status_code == 409
    refused = client.post(f"/campaigns/{ready.campaign_id}/do-not-mail/{theirs}")
    assert refused.status_code == 409 and refused.json()["code"] == "not_your_contact"
    assert _marked(owner_conn) == []
    assert _q(owner_conn, "select 1 from suppression_tombstones") == []
    assert campaign_log(ready.campaign_id) == []


def test_there_is_no_way_to_remove_the_mark():
    routes = [route for route in app.routes if "do-not-mail" in getattr(route, "path", "")]
    assert {getattr(route, "path") for route in routes} == {
        "/campaigns/{campaign_id}/pane/do-not-mail/{contact_id}",
        "/campaigns/{campaign_id}/do-not-mail/{contact_id}",
    }
    methods = {method for route in routes for method in getattr(route, "methods")}
    assert methods <= {"GET", "POST", "HEAD"}


# --- after the stage check ------------------------------------------------------------------


@pytest.mark.parametrize("search", [phone(3), "Made Up Plumbing 3", "310 555 0199", "Nobody"])
def test_what_was_searched_for_is_not_kept_in_the_record(ready, search):
    """The record is never edited, so a number or a name written to it could never be
    removed: the guide's row says a search was made, not for whom."""
    _ask(ready, search)
    (entry,) = campaign_log(ready.campaign_id)
    assert entry.action == "request_do_not_mail"
    assert search not in json.dumps(entry.detail)
    assert "0003" not in json.dumps(entry.detail) and "Made Up" not in json.dumps(entry.detail)


@pytest.mark.parametrize("search", ["%", "_", "", "   ", "%Plumbing%", "Made_Up"])
def test_a_wildcard_or_an_empty_search_finds_nobody(ready, search):
    result, output, context = _ask(ready, search)
    assert result.is_error and output is None and context.asked == []
    assert result.content.split(":")[0] in ("no_contact", "bad_search")


def test_the_business_s_own_address_cannot_be_marked(ready, owner_conn):
    from tests.cycle_helpers import seed_contact

    own = seed_contact(owner_conn, ready.business_id)
    assert client.get(f"/campaigns/{ready.campaign_id}/pane/do-not-mail/{own}").status_code == 409
    refused = client.post(f"/campaigns/{ready.campaign_id}/do-not-mail/{own}")
    assert refused.status_code == 409 and refused.json()["code"] == "not_your_contact"
    assert _marked(owner_conn) == []
