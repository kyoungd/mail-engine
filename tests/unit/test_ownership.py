"""Stage 12 (implementation-plan.md 12.1): every table is named once in the ownership
map, as a business's own or as the system's. A table added by a later migration and
not classified fails here."""

from domain.ownership import OWNED_BY_COLUMN, OWNED_THROUGH, SYSTEM


def _tables(conn) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("select tablename from pg_tables where schemaname = 'public'")
        return {r[0] for r in cur.fetchall()}


def _columns(conn, table: str) -> set[str]:
    with conn.cursor() as cur:
        cur.execute(
            "select column_name from information_schema.columns "
            "where table_schema = 'public' and table_name = %s",
            (table,),
        )
        return {r[0] for r in cur.fetchall()}


def test_every_table_in_the_database_is_in_the_map(owner_conn):
    classified = set(OWNED_BY_COLUMN) | set(OWNED_THROUGH) | set(SYSTEM)
    assert _tables(owner_conn) - classified == set()
    assert classified - _tables(owner_conn) == set()


def test_no_table_is_classified_twice():
    names = [*OWNED_BY_COLUMN, *OWNED_THROUGH, *SYSTEM]
    assert len(names) == len(set(names))


def test_the_column_that_names_the_business_exists(owner_conn):
    for table, column in OWNED_BY_COLUMN.items():
        assert column in _columns(owner_conn, table), (table, column)


def test_a_table_reached_through_a_parent_names_a_real_column_and_an_owned_parent(owner_conn):
    for table, (column, parent) in OWNED_THROUGH.items():
        assert column in _columns(owner_conn, table), (table, column)
        assert parent in OWNED_BY_COLUMN or parent in OWNED_THROUGH, (table, parent)
