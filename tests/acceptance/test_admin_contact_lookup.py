"""The admin finds a contact by phone: GET /v1/admin/contacts?phone=…
(request-admin-contact-lookup.md, L1-L4; decision 5.5)."""

from tests.acceptance import test_api
from tests.acceptance.test_api import (
    DK, LA_ZONE, WK, _act, _batch, _contact, _count, _get, _ok, _refused, _sql,
)
from tests.factories import new_contact

api, reps = test_api.api, test_api.reps

ADMIN = {"key": WK, "admin": "young"}
DENVER = "America/Denver"


def _lookup(api, phone, **asker):
    return _get(api, "/admin/contacts", params={"phone": phone}, **(asker or ADMIN))


def test_a_phone_held_by_a_rep(api, reps, owner_conn):
    rep = reps()
    contact = _contact(owner_conn, business="Reseda Rooter", phone="+18185557201")
    _batch(rep, contact)

    assert _ok(_lookup(api, "+18185557201")) == {"contact": {
        "id": str(contact), "business": "Reseda Rooter", "phone": "+18185557201",
        "held_by": "rep", "rep": {"sales_rep_id": rep.sid, "name": rep.name},
        "zone": None, "zones": [LA_ZONE],
    }}


def test_a_phone_held_by_the_house(api, owner_conn):
    contact = _contact(owner_conn, business="Van Nuys Electric", phone="+18185557202")

    assert _ok(_lookup(api, "+18185557202")) == {"contact": {
        "id": str(contact), "business": "Van Nuys Electric", "phone": "+18185557202",
        "held_by": "house", "rep": None,
        "zone": None, "zones": [LA_ZONE],
    }}


def test_a_phone_in_another_format_finds_the_same_contact(api, owner_conn):
    contact = _contact(owner_conn, phone="+18185557203")
    for typed in ("(818) 555-7203", "818-555-7203", "8185557203", "1 818 555 7203"):
        assert _ok(_lookup(api, typed))["contact"]["id"] == str(contact), typed


def test_a_seed_or_no_such_phone_is_no_contact(api, owner_conn):
    with owner_conn.cursor() as cur:
        new_contact(cur, phone_e164="+18185557204", is_seed=True)
        new_contact(cur, phone_e164="+18185557205", is_seed=True)
    owner_conn.commit()
    real = _contact(owner_conn, phone="+18185557205")

    _refused(_lookup(api, "+18185557204"), 404, "no_contact")
    _refused(_lookup(api, "+18185559999"), 404, "no_contact")
    _refused(_lookup(api, "12345"), 404, "no_contact")
    assert _ok(_lookup(api, "+18185557205"))["contact"]["id"] == str(real)


def test_only_an_admin_on_the_website_key_may_look(api, reps, owner_conn):
    rep = reps()
    _contact(owner_conn, phone="+18185557206")

    _refused(_lookup(api, "+18185557206", key=DK, admin="young"), 403, "wrong_key")
    _refused(_lookup(api, "+18185557206", key=WK), 403, "no_admin")
    _refused(_get(api, "/admin/contacts", params={"phone": "+18185557206"}, rep=rep),
             403, "wrong_key")
    _refused(_get(api, "/admin/contacts", **ADMIN), 400, "bad_request")


def test_the_lookup_writes_nothing(api, owner_conn):
    contact = _contact(owner_conn, phone="+18185557207")
    tables = ("events", "api_requests", "contact_zones", "contacts")
    before = {t: _count(owner_conn, f"select count(*) from {t}") for t in tables}
    state = _sql(owner_conn, "select * from contacts where id = %s", (contact,))

    _ok(_lookup(api, "+18185557207"))

    assert {t: _count(owner_conn, f"select count(*) from {t}") for t in tables} == before
    assert _sql(owner_conn, "select * from contacts where id = %s", (contact,)) == state


def test_after_an_admin_sets_the_zone_the_lookup_answers_it(api, owner_conn):
    contact = _contact(owner_conn, phone="+18185557208")

    assert _ok(_act(api, f"/admin/contacts/{contact}/zone", {"zone": DENVER},
                    **ADMIN)) == {"result": "set"}

    found = _ok(_lookup(api, "+18185557208"))["contact"]
    assert (found["zone"], found["zones"]) == (DENVER, [DENVER])
