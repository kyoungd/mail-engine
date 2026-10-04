# contact-engine Request for Change — The admin finds a contact by phone

**Date:** 2026-10-04
**For:** the contact-engine session (`marketing/mail-engine`, branch `contact-engine`). It
designs and builds this, as it did parts 1–7; where this request and its design differ,
its design wins once the operator approves it.
**From:** the dialer (the `nvermisscall` repository), found by the dialer's e2e suite
(`./test-dialer-e2e.sh`, scenario K3).
**Status:** built 2026-10-04 (gate `tests/acceptance/test_admin_contact_lookup.py`). Answer: `{"contact": {id, business, phone, held_by, rep, zone, zones}}`; an unparseable phone answers 404 `no_contact`.

## 1. Why

Decision 5.5 (`docs/active/sales-partner-dialer-decisions.md:89` in the dialer repository):
"The rep who holds the contact can set its zone, as an admin can." contact-engine has the
admin's half: `POST /v1/admin/contacts/{id}/zone` (`web/api.py:623-630`, recorded in
`contact_zones` with the admin's actor). The website's admin Dialer page cannot use it: it
needs the contact's id, and no admin route gives one. The admin knows the business by its
phone; the only admin lookup by phone, `GET /v1/admin/do-not-call/{phone}`, answers DNC
entries, not the contact.

The operator chose, 2026-10-04, to ask contact-engine for a lookup by phone (option A),
then build the admin's "Set a contact's zone" on the website.

## 2. What to build

| # | Rule |
|---|---|
| L1 | An admin route that finds a contact by phone: `GET /v1/admin/contacts?phone=…` (or a shape the design prefers). The phone is normalized as `dnc_history` does (`to_e164`, `service/dnc.py:198`). |
| L2 | Seed contacts are not answered. Among the rest a phone is unique (`contacts_phone_unique`), so the answer is one contact or none: 404 `no_contact`. |
| L3 | The answer carries what the admin needs to set the zone and to be sure it is the right business: the contact's id, business name, phone, who holds it (the rep's `sales_rep_id` and name, or the house), its zone now (none if never set), and the zones it can be given (as the card's `zones`). |
| L4 | Admin only (`X-Admin`), read only, as the other admin reads (`admin_read`). Nothing is written by the lookup. |

## 3. Not in this request

- The zone route itself is unchanged.
- No search by name or partial phone; one phone, one answer.

## 4. Tests

| Test | Expect |
|---|---|
| A phone held by a rep | the contact, its holder, its zone (or none) |
| A phone held by the house | the same, the house as holder |
| A phone typed in another format (`(818) 555-0101`) | the same contact |
| A seed's phone, or no such phone | 404 `no_contact` |
| A rep's key, or no `X-Admin` | refused, as the other admin routes |
| After `POST /admin/contacts/{id}/zone` | the lookup answers the new zone |

## 5. After it lands — the dialer's side

The dialer repository then builds (not contact-engine's to do), each step on its own approval:

- The website's admin pass-through (`website/src/lib/nmc-dialer-proxy.ts:417`, `ADMIN_ALLOWLIST`)
  allows the lookup and `POST /admin/contacts/:id/zone`.
- The admin Dialer page gets "Set a contact's zone": a phone, the contact found, a zone, Save.
- **K3** (`website-storefront/e2e/specs/39-dialer.spec.ts:205`) passes its zone check then;
  `docs/active/contact-engine-api.md` §3.6 adds the route.
