"""Stage 3 gate: the chat page (implementation-plan.md 3.8), in-process, with a
scripted model injected the way the existing routes inject the printer."""

import json
import warnings

import pytest
from fastapi.testclient import TestClient

from domain.types import ToolCall
from guide.tools import Context, Kind, Output, Tool
from seams.fakes import FakeModel, FakeReply
from service.campaigns import append_message, conversation, read_state, start_campaign
from service.cards import write_card
from service.queries import get_business, get_campaign, list_businesses

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import _card_renderer, _guide_model, app  # noqa: E402

client = TestClient(app)
FRONT = (
    "<html><body style='margin:0;width:9.25in;height:6.25in'>"
    "<h1>A leak will not wait.</h1><p>acme.example/{{mailer_code}}</p></body></html>"
)


@pytest.fixture()
def model():
    fake = FakeModel([])
    app.dependency_overrides[_guide_model] = lambda: fake
    app.dependency_overrides[_card_renderer] = lambda: None
    yield fake
    app.dependency_overrides.clear()


def _events(body: str) -> list[tuple[str, dict]]:
    events = []
    for part in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in part.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_starting_a_campaign_redirects_to_its_page(clean_db, model):
    response = client.post(
        "/campaigns", data={"business": "Acme Plumbing", "name": "Spring Push"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    (business,) = list_businesses()
    assert business.name == "Acme Plumbing"
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "Spring Push" in page.text
    assert "Acme Plumbing" in page.text


def test_a_second_campaign_reuses_the_business_of_that_name(clean_db, model):
    client.post("/campaigns", data={"business": "Acme Plumbing", "name": "Spring Push"})
    client.post("/campaigns", data={"business": "acme plumbing", "name": "Summer Push"})
    assert len(list_businesses()) == 1
    listing = client.get("/campaigns").text
    assert "Spring Push" in listing and "Summer Push" in listing


def test_say_streams_the_reply_and_stores_it(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    model.script.append(FakeReply("Tell me about your business."))
    response = client.post(f"/campaigns/{campaign_id}/say", data={"text": "hello"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _events(response.text)
    assert events[0] == ("text", {"text": "Tell me about your business."})
    assert events[-1][0] == "end"
    assert [(m.role, m.text) for m in conversation(campaign_id)] == [
        ("owner", "hello"), ("guide", "Tell me about your business."),
    ]


def test_say_streams_a_tool_line(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    model.script += [
        FakeReply("", [ToolCall(id="c1", name="fit_check", input={"worth_cents": 40000})]),
        FakeReply("About 460 cards."),
    ]
    events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "$400"}).text)
    assert ("tool", {"name": "fit_check"}) in events


def test_a_pane_change_points_at_the_card_and_the_page_remembers_it(
    clean_db, model, monkeypatch
):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    write_card(campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})

    def show(context: Context, given: dict) -> Output:
        return Output("shown", pane={"show": "card", "card_name": "headline-led"})

    import guide.loop

    monkeypatch.setattr(
        guide.loop, "registry",
        lambda: [Tool("show_it", "show", {"type": "object", "properties": {}, "required": [],
                                          "additionalProperties": False}, Kind.LOOK, show)],
    )
    model.script += [FakeReply("", [ToolCall(id="c1", name="show_it", input={})]),
                     FakeReply("Here it is.")]
    events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "show"}).text)
    assert ("pane", {"show": "card", "card_name": "headline-led"}) in events
    assert "headline-led" in client.get(f"/campaigns/{campaign_id}").text


def test_the_card_response_is_sandboxed_and_carries_a_sample_code(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    write_card(campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})
    response = client.get(f"/campaigns/{campaign_id}/pane/card/headline-led/front")
    assert response.status_code == 200
    assert response.headers["content-security-policy"] == "sandbox"
    assert "A leak will not wait." in response.text
    assert "{{mailer_code}}" not in response.text


@pytest.mark.parametrize("path", ["headline-led/top", "no-such-card/front", "..%2Fx/front"])
def test_a_card_side_that_does_not_exist_is_refused(clean_db, model, path):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    write_card(campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})
    assert client.get(f"/campaigns/{campaign_id}/pane/card/{path}").status_code in (404, 409)


def test_the_page_shows_earlier_sittings(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    append_message(campaign_id, 1, "owner", "what I said on day one")
    append_message(campaign_id, 1, "guide", "what the guide answered")
    append_message(campaign_id, 2, "owner", "what I said on day three")
    page = client.get(f"/campaigns/{campaign_id}").text
    assert page.index("what I said on day one") < page.index("what the guide answered")
    assert page.index("what the guide answered") < page.index("what I said on day three")
    assert "a later visit" in page


def test_owner_text_is_escaped_on_the_page(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    append_message(campaign_id, 1, "owner", "<script>alert(1)</script>")
    page = client.get(f"/campaigns/{campaign_id}").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_done_closes_the_sitting_and_writes_the_state_file(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    model.script += [FakeReply("one"), FakeReply("# state after one")]
    client.post(f"/campaigns/{campaign_id}/say", data={"text": "first"})
    response = client.post(f"/campaigns/{campaign_id}/done", follow_redirects=False)
    assert response.status_code == 303
    assert read_state(campaign_id) == "# state after one\n"


def test_a_refusal_mid_stream_arrives_as_an_error_event(clean_db, model):
    from service.campaigns import campaign_lock

    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    with campaign_lock(campaign_id):
        events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "hi"}).text)
    assert events == [("error", {"code": "busy",
                                 "detail": "the guide is still answering the last message"})]


