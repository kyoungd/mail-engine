"""Stage 7 gate: every private page needs a session (implementation-plan.md 7.3).

A STANDING INVARIANT: every route of the private application, read from its route
table, refuses a request with no session, except the routes named in OPEN below. A
route added later is covered without anyone remembering to add it."""

import re
import warnings

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from starlette.routing import Mount

from seams.fakes import FakeMailer
from service.auth import add_user, issue_link, redeem_link, session_user
from service.campaigns import plan_cycle
from service.queries import campaign_mailings
from service.waves import preview_audience
from tests.cycle_helpers import CARD, day, own_address, ready_campaign

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import SESSION_COOKIE, _current_user, _sign_in_mailer, app  # noqa: E402
    from web.public import app as public_app  # noqa: E402

EMAIL = "owner@example.test"
BASE = "https://testserver"
OPEN = {
    ("GET", "/sign-in"),
    ("POST", "/sign-in"),
    ("GET", "/sign-in/{token}"),
    ("POST", "/sign-in/{token}"),
    ("POST", "/webhooks/lob"),
}
UUID = "00000000-0000-4000-8000-000000000001"


@pytest.fixture(autouse=True)
def nobody_is_signed_in(signed_in):
    """Take away the signed-in user that conftest gives every web client."""
    app.dependency_overrides.pop(_current_user, None)
    yield
    app.dependency_overrides.clear()


@pytest.fixture()
def mailer():
    fake = FakeMailer()
    app.dependency_overrides[_sign_in_mailer] = lambda: fake
    return fake


@pytest.fixture()
def client():
    return TestClient(app, base_url=BASE, follow_redirects=False)


def _routes() -> list[tuple[str, str]]:
    found = []
    for route in app.routes:
        if isinstance(route, Mount):
            continue
        assert isinstance(route, APIRoute), f"a route of an unknown kind: {route!r}"
        for method in sorted((route.methods or set()) - {"HEAD", "OPTIONS"}):
            found.append((method, route.path))
    return found


def _refused(response) -> bool:
    if response.status_code == 401:
        return True
    return response.status_code == 303 and response.headers["location"] == "/sign-in"


def _signed_in_client(email: str = EMAIL) -> TestClient:
    add_user(email)
    signed = TestClient(app, base_url=BASE, follow_redirects=False)
    response = signed.post(f"/sign-in/{issue_link(email)}")
    assert response.status_code == 303 and response.headers["location"] == "/"
    return signed


# --- the standing invariant ---------------------------------------------------------


def test_the_private_application_has_many_routes_and_the_open_ones_exist():
    routes = set(_routes())
    assert len(routes) > 60
    assert OPEN <= routes


@pytest.mark.parametrize("method, path", _routes(), ids=lambda v: str(v))
def test_no_route_answers_without_a_session_except_the_open_ones(clean_db, client, method, path):
    if (method, path) in OPEN:
        return
    url = re.sub(r"\{[a-z_]+\}", UUID, path)
    response = client.request(method, url)
    assert _refused(response), f"{method} {path} answered {response.status_code}"
    stale = TestClient(app, base_url=BASE, follow_redirects=False, cookies={SESSION_COOKIE: "x"})
    assert _refused(stale.request(method, url))


def test_the_only_mount_is_the_static_files():
    mounts = [route.path for route in app.routes if isinstance(route, Mount)]
    assert mounts == ["/static"]


