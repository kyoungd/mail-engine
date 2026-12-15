"""Stage 12 gate (implementation-plan.md 12.2): migration 0020. A phone, a seed key, a
directory record, a card's name and a mailing's name are each unique within their
business or campaign, and no longer across the database. Rows with no business keep
the older rule."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from service.campaigns import create_business, create_campaign

OWNED = ("contacts", "intake_overture", "list_fetches", "suppression_tombstones")
INDEXES = (
    "contacts_phone_unique", "contacts_business_phone_unique",
    "contacts_seed_key_key", "contacts_business_seed_key",
    "intake_overture_list_key_key", "intake_overture_business_list_key",
    "variants_name_key", "variants_campaign_name_key",
    "waves_name_active_key", "waves_campaign_name_active_key",
)


@pytest.fixture()
def two(clean_db, campaigns_root):
    one, other = create_business("Acme Plumbing"), create_business("Bolt Electric")
    return (one, create_campaign(one, "Spring Push")), (other, create_campaign(other, "Spring Push"))


def _refused_twice(conn, statement: str, first: tuple, second: tuple) -> None:
    """The statement succeeds for `first` and for `second`, and is refused when `first`
    is given again."""
    with conn.cursor() as cur:
        cur.execute(statement, first)
        cur.execute(statement, second)
        with pytest.raises(psycopg.errors.UniqueViolation):
            cur.execute(statement, first)
    conn.rollback()


@pytest.mark.parametrize("table", OWNED)
def test_the_four_tables_carry_an_optional_business(owner_conn, table):
    with owner_conn.cursor() as cur:
        cur.execute(
            "select is_nullable from information_schema.columns "
            "where table_name = %s and column_name = 'business_id'",
            (table,),
        )
        assert cur.fetchone() == ("YES",)


@pytest.mark.parametrize("index", INDEXES)
def test_each_rule_has_its_index_and_every_one_is_unique(owner_conn, index):
    with owner_conn.cursor() as cur:
        cur.execute("select indexdef from pg_indexes where indexname = %s", (index,))
        row = cur.fetchone()
    assert row is not None and row[0].startswith("CREATE UNIQUE INDEX")


def test_a_phone_is_unique_within_a_business_and_not_across(two, owner_conn):
    (one, _), (other, _) = two
    statement = "insert into contacts (source, phone_e164, business_id) values ('x', '+18185550001', %s)"
    _refused_twice(owner_conn, statement, (one,), (other,))


def test_a_phone_with_no_business_keeps_the_older_rule(two, owner_conn):
    (one, _), _ = two
    with owner_conn.cursor() as cur:
        cur.execute("insert into contacts (source, phone_e164) values ('x', '+18185550001')")
        cur.execute(
            "insert into contacts (source, phone_e164, business_id) values ('x', '+18185550001', %s)",
            (one,),
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            cur.execute("insert into contacts (source, phone_e164) values ('x', '+18185550001')")
    owner_conn.rollback()


def test_a_seed_key_is_unique_within_a_business_and_not_across(two, owner_conn):
    (one, _), (other, _) = two
    statement = (
        "insert into contacts (source, is_seed, seed_key, business_id) "
        "values ('seed', true, 'seed-owner', %s)"
    )
    _refused_twice(owner_conn, statement, (one,), (other,))


def test_a_directory_record_is_unique_within_a_business_and_not_across(two, owner_conn):
    (one, _), (other, _) = two
    with owner_conn.cursor() as cur:
        cur.execute("insert into contacts (source) values ('overture-x') returning id")
        row = cur.fetchone()
        assert row is not None
    statement = (
        "insert into intake_overture (list_key, contact_id, business_id) "
        f"values ('overture-a', '{row[0]}', %s)"
    )
    _refused_twice(owner_conn, statement, (one,), (other,))


def test_a_card_s_name_is_unique_within_a_campaign_and_not_across(two, owner_conn):
    (_, one), (_, other) = two
    statement = (
        "insert into variants (name, hypothesis, creative, campaign_id) "
        "values ('headline-led', 'h', '{}', %s)"
    )
    _refused_twice(owner_conn, statement, (one,), (other,))


def test_a_mailing_s_name_is_unique_within_a_campaign_and_not_across(two, owner_conn):
    (_, one), (_, other) = two
    when = datetime.now(UTC).date() + timedelta(days=5)
    statement = (
        "insert into waves (name, drop_number, audience_rule, variant_split, scheduled_for, "
        f"campaign_id) values ('spring-1', 1, '{{}}', '{{}}', '{when}', %s)"
    )
    _refused_twice(owner_conn, statement, (one,), (other,))
