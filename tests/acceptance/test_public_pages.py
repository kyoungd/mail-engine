"""Stage 5 gate: the public landing application (implementation-plan.md 5.5). The
business is the first label of the host; a code shows its own card's page; a page is
text, never markup.

A STANDING INVARIANT: every route of the public application is a function defined in
`web/public.py`; that module does not import `web.api`; and every path of the private
application, requested from the public one, answers 404 or the landing page, never a
private page."""

import ast
import re
import warnings
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from seams.fakes import FakeMailer
from tests.landing_helpers import HEADLINE, mail_a_campaign, new_business, page
from web.public import _mailer, app

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import app as private_app  # noqa: E402

HOST = {"host": "acme.pages.example"}
MARKER = 'name="robots" content="noindex, nofollow"'


@pytest.fixture(autouse=True)
def landing_domain(monkeypatch):
    monkeypatch.setenv("LANDING_DOMAIN", "pages.example")


@pytest.fixture()
def mailer():
    fake = FakeMailer()
    app.dependency_overrides[_mailer] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture()
def mailed(clean_db, campaigns_root, owner_conn):
    return mail_a_campaign(campaigns_root, owner_conn)


client = TestClient(app)


def _count(conn, query: str) -> int:
    with conn.cursor() as cur:
        cur.execute(query)
        row = cur.fetchone()
    conn.commit()
    assert row is not None
    return row[0]


def _landing_events(conn) -> int:
    return _count(conn, "select count(*) from events where source = 'landing'")


def test_a_code_shows_its_own_cards_page_and_records_a_visit(mailed, owner_conn):
    response = client.get(f"/{mailed.codes[0]}", headers=HOST)
    assert response.status_code == 200
    assert HEADLINE in response.text and "$49 inspection this month." in response.text
    assert f'action="/{mailed.codes[0]}/lead"' in response.text
    assert f'action="/{mailed.codes[0]}/stop"' in response.text
    assert 'href="tel:+18185550142"' in response.text
    assert "22 years in Burbank" in response.text and "Dana R." in response.text
    assert _count(owner_conn, "select count(*) from events where type = 'page.visit'") == 1


def test_the_page_forbids_indexing_and_loads_nothing_from_another_site(mailed):
    response = client.get(f"/{mailed.codes[0]}", headers=HOST)
    assert response.headers["x-robots-tag"] == "noindex, nofollow"
    assert MARKER in response.text
    policy = response.headers["content-security-policy"]
    assert "default-src 'none'" in policy and "form-action 'self'" in policy
    assert not re.search(r"""(?:src|href|action)=["'](?:https?:)?//""", response.text)
    assert "url(" not in response.text


def test_a_code_from_an_earlier_campaign_shows_that_campaigns_page(
    mailed, campaigns_root, owner_conn
):
    later = mail_a_campaign(
        campaigns_root, owner_conn, business_id=mailed.business_id, name="Summer Push",
        contact_ids=mailed.contact_ids, headline="Summer is hard on pipes.",
    )
    old = client.get(f"/{mailed.codes[0]}", headers=HOST).text
    new = client.get(f"/{later.codes[0]}", headers=HOST).text
    assert HEADLINE in old and "Summer is hard on pipes." not in old
    assert "Summer is hard on pipes." in new and HEADLINE not in new


@pytest.mark.parametrize("path", ["/", "/nosuchcode"])
def test_no_code_shows_the_current_page_with_no_form_and_records_nothing(
    mailed, campaigns_root, owner_conn, path
):
    mail_a_campaign(
        campaigns_root, owner_conn, business_id=mailed.business_id, name="Summer Push",
        contact_ids=mailed.contact_ids, headline="Summer is hard on pipes.",
    )
    response = client.get(path, headers=HOST)
    assert response.status_code == 200
    assert "Summer is hard on pipes." in response.text
    assert "<form" not in response.text and "/stop" not in response.text
    assert "To stop receiving our mail, call us at (818) 555-0142." in response.text
    assert _landing_events(owner_conn) == 0


