"""jobs/campaign_cli.py is thin: parse, call the verb, print
(implementation-plan.md 1.6). Each command is pinned to the verb it calls and the
arguments it hands over; the verbs themselves are pinned in test_campaigns.py."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from domain.types import Campaign
from jobs import campaign_cli
from service.card_check import Problem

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


def test_card_load_calls_load_card(monkeypatch, capsys):
    calls = []
    variant_id = UUID("99999999-8888-7777-6666-555555555555")

    def fake_load_card(campaign_id, card_name, renderer=None):
        calls.append((campaign_id, card_name))
        return variant_id

    monkeypatch.setattr(campaign_cli, "load_card", fake_load_card)
    status = campaign_cli.main(["campaign", "card", "load", str(CAMPAIGN_ID), "headline-led"])
    assert status == 0
    assert calls == [(CAMPAIGN_ID, "headline-led")]
    assert str(variant_id) in capsys.readouterr().out


def test_card_check_prints_each_problem_and_says_which_refuse(monkeypatch, capsys):
    calls = []

    def fake_card_problems(campaign_id, card_name, renderer=None):
        calls.append((campaign_id, card_name))
        return [
            Problem("no_mailer_code", "back", True, "the back has no web address"),
            Problem("type_too_small", "back", False, "type below 12pt: 9pt"),
        ]

    monkeypatch.setattr(campaign_cli, "card_problems", fake_card_problems)
    status = campaign_cli.main(["campaign", "card", "check", str(CAMPAIGN_ID), "headline-led"])
    assert status == 1
    assert calls == [(CAMPAIGN_ID, "headline-led")]
    lines = capsys.readouterr().out.splitlines()
    assert any("refused" in line and "no_mailer_code" in line and "back" in line for line in lines)
    assert any("advice" in line and "type_too_small" in line for line in lines)


def test_card_check_with_only_advice_exits_zero(monkeypatch, capsys):
    monkeypatch.setattr(
        campaign_cli, "card_problems",
        lambda campaign_id, card_name, renderer=None: [
            Problem("type_too_small", "back", False, "type below 12pt: 9pt")
        ],
    )
    assert campaign_cli.main(["campaign", "card", "check", str(CAMPAIGN_ID), "x"]) == 0


def test_card_check_with_no_problems_says_so(monkeypatch, capsys):
    monkeypatch.setattr(
        campaign_cli, "card_problems", lambda campaign_id, card_name, renderer=None: []
    )
    assert campaign_cli.main(["campaign", "card", "check", str(CAMPAIGN_ID), "x"]) == 0
    assert "no problems" in capsys.readouterr().out


def test_list_show_prints_the_report_s_parts(monkeypatch, capsys):
    from domain.types import ListReport

    list_id = UUID("44444444-4444-4444-4444-444444444444")
    campaign_id = UUID("22222222-2222-2222-2222-222222222222")
    asked = []
    monkeypatch.setattr(campaign_cli, "latest_list", lambda given: asked.append(given) or list_id)
    monkeypatch.setattr(
        campaign_cli, "list_report",
        lambda given: asked.append(given) or ListReport(
            found=16, set_aside={"closed": 1, "doubtful": 2}, excluded_by_owner=3, waiting=0,
            do_not_mail=1, undeliverable=4, shared_address=1, ready=4,
            release="2026-11-18.0", fetched_at=datetime(2026, 12, 10, tzinfo=UTC),
            check_declined_at=None,
        ),
    )
    assert campaign_cli.main(["campaign", "list", "show", str(campaign_id)]) == 0
    assert asked == [campaign_id, list_id]
    out = capsys.readouterr().out
    for line in ("found:              16", "set aside, closed:     1", "set aside, doubtful:   2",
                 "left out by owner:    3", "do not mail:          1", "undeliverable:        4",
                 "sharing an address:   1", "ready:              4", "2026-11-18.0",
                 "not declined"):
        assert line in out, line


def test_list_show_for_a_campaign_with_no_list_exits_one(monkeypatch, capsys):
    monkeypatch.setattr(campaign_cli, "latest_list", lambda given: None)
    assert campaign_cli.main(["campaign", "list", "show", str(UUID(int=1))]) == 1
    assert "no list" in capsys.readouterr().out


def test_refusals_carry_hands_both_kinds_to_the_verb(monkeypatch, capsys):
    tombstones = [("+18185550001", "cslb-1", "voice", "asked")]
    marked = [("+18185550002", None, "mail", "do_not_mail")]
    asked = []
    monkeypatch.setattr(campaign_cli, "_read_refusals",
                        lambda database: asked.append(database) or (tombstones, marked))
    monkeypatch.setattr(
        campaign_cli, "carry_refusals",
        lambda rows, business_id: asked.extend([rows, business_id]) or 2,
    )
    assert campaign_cli.main(
        ["refusals", "carry", "--from", "some_database", "--business", str(UUID(int=7))]
    ) == 0
    assert asked == ["some_database", [*tombstones, *marked], UUID(int=7)]
    out = capsys.readouterr().out
    assert "1 tombstones, 1 contacts marked do not mail" in out
    assert "tombstones written here: 2" in out


def test_refusals_carry_dry_run_writes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(campaign_cli, "_read_refusals", lambda database: ([], [("p", None, "mail", "x")]))

    def never(rows, business_id):
        raise AssertionError("a dry run wrote")

    monkeypatch.setattr(campaign_cli, "carry_refusals", never)
    assert campaign_cli.main(
        ["refusals", "carry", "--from", "some_database", "--business", str(UUID(int=7)), "--dry-run"]
    ) == 0
    assert "written" not in capsys.readouterr().out


def test_refusals_cannot_be_carried_from_the_database_itself(monkeypatch):
    monkeypatch.setenv("READONLY_DATABASE_URL", "postgresql://u:p@localhost:5433/this_one")
    for name in ("this_one", "x; drop", "../y"):
        with pytest.raises(SystemExit):
            campaign_cli.main(["refusals", "carry", "--from", name, "--business", str(UUID(int=7))])


def test_campaign_cost_prints_the_tokens_by_model(monkeypatch, capsys):
    from uuid import uuid4

    from domain.types import Usage
    from jobs import campaign_cli

    monkeypatch.setattr(
        campaign_cli, "campaign_cost", lambda campaign_id: {"the-model": Usage(1200, 30, 5, 6)}
    )
    assert campaign_cli.main(["campaign", "cost", str(uuid4())]) == 0
    assert "the-model: 1,200 in, 30 out" in capsys.readouterr().out