def test_say_to_an_unknown_campaign_is_refused_before_any_stream(clean_db, model):
    from uuid import uuid4

    response = client.post(f"/campaigns/{uuid4()}/say", data={"text": "hello"})
    assert response.status_code == 409
    assert response.json()["code"] == "no_campaign"


def test_starting_a_campaign_makes_its_folder(clean_db, model, campaigns_root):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    campaign = get_campaign(campaign_id)
    assert (campaigns_root / campaign.folder / "cards").is_dir()
    assert get_business(campaign.business_id).name == "Acme Plumbing"


def test_the_campaign_page_shows_the_strip_with_the_present_step_marked(clean_db, model):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    page = client.get(f"/campaigns/{campaign_id}").text
    assert page.count('aria-current="step"') == 1
    assert '<li class="now" aria-current="step">The question</li>' in page
    assert "<li>The page</li>" in page and "<li>The answer</li>" in page

    from service.campaigns import set_question, set_response_mode

    set_question(campaign_id, "Does it pay?")
    set_response_mode(campaign_id, "call")
    page = client.get(f"/campaigns/{campaign_id}").text
    assert '<li class="now" aria-current="step">The list</li>' in page
    assert "The page" not in page


# --- 13.1 a model failure is said in the conversation ---------------------------------


def _failures():
    from seams.model import BadToolInput, ModelCutOff, ModelRefused, ModelUnreachable

    return [
        ModelRefused("the model declined to answer"),
        ModelCutOff("the reply was cut off at 16000 tokens"),
        BadToolInput("fit_check: missing worth_cents"),
        ModelUnreachable("the model could not be reached"),
    ]


@pytest.mark.parametrize("failure", _failures(), ids=lambda failure: type(failure).__name__)
def test_a_model_failure_reaches_the_owner_as_a_reply_and_the_next_message_goes_through(
    clean_db, model, failure
):
    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    model.script += [FakeReply("", fails=failure), FakeReply("Here I am.")]
    response = client.post(f"/campaigns/{campaign_id}/say", data={"text": "hello"})

    assert response.status_code == 200
    events = _events(response.text)
    assert [name for name, _ in events] == ["text", "end"]
    said = events[0][1]["text"]
    assert "nothing was sent" in said and type(failure).__name__ not in said
    assert [(m.role, m.text) for m in conversation(campaign_id)] == [
        ("owner", "hello"), ("guide", said),
    ]
    assert said in client.get(f"/campaigns/{campaign_id}").text

    events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "again"}).text)
    assert events[0] == ("text", {"text": "Here I am."})


def test_a_sign_off_already_showing_can_be_pressed_with_the_model_down(
    clean_db, model, campaigns_root, tmp_path, monkeypatch
):
    from seams.fakes import FakePrintApi
    from seams.model import ModelUnreachable
    from service.campaigns import plan_cycle
    from service.queries import campaign_mailings
    from service.waves import preview_audience
    from tests.cycle_helpers import CARD, day, own_address, ready_campaign
    from web.api import _proof_client

    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    app.dependency_overrides[_proof_client] = lambda: FakePrintApi()
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    own_address(ready.business_id)
    model.script.append(FakeReply("", fails=ModelUnreachable("the model could not be reached")))
    events = _events(
        client.post(f"/campaigns/{ready.campaign_id}/say", data={"text": "hello"}).text
    )
    assert events[-1][0] == "end"

    pane = client.get(f"/campaigns/{ready.campaign_id}/pane/approval/{waves[0]}")
    assert pane.status_code == 200 and "<form" in pane.text
    pressed = client.post(
        f"/campaigns/{ready.campaign_id}/approve/{waves[0]}",
        data={"state_hash": preview_audience(waves[0]).state_hash}, follow_redirects=False,
    )
    assert pressed.status_code == 303
    assert [m.status for m in campaign_mailings(ready.campaign_id)] == [
        "approved", "draft", "draft",
    ]


# --- 13.4 a rename before any approval ------------------------------------------------


def test_a_rename_before_any_approval_shows_on_the_campaign_page(clean_db, model):
    from service.campaigns import update_business

    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    update_business(get_campaign(campaign_id).business_id, name="Acme Plumbing and Drain")
    assert "Acme Plumbing and Drain" in client.get(f"/campaigns/{campaign_id}").text


# --- 13.6 and 13.7 the strip -----------------------------------------------------------

