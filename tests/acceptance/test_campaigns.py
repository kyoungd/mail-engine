"""Stage 1 gate: the business, the campaign, its folder and its files
(implementation-plan.md 1.1 to 1.5). A campaign is one question and everything that
answers it; its row and its folder are made together or not at all."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

from domain.errors import ValidationError
from service.campaigns import (
    activate_campaign,
    append_lesson,
    claim_page_name,
    create_business,
    create_campaign,
    end_campaign,
    read_business_file,
    read_state,
    set_customer_worth,
    set_question,
    set_response_mode,
    slug,
    update_business,
    write_state,
)
from service.queries import get_business, get_campaign, list_businesses, list_campaigns
from service.waves import create_variant, draft_wave


def _refused(code: str):
    return pytest.raises(ValidationError, check=lambda e: e.code == code)


def _count(owner_url: str, table: str) -> int:
    with psycopg.connect(owner_url) as conn:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("select count(*) from {}").format(sql.Identifier(table)))
            row = cur.fetchone()
            assert row is not None
            return row[0]


def _campaign_column(owner_url: str, table: str, row_id) -> object:
    with psycopg.connect(owner_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("select campaign_id from {} where id = %s").format(
                    sql.Identifier(table)
                ),
                (row_id,),
            )
            row = cur.fetchone()
            assert row is not None
            return row[0]


def _ready_campaign(name: str = "Spring push"):
    business_id = create_business("Acme Plumbing")
    campaign_id = create_campaign(business_id, name)
    set_question(campaign_id, "Does a free estimate beat $50 off?")
    set_response_mode(campaign_id, "page")
    set_customer_worth(campaign_id, 40000)
    return business_id, campaign_id


def _future():
    return datetime.now(UTC).date() + timedelta(days=5)


# --- 1.1 a business ------------------------------------------------------------


def test_a_business_is_created_and_read_back(clean_db):
    business_id = create_business(
        "Acme Plumbing",
        phone="(818) 555-0142",
        web_address="https://acme.example",
        licence="CSLB 123456",
        town="Burbank",
    )
    business = get_business(business_id)
    assert business.id == business_id
    assert business.name == "Acme Plumbing"
    assert business.phone_e164 == "+18185550142"
    assert business.web_address == "https://acme.example"
    assert business.licence == "CSLB 123456"
    assert business.town == "Burbank"
    assert business.page_name is None


def test_a_business_needs_only_a_name(clean_db):
    business = get_business(create_business("Acme Plumbing"))
    assert business.phone_e164 is None
    assert business.town is None


def test_a_phone_that_does_not_parse_is_refused(clean_db, owner_url):
    with _refused("bad_phone"):
        create_business("Acme Plumbing", phone="555-0142")
    assert _count(owner_url, "businesses") == 0


def test_a_business_is_updated(clean_db):
    business_id = create_business("Acme Plumbing")
    update_business(business_id, town="Glendale", phone="818 555 0142")
    business = get_business(business_id)
    assert business.town == "Glendale"
    assert business.phone_e164 == "+18185550142"
    assert business.name == "Acme Plumbing"


def test_an_update_refuses_a_bad_phone_an_unknown_field_and_an_unknown_business(clean_db):
    business_id = create_business("Acme Plumbing")
    with _refused("bad_phone"):
        update_business(business_id, phone="nope")
    with _refused("bad_field"):
        update_business(business_id, page_name="acme")
    with _refused("no_business"):
        update_business(uuid4(), town="Glendale")


def test_businesses_are_listed_oldest_first(clean_db):
    first = create_business("Acme Plumbing")
    second = create_business("Best Roofing")
    assert [b.id for b in list_businesses()] == [first, second]


def test_an_unknown_business_is_refused(clean_db):
    with _refused("no_business"):
        get_business(uuid4())


def test_a_claimed_page_name_is_read_back(clean_db):
    business_id = create_business("Acme Plumbing")
    claim_page_name(business_id, "acme-plumbing")
    assert get_business(business_id).page_name == "acme-plumbing"


@pytest.mark.parametrize(
    "page_name",
    ["Acme", "-acme", "acme-", "acme plumbing", "acme.plumbing", "a" * 64, ""],
)
def test_a_page_name_that_is_not_a_dns_label_is_refused(clean_db, page_name):
    business_id = create_business("Acme Plumbing")
    with _refused("bad_page_name"):
        claim_page_name(business_id, page_name)
    assert get_business(business_id).page_name is None


def test_a_63_character_page_name_is_allowed(clean_db):
    business_id = create_business("Acme Plumbing")
    claim_page_name(business_id, "a" * 63)
    assert get_business(business_id).page_name == "a" * 63


def test_a_page_name_another_business_holds_is_refused(clean_db):
    holder = create_business("Acme Plumbing")
    other = create_business("Acme Plumbing of Glendale")
    claim_page_name(holder, "acme")
    with _refused("page_name_taken"):
        claim_page_name(other, "acme")
    assert get_business(other).page_name is None


def test_a_business_may_reclaim_its_own_page_name(clean_db):
    business_id = create_business("Acme Plumbing")
    claim_page_name(business_id, "acme")
    claim_page_name(business_id, "acme")
    assert get_business(business_id).page_name == "acme"


# --- 1.2 a campaign and its folder ---------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Spring Push", "spring-push"),
        ("  Spring -- push!  ", "spring-push"),
        ("../x", "x"),
        ("Joe's #1 Plumbing", "joe-s-1-plumbing"),
    ],
)
def test_slug_keeps_lowercase_letters_digits_and_single_hyphens(text, expected):
    assert slug(text) == expected


@pytest.mark.parametrize("text", ["", "   ", "!!!", "../.."])
def test_slug_refuses_text_with_nothing_to_keep(text):
    with _refused("bad_name"):
        slug(text)


def test_a_campaign_is_a_draft_row_and_a_folder(clean_db, campaigns_root):
    business_id = create_business("Acme Plumbing")
    campaign_id = create_campaign(business_id, "Spring Push")

    campaign = get_campaign(campaign_id)
    assert campaign.business_id == business_id
    assert campaign.name == "Spring Push"
    assert campaign.status == "draft"
    assert campaign.question is None
    assert campaign.response_mode is None
    assert campaign.customer_worth_cents is None
    assert campaign.folder == f"acme-plumbing-{str(business_id)[:8]}/spring-push"

    folder = campaigns_root / campaign.folder
    assert (folder / "cards").is_dir()
    assert (folder / "reports").is_dir()
    assert (folder / "current-state.md").read_text() == ""


def test_two_businesses_of_one_name_do_not_share_a_folder(clean_db):
    first = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    second = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    assert get_campaign(first).folder != get_campaign(second).folder


def test_a_business_keeps_its_folder_when_it_is_renamed(clean_db):
    business_id = create_business("Acme Plumbing")
    first = create_campaign(business_id, "Spring Push")
    update_business(business_id, name="Acme Plumbing and Drain")
    second = create_campaign(business_id, "Summer Push")
    assert Path(get_campaign(second).folder).parent == Path(get_campaign(first).folder).parent


def test_a_second_campaign_of_the_same_name_is_refused(clean_db, campaigns_root, owner_url):
    business_id = create_business("Acme Plumbing")
    create_campaign(business_id, "Spring Push")
    with _refused("duplicate_name"):
        create_campaign(business_id, "Spring Push")
    assert _count(owner_url, "campaigns") == 1
    business_folder = campaigns_root / f"acme-plumbing-{str(business_id)[:8]}"
    assert [p.name for p in business_folder.iterdir() if p.is_dir()] == ["spring-push"]


def test_a_campaign_whose_slug_collides_is_refused(clean_db, campaigns_root, owner_url):
    business_id = create_business("Acme Plumbing")
    create_campaign(business_id, "Spring Push")
    with _refused("duplicate_name"):
        create_campaign(business_id, "spring-push!")
    assert _count(owner_url, "campaigns") == 1
    business_folder = campaigns_root / f"acme-plumbing-{str(business_id)[:8]}"
    assert [p.name for p in business_folder.iterdir() if p.is_dir()] == ["spring-push"]


def test_campaigns_are_listed_for_their_business_only(clean_db):
    acme = create_business("Acme Plumbing")
    best = create_business("Best Roofing")
    spring = create_campaign(acme, "Spring Push")
    summer = create_campaign(acme, "Summer Push")
    create_campaign(best, "Spring Push")
    assert [c.id for c in list_campaigns(acme)] == [spring, summer]


def test_a_campaign_for_an_unknown_business_is_refused(clean_db, campaigns_root):
    with _refused("no_business"):
        create_campaign(uuid4(), "Spring Push")
    assert list(campaigns_root.iterdir()) == []


def test_an_unknown_campaign_is_refused(clean_db):
    with _refused("no_campaign"):
        get_campaign(uuid4())


def test_a_campaign_name_cannot_leave_the_root(clean_db, campaigns_root):
    campaign_id = create_campaign(create_business("../../Acme"), "../x")
    folder = (campaigns_root / get_campaign(campaign_id).folder).resolve()
    assert folder.is_relative_to(campaigns_root.resolve())
    assert [p.name for p in campaigns_root.parent.iterdir()] == [campaigns_root.name]


def test_a_campaign_name_with_nothing_to_keep_is_refused(clean_db, owner_url):
    business_id = create_business("Acme Plumbing")
    with _refused("bad_name"):
        create_campaign(business_id, "!!!")
    assert _count(owner_url, "campaigns") == 0


def test_an_unwritable_root_leaves_no_row(clean_db, campaigns_root, owner_url):
    business_id = create_business("Acme Plumbing")
    campaigns_root.chmod(0o500)
    try:
        with pytest.raises(OSError):
            create_campaign(business_id, "Spring Push")
    finally:
        campaigns_root.chmod(0o700)
    assert _count(owner_url, "campaigns") == 0


def test_an_unset_root_is_an_error_not_a_default(clean_db, monkeypatch, owner_url):
    business_id = create_business("Acme Plumbing")
    monkeypatch.delenv("CAMPAIGNS_ROOT")
    with pytest.raises(RuntimeError, match="CAMPAIGNS_ROOT"):
        create_campaign(business_id, "Spring Push")
    assert _count(owner_url, "campaigns") == 0


# --- 1.3 the campaign's record -------------------------------------------------


def test_the_question_the_response_mode_and_the_worth_round_trip(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    set_question(campaign_id, "Does a free estimate beat $50 off?")
    set_response_mode(campaign_id, "both")
    set_customer_worth(campaign_id, 40000)
    campaign = get_campaign(campaign_id)
    assert campaign.question == "Does a free estimate beat $50 off?"
    assert campaign.response_mode == "both"
    assert campaign.customer_worth_cents == 40000


@pytest.mark.parametrize("question", ["", "   "])
def test_an_empty_question_is_refused(clean_db, question):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with _refused("empty_question"):
        set_question(campaign_id, question)
    assert get_campaign(campaign_id).question is None


@pytest.mark.parametrize("mode", ["page", "call", "both"])
def test_each_response_mode_is_accepted(clean_db, mode):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    set_response_mode(campaign_id, mode)
    assert get_campaign(campaign_id).response_mode == mode


def test_an_unknown_response_mode_is_refused(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with _refused("bad_response_mode"):
        set_response_mode(campaign_id, "email")
    assert get_campaign(campaign_id).response_mode is None


@pytest.mark.parametrize("cents", [0, -1])
def test_a_customer_worth_that_is_not_positive_is_refused(clean_db, cents):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with _refused("bad_worth"):
        set_customer_worth(campaign_id, cents)
    assert get_campaign(campaign_id).customer_worth_cents is None


def test_every_setter_refuses_an_unknown_campaign(clean_db):
    with _refused("no_campaign"):
        set_question(uuid4(), "a question")
    with _refused("no_campaign"):
        set_response_mode(uuid4(), "page")
    with _refused("no_campaign"):
        set_customer_worth(uuid4(), 40000)
    with _refused("no_campaign"):
        activate_campaign(uuid4())
    with _refused("no_campaign"):
        end_campaign(uuid4(), "a lesson")


def test_a_ready_campaign_is_activated(clean_db):
    _, campaign_id = _ready_campaign()
    activate_campaign(campaign_id)
    assert get_campaign(campaign_id).status == "active"


def test_activation_names_everything_missing_at_once(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with pytest.raises(ValidationError) as refusal:
        activate_campaign(campaign_id)
    assert refusal.value.code == "not_ready"
    message = str(refusal.value)
    assert "question" in message
    assert "response mode" in message
    assert "customer worth" in message
    assert get_campaign(campaign_id).status == "draft"


def test_activation_names_only_what_is_missing(clean_db):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    set_question(campaign_id, "Does a free estimate beat $50 off?")
    with pytest.raises(ValidationError) as refusal:
        activate_campaign(campaign_id)
    message = str(refusal.value)
    assert "question" not in message
    assert "response mode" in message
    assert "customer worth" in message


def test_ending_a_campaign_records_its_lesson(clean_db):
    business_id, campaign_id = _ready_campaign()
    activate_campaign(campaign_id)
    end_campaign(campaign_id, "A free estimate drew twice the calls of $50 off.")
    assert get_campaign(campaign_id).status == "ended"
    assert "A free estimate drew twice the calls of $50 off." in read_business_file(business_id)


def test_an_ended_campaign_cannot_be_activated_or_ended_again(clean_db):
    business_id, campaign_id = _ready_campaign()
    end_campaign(campaign_id, "first lesson")
    with _refused("campaign_ended"):
        activate_campaign(campaign_id)
    with _refused("campaign_ended"):
        end_campaign(campaign_id, "second lesson")
    assert get_campaign(campaign_id).status == "ended"
    assert "second lesson" not in read_business_file(business_id)


# --- 1.4 the campaign's files --------------------------------------------------


def test_the_state_file_is_written_then_read(clean_db, campaigns_root):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    assert read_state(campaign_id) == ""
    write_state(campaign_id, "# Spring Push\n\nWaiting on the card.\n")
    assert read_state(campaign_id) == "# Spring Push\n\nWaiting on the card.\n"
    on_disk = campaigns_root / get_campaign(campaign_id).folder / "current-state.md"
    assert on_disk.read_text() == "# Spring Push\n\nWaiting on the card.\n"


def test_a_second_write_replaces_the_first_whole(clean_db, campaigns_root):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    write_state(campaign_id, "a long first version of the state\n")
    write_state(campaign_id, "short\n")
    assert read_state(campaign_id) == "short\n"
    folder = campaigns_root / get_campaign(campaign_id).folder
    assert sorted(p.name for p in folder.iterdir()) == ["cards", "current-state.md", "reports"]


def test_a_business_with_no_lessons_reads_as_empty(clean_db):
    assert read_business_file(create_business("Acme Plumbing")) == ""


def test_a_lesson_is_appended_and_earlier_lines_survive(clean_db):
    business_id = create_business("Acme Plumbing")
    create_campaign(business_id, "Spring Push")
    append_lesson(business_id, "Tuesday drops out-pull Friday drops.")
    append_lesson(business_id, "A free estimate beats $50 off.")
    assert read_business_file(business_id) == (
        "Tuesday drops out-pull Friday drops.\nA free estimate beats $50 off.\n"
    )


def test_the_files_of_an_unknown_campaign_or_business_are_refused(clean_db):
    with _refused("no_campaign"):
        read_state(uuid4())
    with _refused("no_campaign"):
        write_state(uuid4(), "text")
    with _refused("no_business"):
        read_business_file(uuid4())
    with _refused("no_business"):
        append_lesson(uuid4(), "a lesson")


# --- 1.5 a card and a mailing inside a campaign --------------------------------


def test_a_variant_made_inside_a_campaign_carries_its_id(clean_db, owner_url):
    _, campaign_id = _ready_campaign()
    variant_id = create_variant("free-estimate", "tests the offer", {"copy": "A"}, campaign_id=campaign_id)
    assert _campaign_column(owner_url, "variants", variant_id) == campaign_id


def test_a_mailing_made_inside_a_campaign_carries_its_id(clean_db, owner_url):
    _, campaign_id = _ready_campaign()
    variant_id = create_variant("free-estimate", "tests the offer", {"copy": "A"}, campaign_id=campaign_id)
    wave_id = draft_wave(
        "spring-1", 1, {"trade": ["plumber"]}, {str(variant_id): 1.0}, _future(),
        campaign_id=campaign_id,
    )
    assert _campaign_column(owner_url, "waves", wave_id) == campaign_id


def test_a_campaign_with_no_question_takes_no_card_and_no_mailing(clean_db, owner_url):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with _refused("no_hypothesis"):
        create_variant("free-estimate", "tests the offer", {"copy": "A"}, campaign_id=campaign_id)
    with _refused("no_hypothesis"):
        draft_wave("spring-1", 1, {"trade": ["plumber"]}, {}, _future(), campaign_id=campaign_id)
    assert _count(owner_url, "variants") == 0
    assert _count(owner_url, "waves") == 0


def test_an_unknown_campaign_takes_no_card_and_no_mailing(clean_db, owner_url):
    with _refused("no_campaign"):
        create_variant("free-estimate", "tests the offer", {"copy": "A"}, campaign_id=uuid4())
    with _refused("no_campaign"):
        draft_wave("spring-1", 1, {"trade": ["plumber"]}, {}, _future(), campaign_id=uuid4())
    assert _count(owner_url, "variants") == 0
    assert _count(owner_url, "waves") == 0


def test_a_variant_and_a_mailing_made_the_old_way_carry_no_campaign(clean_db, owner_url):
    variant_id = create_variant("free-estimate", "tests the offer", {"copy": "A"})
    wave_id = draft_wave("spring-1", 1, {"trade": ["plumber"]}, {str(variant_id): 1.0}, _future())
    assert _campaign_column(owner_url, "variants", variant_id) is None
    assert _campaign_column(owner_url, "waves", wave_id) is None


# --- 13.2 reserved page names ---------------------------------------------------------


@pytest.mark.parametrize("name", ["app", "www", "api", "admin", "mail", "desk"])
def test_a_reserved_page_name_is_refused(clean_db, monkeypatch, name):
    monkeypatch.setenv("PRIVATE_HOST", "desk.pages.example")
    business_id = create_business("Acme Plumbing")
    with _refused("reserved_page_name"):
        claim_page_name(business_id, name)
    assert get_business(business_id).page_name is None


def test_a_name_that_only_contains_a_reserved_word_is_allowed(clean_db, monkeypatch):
    monkeypatch.setenv("PRIVATE_HOST", "desk.pages.example")
    business_id = create_business("Acme Plumbing")
    claim_page_name(business_id, "appleton-plumbing")
    assert get_business(business_id).page_name == "appleton-plumbing"


# --- 13.4 the business's name ---------------------------------------------------------


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_blank_business_name_is_refused_and_the_old_one_kept(clean_db, blank):
    business_id = create_business("Acme Plumbing")
    with _refused("bad_name"):
        update_business(business_id, name=blank, town="Glendale")
    business = get_business(business_id)
    assert (business.name, business.town) == ("Acme Plumbing", None)


def test_a_name_another_business_holds_is_refused_whatever_its_case(clean_db):
    create_business("Bolt Electric")
    business_id = create_business("Acme Plumbing")
    with _refused("name_taken"):
        update_business(business_id, name="  bolt electric ")
    assert get_business(business_id).name == "Acme Plumbing"


def test_a_new_name_is_trimmed_and_a_business_may_keep_its_own(clean_db):
    business_id = create_business("Acme Plumbing")
    update_business(business_id, name="  Acme Plumbing and Drain ")
    assert get_business(business_id).name == "Acme Plumbing and Drain"
    update_business(business_id, name="ACME PLUMBING AND DRAIN")
    assert get_business(business_id).name == "ACME PLUMBING AND DRAIN"


# --- 13.5 the way of answering, before any approval -----------------------------------


def test_the_way_of_answering_may_change_while_nothing_is_approved(clean_db):
    _, campaign_id = _ready_campaign()
    set_response_mode(campaign_id, "call")
    set_response_mode(campaign_id, "both")
    assert get_campaign(campaign_id).response_mode == "both"