def test_another_business_s_code_is_treated_as_no_code(mailed, campaigns_root, owner_conn):
    other = mail_a_campaign(campaigns_root, owner_conn, page_name="bolt")
    response = client.get(f"/{other.codes[0]}", headers=HOST)
    assert "<form" not in response.text
    assert client.post(f"/{other.codes[0]}/stop", headers=HOST).status_code == 200
    assert client.post(f"/{other.codes[0]}/tap", headers=HOST).status_code == 204
    assert _landing_events(owner_conn) == 0
    assert _count(owner_conn, "select count(*) from contacts where do_not_mail") == 0


def test_an_unknown_business_is_a_plain_404(mailed):
    for path in ("/", f"/{mailed.codes[0]}"):
        response = client.get(path, headers={"host": "nobody.pages.example"})
        assert response.status_code == 404
        assert "Acme" not in response.text


def test_a_business_that_has_mailed_no_page_is_a_404(clean_db):
    new_business()
    assert client.get("/", headers=HOST).status_code == 404


def test_an_ended_offer_shows_the_ended_page_with_the_name_and_phone(
    clean_db, campaigns_root, owner_conn
):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    mailed = mail_a_campaign(campaigns_root, owner_conn, the_page=page(offer_ends=yesterday))
    response = client.get(f"/{mailed.codes[0]}", headers=HOST)
    assert response.status_code == 200
    assert "This offer has ended." in response.text
    assert "Acme Plumbing" in response.text and "(818) 555-0142" in response.text
    assert "/lead" not in response.text
    client.post(f"/{mailed.codes[0]}/lead", headers=HOST, data={"name": "D", "phone": "1"})
    assert _count(owner_conn, "select count(*) from leads") == 0


def test_an_offer_that_ends_today_is_still_open(clean_db, campaigns_root, owner_conn):
    mailed = mail_a_campaign(
        campaigns_root, owner_conn, the_page=page(offer_ends=date.today().isoformat())
    )
    assert "This offer has ended." not in client.get(f"/{mailed.codes[0]}", headers=HOST).text


def test_text_containing_markup_is_shown_as_text(mailed, owner_conn):
    with owner_conn.cursor() as cur:
        cur.execute(
            "update variants set creative = jsonb_set(jsonb_set(creative, "
            "'{page,next_promise}', %s), '{page,colours,accent}', %s)",
            (Jsonb("<script>alert(1)</script>"), Jsonb("red;}</style><script>x</script>")),
        )
        cur.execute("update businesses set name = '<img src=x onerror=alert(1)>'")
    owner_conn.commit()
    text = client.get(f"/{mailed.codes[0]}", headers=HOST).text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>alert(1)" not in text and "<img src=x" not in text
    assert "red;}" not in text and "--accent: #0b5cad" in text


@pytest.mark.parametrize("agent", [
    "facebookexternalhit/1.1 Facebot Twitterbot/1.0",
    "WhatsApp/2.23.20.0",
    "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)",
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "TelegramBot (like TwitterBot)",
])
def test_a_known_link_preview_agent_records_nothing(mailed, owner_conn, agent):
    response = client.get(f"/{mailed.codes[0]}", headers={**HOST, "user-agent": agent})
    assert response.status_code == 200
    assert _landing_events(owner_conn) == 0


def test_a_tap_a_lead_and_a_stop_each_arrive(mailed, owner_conn, mailer):
    code = mailed.codes[0]
    assert client.post(f"/{code}/tap", headers=HOST).status_code == 204
    sent = client.post(
        f"/{code}/lead", headers=HOST,
        data={"name": "Dana R.", "phone": "818 555 0100", "message": "Tap drips"},
    )
    assert sent.status_code == 200
    assert "Thank you. We call you back within one working day." in sent.text
    stopped = client.post(f"/{code}/stop", headers=HOST)
    assert "We will not mail this address again." in stopped.text

    assert _count(owner_conn, "select count(*) from events where type = 'page.cta_click'") == 1
    assert _count(owner_conn, "select count(*) from leads where emailed_at is not null") == 1
    assert len(mailer.sent) == 1
    assert _count(owner_conn, "select count(*) from contacts where do_not_mail") == 1


