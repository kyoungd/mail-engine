# contact-engine Request for Change — Taking back a rep's contacts keeps the rep's own

**Date:** 2026-10-03
**For:** the contact-engine session (`marketing/mail-engine`, branch `contact-engine`). It
designs and builds this, as it did parts 1–7; where this request and its design differ,
its design wins once the operator approves it.
**From:** the dialer (the `nvermisscall` repository), found by the dialer's e2e suite
(`./test-dialer-e2e.sh`, scenario K3).
**Status:** built 2026-10-04 (gate `tests/acceptance/test_take_back_keeps_own.py`). §4 answered by the operator 2026-10-04: 1, keep today's behaviour; 2, a deactivated rep's own stay with the inactive rep.

## 1. Why

The admin's "Take back a rep's contacts" (the website's admin Dialer page →
`POST /v1/admin/reps/{sales_rep_id}/reclaim`) returns **every** contact the rep holds to the
house, the rep's own included. The dialer's e2e suite showed it on 2026-10-03: a contact
rep two added itself (`source = 'rep'`, a primary `intake_rep` row) was held by the house
after the take-back, with a `contact.reclaimed` event.

Decision 6.3 (`docs/active/sales-partner-dialer-decisions.md:98` in the dialer repository)
says: "A rep's own are never taken back." Part 4 records the current behaviour as a fact
(`04-assignment.md:90`: "`reclaim` returns all of a partner's holdings — the admin's 'take
contacts back'") and as an accepted gap (`04-assignment.md:235`, `:250`).

The operator, 2026-10-03, on whose a contact is:

> If the contact list belongs to the sales-rep, than they cannot be re-assigned to someone
> else. And their history is never shared.
>
> If the contact list belongs to NMC, than they can be shared with the new sales-rep.

Asked whether take-back should return only NMC's contacts (6.3 stands, contact-engine
changes) or everything (6.3's wording corrected), the operator chose the first: "(a). Yes."

## 2. The rule to build

| # | Rule |
|---|---|
| T1 | Taking back a rep's contacts returns only **NMC's** contacts the rep holds. "NMC's" is part 4's test: no primary `intake_rep` row (`_NMC_SQL`, `service/assignment.py:72-74`). |
| T2 | The rep's **own** contacts stay with the rep — owner, state, history, vouches unchanged; no custody event is written for them. |
| T3 | The answer is the number of contacts taken back (NMC's only), as today's route answers a count (`06a`, admin routes). |
| T4 | Everything else about the take-back is unchanged: the reason is required, one `contact.reclaimed` event per contact returned, the lock order (`order by id for update`), and it works on an inactive rep (Step 12). |

## 3. Where it applies

`service/assignment.py:497-515` (`reclaim`) has three callers; all three take back a rep's
contacts, so T1–T4 apply to all three through the one function:

| Caller | Where |
|---|---|
| The admin route | `web/api.py:632-639` — `POST /v1/admin/reps/{sales_rep_id}/reclaim` |
| The operator CLI | `jobs/assignment_cli.py:114` — `assignment_cli reclaim PARTNER --reason …` |
| The console menu | `jobs/console.py:370-375` — calls the CLI ("partnership ended") |

No API shape changes: the route, its body and its answer stay as they are.

## 4. Not in this request — questions for the operator

Part 4 lists two other paths that return a rep's own to the house (`04-assignment.md:235`,
`:250`): a DNC hit and a voice suppression. They are compliance returns, not a take-back,
and the operator decided only the take-back. **Please raise them with the operator** rather
than change them here:

1. Should a DNC hit or a voice suppression still return a rep's own to the house, or leave
   it with the rep, blocked?
2. With T2, a deactivated rep keeps their own contacts with an inactive partner. Is that
   the intent ("the contact list belongs to the sales-rep"), or should something else
   happen to a departing rep's own list?

## 5. Tests

Acceptance tests in `tests/acceptance/` (the partner-assignment and rep-intake suites
already call `reclaim`):

| Test | Expect |
|---|---|
| A rep holding NMC's contacts and their own is taken back | NMC's go to the house with `contact.reclaimed`; the own stay with the rep, no event; the count is NMC's only |
| A rep holding only their own | count 0; nothing moves |
| An inactive rep | as above (T4) |
| Existing tests that use `reclaim` to send a rep's own to the house | they now need another path (or the rep's own stays); each is the contact-engine session's to rework, not to loosen — `test_rep_intake.py:405-695` and others call `reclaim` on reps holding their own |
| The admin route | `POST /v1/admin/reps/{id}/reclaim` answers the NMC-only count |

## 6. After it lands — the dialer's side

The dialer repository then changes its e2e suite (not contact-engine's to do):

- **K3** (`website-storefront/e2e/specs/39-dialer.spec.ts`) already expects the rep's own
  to stay; it passes once this lands.
- **M3 and I2** (`tests/dialer-e2e/api_journeys.py`) used the take-back to move rep two's
  own contact to the house; their set-up changes to match T2.
- Docs: part 4's rows at `04-assignment.md:90`, `:235`, `:250` are contact-engine's to
  update with the design.