def test_the_documentation_routes_are_gone(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404


# --- signing in ---------------------------------------------------------------------


def test_asking_for_a_link_answers_the_same_whatever_the_address(clean_db, client, mailer):
    add_user(EMAIL)
    known = client.post("/sign-in", data={"email": EMAIL})
    unknown = client.post("/sign-in", data={"email": "stranger@example.test"})
    assert known.status_code == unknown.status_code == 200
    assert known.text == unknown.text
    assert "set-cookie" not in known.headers
    assert [to for to, _, _ in mailer.sent] == [EMAIL]


def test_the_emailed_link_signs_in_and_a_page_is_reached(clean_db, client, mailer):
    add_user(EMAIL)
    client.post("/sign-in", data={"email": EMAIL})
    (_, subject, body), = mailer.sent
    link = re.search(r"https://testserver(/sign-in/[\w-]+)", body)
    assert link is not None and "sign" in subject.lower()

    shown = client.get(link.group(1))
    assert shown.status_code == 200 and "<button" in shown.text
    assert "set-cookie" not in shown.headers
    assert _refused(client.get("/campaigns"))

    redeemed = client.post(link.group(1))
    assert redeemed.status_code == 303 and redeemed.headers["location"] == "/"
    cookie = redeemed.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    lowered = cookie.lower()
    assert "httponly" in lowered and "secure" in lowered and "samesite=lax" in lowered
    assert "domain=" not in lowered and "path=/" in lowered
    assert client.get("/campaigns").status_code == 200


def test_fetching_the_link_does_not_spend_it(clean_db, client):
    add_user(EMAIL)
    token = issue_link(EMAIL)
    for _ in range(3):
        assert client.get(f"/sign-in/{token}").status_code == 200
    assert client.post(f"/sign-in/{token}").status_code == 303


def test_a_spent_link_and_a_made_up_one_are_refused_alike_and_sign_nobody_in(clean_db, client):
    add_user(EMAIL)
    token = issue_link(EMAIL)
    redeem_link(token)
    spent = client.post(f"/sign-in/{token}")
    made_up = client.post("/sign-in/made-up")
    assert spent.status_code == made_up.status_code == 400
    assert spent.text == made_up.text
    assert "set-cookie" not in spent.headers
    assert _refused(client.get("/campaigns"))


def test_signing_out_ends_the_session(clean_db):
    signed = _signed_in_client()
    token = signed.cookies[SESSION_COOKIE]
    assert signed.get("/campaigns").status_code == 200
    out = signed.post("/sign-out")
    assert out.status_code == 303 and out.headers["location"] == "/sign-in"
    assert session_user(token) is None
    again = TestClient(app, base_url=BASE, follow_redirects=False, cookies={SESSION_COOKIE: token})
    assert _refused(again.get("/campaigns"))


def test_a_request_for_another_host_is_not_found(clean_db):
    signed = _signed_in_client()
    token = signed.cookies[SESSION_COOKIE]
    for host in ("acme.pages.example", "evil.example", "testserver.evil.example"):
        other = TestClient(
            app, base_url=f"https://{host}", follow_redirects=False,
            cookies={SESSION_COOKIE: token},
        )
        assert other.get("/campaigns").status_code == 404
        assert other.get("/sign-in").status_code == 404
        assert other.get("/static/chat.js").status_code == 404


def test_with_no_private_host_set_nothing_is_served(clean_db, monkeypatch):
    signed = _signed_in_client()
    monkeypatch.delenv("PRIVATE_HOST")
    assert signed.get("/campaigns").status_code == 404
    assert signed.get("/sign-in").status_code == 404


def test_the_public_application_serves_nothing_private_to_a_valid_session(clean_db):
    signed = _signed_in_client()
    token = signed.cookies[SESSION_COOKIE]
    for host in ("testserver", "acme.pages.example"):
        public = TestClient(
            public_app, base_url=f"https://{host}", follow_redirects=False,
            cookies={SESSION_COOKIE: token},
        )
        for path in ("/campaigns", "/api/waves", "/sign-in", "/contacts"):
            assert public.get(path).status_code == 404


# --- who approved -------------------------------------------------------------------


def test_an_approval_records_the_signed_in_address_and_ignores_a_name_in_the_request(
    clean_db, campaigns_root, tmp_path, monkeypatch
):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    own_address(ready.business_id)
    signed = _signed_in_client()
    response = signed.post(
        f"/campaigns/{ready.campaign_id}/approve/{waves[0]}?approved_by=someone-else",
        data={"state_hash": preview_audience(waves[0]).state_hash},
    )
    assert response.status_code == 303
    assert campaign_mailings(ready.campaign_id)[0].approved_by == EMAIL


def test_a_post_to_the_approval_route_with_no_session_approves_nothing(
    clean_db, campaigns_root, tmp_path, client, monkeypatch
):
    """What a cross-site form does: the cookie is SameSite=Lax (asserted above), so
    the browser sends the POST without it."""
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")
    ready = ready_campaign(campaigns_root, tmp_path)
    waves = plan_cycle(ready.campaign_id, ready.list_id, CARD, day(10), 100)
    response = client.post(
        f"/campaigns/{ready.campaign_id}/approve/{waves[0]}",
        data={"state_hash": preview_audience(waves[0]).state_hash},
        headers={"origin": "https://evil.example"},
    )
    assert response.status_code == 401
    assert [m.status for m in campaign_mailings(ready.campaign_id)] == ["draft"] * 3
