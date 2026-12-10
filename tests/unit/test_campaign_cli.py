"""jobs/campaign_cli.py is thin: parse, call the verb, print
(implementation-plan.md 1.6). Each command is pinned to the verb it calls and the
arguments it hands over; the verbs themselves are pinned in test_campaigns.py."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from domain.types import Campaign
from jobs import campaign_cli

BUSINESS_ID = UUID("11111111-2222-3333-4444-555555555555")
CAMPAIGN_ID = UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")


def test_business_add_calls_create_business(monkeypatch, capsys):
    calls = []

    def fake_create_business(name, phone=None, web_address=None, licence=None, town=None):
        calls.append((name, phone, web_address, licence, town))
        return BUSINESS_ID

    monkeypatch.setattr(campaign_cli, "create_business", fake_create_business)
    status = campaign_cli.main([
        "business", "add", "Acme Plumbing",
        "--phone", "818 555 0142", "--web", "https://acme.example",
        "--licence", "CSLB 123456", "--town", "Burbank",
    ])
    assert status == 0
    assert calls == [
        ("Acme Plumbing", "818 555 0142", "https://acme.example", "CSLB 123456", "Burbank")
    ]
    assert str(BUSINESS_ID) in capsys.readouterr().out


def test_business_add_needs_only_a_name(monkeypatch):
    calls = []

    def fake_create_business(name, phone=None, web_address=None, licence=None, town=None):
        calls.append((name, phone, web_address, licence, town))
        return BUSINESS_ID

    monkeypatch.setattr(campaign_cli, "create_business", fake_create_business)
    assert campaign_cli.main(["business", "add", "Acme Plumbing"]) == 0
    assert calls == [("Acme Plumbing", None, None, None, None)]


def test_campaign_add_calls_create_campaign(monkeypatch, capsys):
    calls = []

    def fake_create_campaign(business_id, name):
        calls.append((business_id, name))
        return CAMPAIGN_ID

    monkeypatch.setattr(campaign_cli, "create_campaign", fake_create_campaign)
    status = campaign_cli.main(["campaign", "add", str(BUSINESS_ID), "Spring Push"])
    assert status == 0
    assert calls == [(BUSINESS_ID, "Spring Push")]
    assert str(CAMPAIGN_ID) in capsys.readouterr().out


def test_campaign_show_prints_the_campaign(monkeypatch, capsys):
    calls = []

    def fake_get_campaign(campaign_id):
        calls.append(campaign_id)
        return Campaign(
            id=CAMPAIGN_ID,
            business_id=BUSINESS_ID,
            name="Spring Push",
            status="draft",
            question="Does a free estimate beat $50 off?",
            response_mode="page",
            customer_worth_cents=40000,
            folder="acme-plumbing-11111111/spring-push",
            created_at=datetime(2026, 12, 10, tzinfo=UTC),
        )

    monkeypatch.setattr(campaign_cli, "get_campaign", fake_get_campaign)
    status = campaign_cli.main(["campaign", "show", str(CAMPAIGN_ID)])
    assert status == 0
    assert calls == [CAMPAIGN_ID]
    out = capsys.readouterr().out
    for expected in (
        "Spring Push", "draft", "Does a free estimate beat $50 off?", "page",
        "$400.00", "acme-plumbing-11111111/spring-push",
    ):
        assert expected in out


def test_an_id_that_is_not_a_uuid_is_a_usage_error(monkeypatch):
    monkeypatch.setattr(campaign_cli, "get_campaign", lambda campaign_id: pytest.fail("called"))
    with pytest.raises(SystemExit) as stop:
        campaign_cli.main(["campaign", "show", "not-an-id"])
    assert stop.value.code == 2
