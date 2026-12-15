"""A standing invariant (implementation-plan.md 4.6): NO AUDIENCE EVER CONTAINS A
CONTACT WHO MAY NOT BE MAILED, whatever rule selects it.

The database holds every kind of refusal at once. An audience is resolved for every
key of the rule grammar alone and for every pair. The forbidden set is worked out by
SQL written here, independently of the audience's own clauses, and its intersection
with every audience must be empty.

Where a contact is deleted, the delete is raw SQL: no verb deletes a contact, and the
delete is the adversarial point."""

from itertools import combinations
from uuid import uuid4

import pytest

from seams.directory import ListCriteria
from seams.fakes import FakeDirectory
from service.campaigns import create_business, create_campaign
from service.contacts import carry_refusals, suppress
from service.lists import fetch_and_build, latest_list
from service.waves import _AUDIENCE_KEYS, list_business, resolve_audience
from tests.factories import new_contact
from tests.places import phone, place

CRITERIA = ListCriteria(("plumbing",), postcodes=("91505",))
FORBIDDEN_SQL = """
with intake as (
  select contact_id, list_key, is_primary, deliverability from intake_cslb_ca
  union all select contact_id, list_key, is_primary, deliverability from intake_fbn_ca
  union all select contact_id, list_key, is_primary, deliverability from intake_overture
)
select c.id from contacts c
where c.is_seed = false and (
  c.do_not_mail
  or c.address_undeliverable
  or c.stage_snapshot = 'suppressed'
  or exists (select 1 from events e where e.contact_id = c.id and e.type = 'contact.opt_out')
  or exists (select 1 from suppression_tombstones t
             where t.channel = 'mail' and t.phone_e164 = c.phone_e164)
  or exists (select 1 from suppression_tombstones t join intake i on i.list_key = t.list_key
             where t.channel = 'mail' and i.contact_id = c.id)
  or exists (select 1 from intake i where i.contact_id = c.id and i.is_primary
             and i.deliverability = 'undeliverable')
)
"""


def _id(conn, n: int):
    with conn.cursor() as cur:
        cur.execute("select id from contacts where phone_e164 = %s", (phone(n),))
        row = cur.fetchone()
        assert row is not None
        return row[0]


@pytest.fixture()
def world(clean_db, campaigns_root, tmp_path, owner_conn):
    """Twelve directory contacts on one list and four licence contacts off it. Each
    kind of refusal is present; some contacts are mailable."""
    business = create_business("Acme Plumbing")
    campaign = create_campaign(business, "Spring Push")
    carry_refusals([(phone(8), None, "mail", "carried")], business)
    places = [place(n) for n in range(1, 13)]
    directory = FakeDirectory(places)
    fetch_and_build(campaign, directory, CRITERIA, str(tmp_path / "a"))

    suppress(_id(owner_conn, 2), "mail", "asked")
    suppress(_id(owner_conn, 3), "all", "lose my number")
    gone = _id(owner_conn, 4)
    suppress(gone, "mail", "asked, then deleted")
    with owner_conn.cursor() as cur:
        # A hard delete. No verb does this; raw SQL is the adversarial point.
        cur.execute("delete from events where contact_id = %s", (gone,))
        cur.execute("delete from list_members where contact_id = %s", (gone,))
        cur.execute("delete from intake_overture where contact_id = %s", (gone,))
        cur.execute("delete from contacts where id = %s", (gone,))
        cur.execute(
            "update intake_overture set deliverability = 'undeliverable', std_verified_at = now() "
            "where phone_e164 = %s", (phone(5),),
        )
        cur.execute("update contacts set address_undeliverable = true where phone_e164 = %s", (phone(6),))
        cur.execute("update contacts set do_not_mail = true where phone_e164 = %s", (phone(7),))
        cur.execute("update contacts set stage_snapshot = 'suppressed' where phone_e164 = %s", (phone(9),))
        new_contact(cur, phone_e164="+18185550101", segment="plumber-CA", addr_city="Burbank",
                    addr_zip="91505", business_id=business)
        new_contact(cur, phone_e164="+18185550102", segment="plumber-CA", do_not_mail=True,
                    addr_city="Burbank", addr_zip="91505", business_id=business)
        marked = new_contact(cur, phone_e164="+18185550103", segment="plumber-CA",
                             addr_city="Burbank", addr_zip="91505", business_id=business)
        new_contact(cur, phone_e164="+18185550104", segment="plumber-CA", addr_city="Burbank",
                    addr_zip="91505", business_id=business)
    owner_conn.commit()
    suppress(marked, "mail", "asked")

    fetch_and_build(campaign, FakeDirectory(places, release="2026-02-01.0"), CRITERIA,
                    str(tmp_path / "b"))
    return latest_list(campaign)


def _values(list_id) -> dict[str, object]:
    return {
        "segment": ["plumbing", "plumber-CA"],
        "trade": ["plumber"],
        "source": ["overture-2026-01-01.0", "overture-2026-02-01.0", "cslb"],
        "stage": ["prospect", "in_sequence", "suppressed"],
        "city": ["Burbank"],
        "zip_prefix": ["915"],
        "area_code": ["818"],
        "not_responded_to_wave": str(uuid4()),
        "list": str(list_id),
        "slice": 1,
        "fresh_in_campaign": str(uuid4()),
        "limit": 1000,
    }


def test_the_rules_below_cover_every_key_of_the_grammar(world):
    assert set(_values(world)) == _AUDIENCE_KEYS


def test_the_world_holds_refusals_and_mailable_contacts(world, owner_conn):
    with owner_conn.cursor() as cur:
        cur.execute(FORBIDDEN_SQL)
        forbidden = {r[0] for r in cur.fetchall()}
        cur.execute("select count(*) from contacts")
        row = cur.fetchone()
        assert row is not None
        everyone = resolve_audience(cur, {}, list_business(cur, world)).ids
    assert len(forbidden) == 10
    assert row[0] == 16
    assert len(everyone) == 6


def test_no_audience_for_any_key_or_pair_of_keys_holds_a_refusal(world, owner_conn):
    values = _values(world)

    def rule_of(*keys: str) -> dict[str, object]:
        """A slice is always a slice of a list, so it brings its list."""
        made = {key: values[key] for key in keys}
        if "slice" in made:
            made["list"] = values["list"]
        return made

    rules = [{}] + [rule_of(key) for key in values] + [
        rule_of(a, b) for a, b in combinations(values, 2)
    ]
    assert len(rules) == 1 + 12 + 66
    reached = set()
    with owner_conn.cursor() as cur:
        cur.execute("update list_members set slice = 1 where list_id = %s", (world,))
        cur.execute(FORBIDDEN_SQL)
        forbidden = {r[0] for r in cur.fetchall()}
        for rule in rules:
            audience = set(resolve_audience(cur, rule, list_business(cur, world)).ids)
            assert not audience & forbidden, rule
            reached |= audience
    assert len(reached) == 6


def test_the_list_s_audience_is_its_mailable_members_and_no_one_else(world, owner_conn):
    with owner_conn.cursor() as cur:
        audience = resolve_audience(cur, {"list": str(world)}).ids
        cur.execute(
            "select phone_e164 from contacts where id = any(%s) order by 1", (audience,)
        )
        assert [r[0] for r in cur.fetchall()] == [phone(n) for n in (1, 10, 11, 12)]
