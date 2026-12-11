"""Every place that names the intake tables, and what was decided for each
(implementation-plan.md 4.4). A source added to the registry and forgotten in one of
these would be mailable but unsearchable, or suppressed with a tombstone that has no
list key. This reads all of them and fails unless each matches the decision."""

import inspect

from jobs import verify_addresses
from service import assignment, contacts, lists, queries, waves

REGISTERED = {table for table, _ in contacts._SOURCE_EXACT.values()} | {
    table for _, (table, _) in contacts._SOURCE_PREFIX
}
# For mail only: never swept by the nightly address job (it pays for every address in
# every table it names) and never put on a partner's dialing sheet.
MAIL_ONLY = {"intake_overture"}


def test_the_registry_holds_the_three_sources():
    assert REGISTERED == {"intake_cslb_ca", "intake_fbn_ca", "intake_overture"}
    assert contacts.resolve_source("overture-2026-11-18.0") == ("intake_overture", contacts.PHONE)


def test_the_audience_reads_every_registered_table():
    assert set(waves._INTAKE_TABLES) == REGISTERED


def test_the_tombstone_finds_a_list_key_in_every_registered_table():
    assert set(contacts._TOMBSTONE_TABLES) == REGISTERED
    assert "_TOMBSTONE_TABLES" in inspect.getsource(contacts._primary_list_key)


def test_the_contact_search_reads_every_registered_table():
    source = inspect.getsource(queries.search_contacts)
    assert all(f"from {table}" in source for table in REGISTERED)


def test_the_nightly_address_sweep_leaves_mail_only_sources_out():
    assert set(verify_addresses.INTAKE_TABLES) == REGISTERED - MAIL_ONLY


def test_the_check_of_given_contacts_reads_every_registered_table():
    assert set(verify_addresses.CONTACT_MODE_TABLES) == REGISTERED
    assert set(lists._CHECKED_TABLES) == REGISTERED


def test_partner_dialing_leaves_mail_only_sources_out():
    assert set(assignment._INTAKE_TABLES) == REGISTERED - MAIL_ONLY