PAIRS = [
    ["question", "The question"], ["list", "The list"], ["card", "The card"],
    ["page", "The page"], ["plan", "The plan"], ["approve", "Approval"],
    ["mailed", "Mailed"], ["read", "The answer"],
]


def _with_a_list(tmp_path, mode: str = "page"):
    from seams.directory import ListCriteria
    from seams.fakes import FakeDirectory
    from service.campaigns import set_question, set_response_mode
    from service.lists import fetch_and_build
    from tests.places import place

    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    set_question(campaign_id, "Does it pay?")
    set_response_mode(campaign_id, mode)
    fetch_and_build(
        campaign_id, FakeDirectory([place(n) for n in range(1, 4)]),
        ListCriteria(("plumbing",), postcodes=("91505",)), str(tmp_path / "directory"),
    )
    return campaign_id


def _marked(campaign_id) -> str:
    page = client.get(f"/campaigns/{campaign_id}").text
    assert page.count('aria-current="step"') == 1
    return page.split('aria-current="step">')[1].split("</li>")[0]


def test_the_page_is_the_present_step_between_the_card_and_its_page(
    clean_db, model, tmp_path
):
    from service.cards import write_page
    from tests.landing_helpers import page

    campaign_id = _with_a_list(tmp_path)
    assert _marked(campaign_id) == "The card"
    write_card(campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})
    assert _marked(campaign_id) == "The page"
    write_page(campaign_id, "headline-led", page())
    assert _marked(campaign_id) == "The plan"


def test_a_campaign_answered_by_phone_goes_from_the_card_to_the_plan(
    clean_db, model, tmp_path
):
    campaign_id = _with_a_list(tmp_path, mode="call")
    assert _marked(campaign_id) == "The card"
    write_card(campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})
    assert _marked(campaign_id) == "The plan"


def test_the_end_of_a_turn_that_designs_a_card_carries_the_next_step(
    clean_db, model, tmp_path, monkeypatch
):
    campaign_id = _with_a_list(tmp_path)

    def design(context: Context, given: dict) -> Output:
        write_card(context.campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})
        return Output("written")

    import guide.loop

    monkeypatch.setattr(
        guide.loop, "registry",
        lambda: [Tool("design_it", "design", {"type": "object", "properties": {}, "required": [],
                                              "additionalProperties": False}, Kind.MAKE, design)],
    )
    model.script += [FakeReply("", [ToolCall(id="c1", name="design_it", input={})]),
                     FakeReply("Here is the card.")]
    events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "go"}).text)
    name, end = events[-1]
    assert name == "end"
    assert end["step"] == "page" and end["steps"] == PAIRS


def test_the_end_of_a_turn_that_changes_the_way_of_answering_carries_the_new_steps(
    clean_db, model, tmp_path
):
    campaign_id = _with_a_list(tmp_path)
    model.script += [
        FakeReply("", [ToolCall(id="c1", name="set_response_mode", input={"mode": "call"})]),
        FakeReply("By phone, then."),
    ]
    events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "phone"}).text)
    assert events[-1][1]["step"] == "card"
    assert events[-1][1]["steps"] == [pair for pair in PAIRS if pair[0] != "page"]


def test_the_step_route_answers_the_present_step(clean_db, model, tmp_path):
    campaign_id = _with_a_list(tmp_path)
    response = client.get(f"/campaigns/{campaign_id}/step")
    assert response.status_code == 200
    assert response.json() == {"step": "card", "steps": PAIRS}
    write_card(campaign_id, "headline-led", FRONT, FRONT, {"size": "6x9"})
    assert client.get(f"/campaigns/{campaign_id}/step").json()["step"] == "page"


def test_the_step_route_changes_nothing_and_refuses_an_unknown_campaign(clean_db, model):
    from uuid import uuid4

    assert client.get(f"/campaigns/{uuid4()}/step").status_code == 409
    assert client.post(f"/campaigns/{uuid4()}/step").status_code == 405


# --- 13.1, after the stage check: "done for today" with the model down ---------------------


def test_done_for_today_with_the_model_down_returns_to_the_page_with_nothing_lost(
    clean_db, model
):
    from seams.model import ModelUnreachable
    from service.campaigns import sitting_state

    campaign_id = start_campaign("Acme Plumbing", "Spring Push")
    model.script += [
        FakeReply("one"),
        FakeReply("", fails=ModelUnreachable("the model could not be reached")),
        FakeReply("two"),
    ]
    client.post(f"/campaigns/{campaign_id}/say", data={"text": "first"})
    response = client.post(f"/campaigns/{campaign_id}/done", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == f"/campaigns/{campaign_id}"
    assert read_state(campaign_id) == ""
    assert sitting_state(campaign_id)[2] == 0
    events = _events(client.post(f"/campaigns/{campaign_id}/say", data={"text": "more"}).text)
    assert events[0] == ("text", {"text": "two"})
    assert {m.sitting for m in conversation(campaign_id)} == {1}