def test_a_lead_with_the_hidden_field_filled_is_thanked_and_dropped(mailed, owner_conn, mailer):
    response = client.post(
        f"/{mailed.codes[0]}/lead", headers=HOST,
        data={"name": "Bot", "phone": "818 555 0100", "website": "http://spam.example"},
    )
    assert response.status_code == 200
    assert _count(owner_conn, "select count(*) from leads") == 0 and mailer.sent == []


def test_a_lead_with_no_phone_is_asked_again(mailed, owner_conn, mailer):
    response = client.post(f"/{mailed.codes[0]}/lead", headers=HOST, data={"name": "Dana"})
    assert response.status_code == 400
    assert "a name and a phone number are both needed" in response.text
    assert _count(owner_conn, "select count(*) from leads") == 0


def test_a_page_with_no_form_takes_no_lead(clean_db, campaigns_root, owner_conn, mailer):
    mailed = mail_a_campaign(campaigns_root, owner_conn, the_page=page(action="call"))
    assert "/lead" not in client.get(f"/{mailed.codes[0]}", headers=HOST).text
    client.post(f"/{mailed.codes[0]}/lead", headers=HOST, data={"name": "D", "phone": "1"})
    assert _count(owner_conn, "select count(*) from leads") == 0


# --- the standing invariant ------------------------------------------------------


def test_every_public_route_is_a_function_defined_in_web_public():
    routes = [route for route in app.routes]
    assert routes and all(isinstance(route, APIRoute) for route in routes)
    assert {route.endpoint.__module__ for route in routes} == {"web.public"}  # type: ignore[union-attr]


def test_the_public_module_does_not_import_the_private_application():
    tree = ast.parse((Path(__file__).resolve().parents[2] / "web" / "public.py").read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
            imported.update(f"{node.module}.{alias.name}" for alias in node.names)
    assert not {name for name in imported if name == "web" or name.startswith("web.")}


def _private_paths() -> list[tuple[str, str]]:
    sample = {"campaign_id": str(uuid4()), "business_id": str(uuid4()), "list_id": str(uuid4()),
              "wave_id": str(uuid4()), "variant_id": str(uuid4()), "contact_id": str(uuid4())}
    paths = []
    for route in private_app.routes:
        if not isinstance(route, APIRoute):
            paths.append(("GET", getattr(route, "path", "/static") + "/chat.js"))
            continue
        path = re.sub(r"\{(\w+)(?::\w+)?\}", lambda m: sample.get(m.group(1), "x"), route.path)
        paths.extend((method, path) for method in sorted(route.methods or ()))
    return paths


def test_no_private_path_answers_as_a_private_page_from_the_public_application(mailed, owner_conn):
    paths = _private_paths()
    assert len(paths) > 40 and ("GET", "/campaigns") in paths
    before = _landing_events(owner_conn)
    for method, path in paths:
        response = client.request(method, path, headers=HOST, data={"text": "hello"})
        assert response.status_code == 404 or (
            response.status_code == 200 and MARKER in response.text and HEADLINE in response.text
        ), (method, path, response.status_code)
        assert "Mail Engine" not in response.text, (method, path)
    assert _landing_events(owner_conn) == before
    assert _count(owner_conn, "select count(*) from contacts where do_not_mail") == 0


# --- 13.2 the host ---------------------------------------------------------------------


@pytest.mark.parametrize("host", [
    "acme.other.example", "acme.pages.example.evil.test", "acme", "pages.example",
    "acme.shop.pages.example",
])
def test_a_host_that_is_not_a_page_name_under_the_landing_domain_is_not_found(mailed, host):
    for path in ("/", f"/{mailed.codes[0]}"):
        assert client.get(path, headers={"host": host}).status_code == 404
    assert client.post(f"/{mailed.codes[0]}/stop", headers={"host": host}).status_code == 404


@pytest.mark.parametrize("host", ["acme.pages.example", "ACME.Pages.Example:8443"])
def test_a_page_name_under_the_landing_domain_still_answers(mailed, host):
    assert client.get(f"/{mailed.codes[0]}", headers={"host": host}).status_code == 200
