"""The chatbox's tables, grown by each migration of the implementation plan.
Migration 0016 (4.3): the list tables and the job rows."""

import os
from urllib.parse import urlsplit

import psycopg
import pytest

from service.campaigns import create_business, create_campaign

LIST_TABLES = ("list_fetches", "intake_overture", "lists", "list_members", "campaign_jobs")


@pytest.mark.parametrize("table", LIST_TABLES)
def test_the_list_tables_exist(owner_conn, table):
    with owner_conn.cursor() as cur:
        cur.execute("select to_regclass(%s)", (f"public.{table}",))
        row = cur.fetchone()
        assert row is not None and row[0] is not None


def test_intake_overture_has_the_shared_intake_shape_and_the_directory_columns(owner_conn):
    def columns(table: str) -> set[str]:
        with owner_conn.cursor() as cur:
            cur.execute(
                "select column_name from information_schema.columns where table_name = %s",
                (table,),
            )
            return {r[0] for r in cur.fetchall()}

    shared = columns("intake_cslb_ca")
    assert columns("intake_fbn_ca") == shared
    assert columns("intake_overture") == shared | {
        "overture_id", "category", "confidence", "source_licence",
    }


def test_one_primary_intake_row_for_a_contact(clean_db, owner_conn):
    with owner_conn.cursor() as cur:
        cur.execute("insert into contacts (source) values ('overture-x') returning id")
        row = cur.fetchone()
        assert row is not None
        cur.execute(
            "insert into intake_overture (list_key, contact_id, is_primary) values ('overture-a', %s, true)",
            (row[0],),
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            cur.execute(
                "insert into intake_overture (list_key, contact_id, is_primary) "
                "values ('overture-b', %s, true)",
                (row[0],),
            )
    owner_conn.rollback()


def test_one_running_job_for_a_campaign_and_kind(clean_db, owner_conn):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with owner_conn.cursor() as cur:
        cur.execute(
            "insert into campaign_jobs (campaign_id, kind) values (%s, 'list_fetch')",
            (campaign_id,),
        )
        cur.execute(
            "insert into campaign_jobs (campaign_id, kind) values (%s, 'address_check')",
            (campaign_id,),
        )
        cur.execute(
            "insert into campaign_jobs (campaign_id, kind, status) values (%s, 'list_fetch', 'done')",
            (campaign_id,),
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            cur.execute(
                "insert into campaign_jobs (campaign_id, kind) values (%s, 'list_fetch')",
                (campaign_id,),
            )
    owner_conn.rollback()


def test_a_job_status_is_one_of_three(clean_db, owner_conn):
    campaign_id = create_campaign(create_business("Acme Plumbing"), "Spring Push")
    with owner_conn.cursor() as cur:
        with pytest.raises(psycopg.errors.CheckViolation):
            cur.execute(
                "insert into campaign_jobs (campaign_id, kind, status) values (%s, 'x', 'paused')",
                (campaign_id,),
            )
    owner_conn.rollback()


def test_a_contact_is_on_a_list_once(owner_conn):
    with owner_conn.cursor() as cur:
        cur.execute(
            "select array_agg(a.attname order by a.attname) from pg_index i "
            "join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey) "
            "where i.indrelid = 'list_members'::regclass and i.indisprimary"
        )
        row = cur.fetchone()
        assert row is not None and row[0] == ["contact_id", "list_id"]


def test_the_read_only_role_can_read_the_list_tables(owner_conn):
    role = urlsplit(os.environ["READONLY_DATABASE_URL"]).username
    with owner_conn.cursor() as cur:
        for table in LIST_TABLES:
            cur.execute("select has_table_privilege(%s, %s, 'select')", (role, table))
            row = cur.fetchone()
            assert row is not None and row[0], table
