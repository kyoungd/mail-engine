# The implementation plan — from an empty system to one real campaign

*The execution brief for the Direct Marketing chatbox. The design is in `PRD.md`, the
five flow documents (`list-flow.md`, `card-flow.md`, `landing-flow.md`,
`report-flow.md`, `chat-flow.md`), the two rules files, `use-cases.md`, and
`database-plan.md`. This document breaks that design into steps and sub-steps and
gives each one a design, a build order, and its tests. Where this plan and a design
document disagree and §3 does not already say which wins, stop and ask; do not settle
it silently.*

**Status, 2026-12-10.** The stage order was approved by the operator that day. The
breakdown below was written after it and revised through two rounds of independent
review (§9). One change to the approved order came out of the review: the landing
page (was stage 6) is built before the cycle and the approval (was stage 5), because
the second and third mailings leave out whoever responded, and responses are recorded
by the landing page. The operator agreed, and both stages are built.

**Status, 2026-12-12.** Stages 0 to 8 are built and stage 9 is begun. The operator's
design review of that day (`decisions.md`) rewrote `PRD.md` and added stages 12 to 18
(§10), which come before the first real mailing or soon after it. Where §1 to §9
describe something a later stage replaces, a note in italics says so.

Approving this plan approves no test, no migration, no live key, and no mailing: each
has its own gate (§2).

---

## 1. The rule the operator set

> "Assume that I have nothing. I need to go through all the system. And that is how it
> should be for testing."

The first campaign is the operator's own and starts from an empty system. The list is
built from the open directory, the landing page is built and served here, and the
operator signs in by emailed link. No held contact is loaded into the chatbox's
database. The one thing carried over is the record of who asked not to be mailed
(step 4.11): starting empty must not forget a refusal. *Since 2026-12-12 a refusal
belongs to the business it was made to (stage 12). The earlier refusals were all made
to nevermisscall, so they are carried in for that business, before its first mailing
(18.2), and not into the first campaign, which is another business's and starts with
none.*

**Done** (PRD §9, as rewritten 2026-12-12) is one real campaign in which all of this
happened for real, whatever the readout says, and without the operator touching the
database or the code: cards were printed and delivered and the owner's own copy
arrived; a page visit and a form response were traced back to their card; a "don't
mail me again" was honoured; both reports were produced. That is `use-cases.md` case
3, steps 1 to 27, with a stop request made on the page. The later steps (the second
and third mailings, the final readout, ending and export) are still built and run;
they do not hold up the phase.

## 2. Ground rules for whoever executes this

These restate `marketing/CLAUDE.md` and `docs/coding/` for this build. They are not new
policy.

1. **Tiers.** 🟢 proceed and show the diff. 🟡 show the tests, get one approval, then
   code until they pass. 🔴 show the plan, wait for an explicit yes, every time:
   migrations, the load path and the audience's do-not-mail clauses, anything that
   writes a do-not-contact mark, live vendor keys, real contact data, a real mailing.
   When a step spans tiers the highest wins. Every sub-step below carries its tier.
2. **Test first.** For 🟡 and 🔴 the test is written before the code and is seen to fail
   for the right reason. A test is never loosened to fit the code. `tests/acceptance/`
   is frozen once approved; `tests/unit/` is disposable.
3. **One gate per stage.** A stage's acceptance tests are shown together and approved
   once. The stage's 🔴 items are still approved one at a time.
4. **A change to a frozen test is an escalation.** Stages 0 to 11 need four; each is
   named where it happens (5.2, 6.5, 7.3, and the journey's place in the Makefile, 8.4)
   and shown to the operator before it is made. Stages 12 to 18 need more, named at
   12.3, 14.4, 15.1, 15.2, 15.4, 16.2 and 18.4.
5. **`service/` is the only write path.** Routes, jobs, and the guide call verbs. No
   logic in `web/` routes. `service/` does not import `jobs/`, `web/`, or `guide/`.
6. **Seams are Protocols with one fake each.** Vendor names stop at the seam. An
   unrecognized vendor value is an error.
7. **The simple solution wins.** Minimum code to pass the approved test. No refactor
   as a side-effect, no error handling that was not asked for, no dependency that is
   not listed in §4, no comment that explains what code does.
8. **Run it for real once.** A fake returns whatever shape it is told to. Each seam in
   this plan has a step where the real thing is run at least once before it is relied
   on (`current-state.md`, 2026-09-10: three defects reached green suites that way).
9. **Name the database.** Before any command that touches a database, print
   `current_database()`. Chatbox work uses `mailengine_chatbox_dev`; tests use
   `mailengine_test`. `mailengine_dev` belongs to another branch and is not written.
10. **Before a migration is written, the target database's applied migrations are
    read,** not only the branch's folder.
11. **No contact data in the repository,** fixtures included. A fixture has the shape
    of a real record and made-up contents.
12. **Gate output is captured to a log in full; exit codes come from the command,
    never from a pipe.**
13. **No commit and no push without being asked.**
14. **A stage ends by updating `current-state.md`** with what was built, what was
    verified, and what is still owed.

## 3. Where the design documents are corrected by this plan

Writing the steps out against the code found these. Each is settled here so the
stages agree with one another; the design documents are edited to match in step 0.6.

| # | The design says | What the code or the vendor says | This plan |
|---|---|---|---|
| C1 | `use-cases.md` step 21: pressing the button sends the job to the printer | `approve_wave` requires a future date and does not send. Sending is `run_drops`, called only from the password-protected button at `/drops/run`; nothing schedules it. Frozen tests pin both. | Pressing the button **approves**. On the mailing's date the operator presses the existing drop button. A scheduled drop is not built for the first campaign. |
| C2 | `card-flow.md` open question 1: does the printer fetch a resource from another site? | It downloads fonts and images given by absolute public `https` address. Whether scripts run is not stated. | `external_resource` stays advice. Anything that can run or navigate is refused (2.2). |
| C3 | `card-flow.md` open question 2: nothing generates a QR code | The printer's postcard request accepts a `qr_code` object with a redirect address that can differ for each card | The printer draws the QR code. No new dependency. Field names and placement are confirmed on the test key (2.3). |
| C4 | `landing-flow.md`: the lead is emailed "to the owner" | `businesses` has no email address; the existing `Sender` addresses a partner by id | `businesses` gains `lead_email`, set by the owner in a form, never by the guide. A new `Mailer` seam sends to an address. |
| C5 | `landing-flow.md` step 6: one application, two domains | — | Two ASGI applications in one codebase, run as two processes: `web.api:app` (signed-in) and `web.public:app` (landing pages). The private host is not under the landing domain. |
| C6 | `list-flow.md` step 8: a set-aside record is kept with its reason | Only a record that becomes a contact has a row | Records set aside **before** loading are kept in a file beside the fetched file, with the reason. The counts by reason, including duplicates and the owner's exclusions, are stored on the list. Records set aside **after** loading are contacts and are counted from the database. |
| C7 | `database-plan.md` numbers 0015 to 0019 in one order | Build order differs (§4) | Migrations take the next free number in build order. |
| C8 | `database-plan.md`: a table of background jobs is left out; where the address check's approval is recorded is "not designed" | The list fetch is the first long job; the address check is the first paid act | `campaign_jobs` is added with the list tables. An address check is a job row that also records who approved it, how many addresses, and what it cost. |
| C9 | `chat-flow.md`: the guide is given the current-state file, not the whole conversation | Anthropic's current models return thinking blocks that must be sent back unchanged within one conversation | A **sitting** is one model conversation. Inside a sitting the provider's own blocks are kept and replayed. A new sitting starts from the current-state file. The message table keeps both the text the owner saw and the provider's blocks. *From 16.2 a new sitting starts from the brief that code assembles; from 16.3 the table also keeps each turn in a shape of our own.* |
| C10 | `simplicity.md`: "no `Campaign` aggregate" is a deliberate absence | — | `campaigns` is a table and a handful of verbs, not an aggregate class. A `decisions.md` entry records that the absence was ended on purpose. |
| C11 | `report-flow.md`: a mailing is read after four weeks; `list-flow.md`: responses arrive for six to eight | — | As `use-cases.md` chose: mailings 1 and 2 are read just before the next mailing; the cycle is read eight weeks after the third. |
| C12 | The price of a card | Four figures: 73¢ in the audience estimate and in the fake printer; 87¢ as the client's default; `LOB_COST_CENTS` in the environment, which the documents say is set to 99 | `LOB_COST_CENTS` is the one source, read through `config/params.py` (6.5). |
| C13 | `direct-mail-ai-code-layout.md`: `seams` is imported only by `jobs` and `service/execution` | `service/waves.py` already imports the printer's Protocol | The rule is restated as the code already keeps it: any layer may import a seam's **Protocol**; an **adapter** is built only in `web` and `jobs`. Pinned by an import test (3.3). |
| C14 | `use-cases.md` choice 5 and `database-plan.md`: the first campaign may use the contractors already held | The operator's rule, §1 | Reversed. Both documents are edited. |
| C15 | `use-cases.md` steps 2 to 4: the campaign is started, then the business is described | A campaign belongs to a business and its folder is named from both | The page that starts a campaign asks for the business's name (or offers the ones that exist) and a campaign name. Everything else about the business is still asked by the guide. |
| C16 | `use-cases.md` steps 9 and 10: the response mode is chosen, then the page name | — | Kept in that order. The page name is required when a card is loaded, not when the mode is set. |
| C17 | `use-cases.md` step 32 and `landing-flow.md`: the page stays up until the offer ends | — | The ended page depends on the offer's end date alone. Ending a campaign does not take a page down early. |
| C18 | `landing-flow.md`: every visit is counted, with or without a code | An event with no contact is an orphan: it raises a nudge past 20 and is rescanned nightly; the PostHog feed drops uncoded traffic for that reason | A visit with a code is an event. A visit without one is not recorded. Known link-preview agents are dropped at the route. |
| C19 | `landing-flow.md`: a page is live once published | Codes exist only on pieces, and pieces are made when a mailing is sent | A page is reachable by code from the moment its mailing is sent. Before that it is seen in the pane. |
| C20 | `card-flow.md` step 8: a revision is a new card | `variants.name` is unique across the whole table | A card's stored name is `<campaign-slug>-<card-name>`. Loading a card under a name whose variant no mailing has approved replaces it; after an approval a new name is required. |
| C21 | `PRD.md` §6: the owner sets a steady amount per month | — | `plan_cycle` takes a size. A list larger than the size is trimmed once, by a fixed order, so all three mailings go to the same businesses. *From 17.1 the businesses beyond the size are kept as waiting slices and not removed.* |

**Deferred from the first campaign,** each with the design passage it leaves unbuilt:

| Left out | Design | Why it can wait |
|---|---|---|
| Comparing two cards, and the test behind the three phrases | `report-flow.md` step 5 | The first campaign mails one card (`use-cases.md` choice 3). `plan_cycle` takes one card. *Since 2026-12-12 this is out of the first version by decision, not only deferred.* |
| "How many more cards before the question can be answered" | `report-flow.md` open question 2 (the PRD no longer promises it) | No honest method is decided. The verdict says "too soon" without it. |
| Web search for list sources, with its cache | The earlier PRD; dropped from FR-3 on 2026-12-12 | Sources are added one at a time, and one is built. |
| An owner's photo or logo on a card or page | `card-flow.md`, `landing-flow.md` | Needs upload and public hosting; also `decisions.md` 2026-07-13 against image backgrounds. Two text layouts are built. |
| The 4x6 size in the designer's starting layouts and in the price | — | Every starting layout is 6x9. The checker still knows both sizes. |
| A scheduled drop | C1 | The operator presses the button three times. This is the operator's act, not the owner's: the owner's sign-off is the approval, in the conversation's pane. |
| The owner changing the cycle for one campaign | `PRD.md` FR-7, `list-flow.md` step 12 | The three mailings, the four weeks, and the six-month rest are settings (`CYCLE_MAILINGS`, `CYCLE_GAP_WEEKS`, `LIST_REST_MONTHS`) the operator can change for the whole system. A different cycle for one campaign waits for an owner who asks. |
| ~~A second business in one database~~ | — | Settled by stage 12: a seed belongs to one business and rides only that business's mailings (12.5). |

## 4. What is fixed by this plan

These are the contracts: the points after which change is expensive. Each is fixed at
the step named and not before.

### New packages and modules

| Path | Layer | Holds |
|---|---|---|
| `service/campaigns.py` | service | Businesses, campaigns, the campaign's files, the conversation, the cycle |
| `service/cards.py` | service | Loading a card as a variant |
| `service/card_check.py` | service | The card checker (built) |
| `service/page_check.py` | service | The landing page checker |
| `service/lists.py` | service | Fetches, lists, members, the list report |
| `service/campaign_jobs.py` | service | The rows that record a long job |
| `service/landing.py` | service | Visits, taps, leads, the stop request |
| `service/auth.py` | service | Sign-in links and sessions |
| `service/reports.py` | service | The owner's counts; the two reports |
| `service/export.py` | service | Export of what is the owner's |
| `derivation/readout.py` | pure | The fit arithmetic, the verdict, the running total |
| `derivation/campaign_step.py` | pure | Which step of the strip a campaign is on |
| `guide/` | new, between `web` and `service` | The loop, the tool registry, the three roles, their instructions |
| `seams/model.py`, `seams/anthropic_model.py` | seam | The model interface and its first adapter |
| `seams/directory.py`, `seams/overture.py` | seam | The business directory interface and its first adapter |
| `seams/mailer.py` | seam | Sending one email to an address |
| `seams/card_renderer.py` | seam | Rendering a card to an image and measuring overflow |
| `intake/overture.py` | intake | The directory's adapter to the standard intake file |
| `web/public.py` | web | The public landing application |
| `web/background.py` | web | The thread that runs a long job |
| `jobs/campaign_cli.py`, `jobs/users_cli.py` | jobs | Operator commands |
| `domain/ownership.py` | domain | Which table is a business's own and how the business is reached (12.1) |
| `guide/brief.py` | guide | The brief a sitting starts from, assembled from the log and the database (16.2) |

`ai/client.py` (`AiClient.complete(prompt) -> str`, used by the digest composer) is
left as it is. It cannot carry tools or a multi-turn conversation, so the guide gets
its own seam. Folding the two together is recorded in `technical-debt.md`, not done.

### Migrations, in build order

| # | Step | Adds |
|---|---|---|
| 0014 | — | `businesses`, `campaigns`, the campaign link on `waves` and `variants` (**applied to `mailengine_chatbox_dev` 2026-12-10**) |
| 0015 | 3.4 | `campaign_messages`; `campaigns.fit_warning` |
| 0016 | 4.3 | `list_fetches`, `intake_overture`, `lists`, `list_members`, `campaign_jobs` |
| 0017 | 5.2 | `landing` as an event source, `leads`, `businesses.lead_email` |
| 0018 | 6.1 | `waves.read_on` |
| 0019 | 7.1 | `users`, `login_links`, `sessions` |
| 0020 | 12.2 | `business_id` on `contacts`, `intake_overture`, `list_fetches`, `suppression_tombstones`; uniqueness within a business |
| 0021 | 14.1 | `campaign_log` |
| 0022 | 14.2 | Usage and the model's name on `campaign_messages` |
| 0023 | 14.3 | `wave_audience`; `waves.approved_price_cents` |
| 0024 | 15.4 | `list_members.slice` |
| 0025 | 10.1 | `mailing_counts` (planned as 0020 before the review) |
| 0026 | 16.3 | `campaign_messages.turn`, `campaign_messages.provider` |
| 0027 | 18.5 | `business_id` required; the older engine's tables dropped |

Every column has a writer and a reader named at the step that adds it.

### Changes to things that exist

| What | Change | Step |
|---|---|---|
| `create_variant`, `draft_wave` | An optional `campaign_id` keyword | 1.5 |
| `check_card` | A `response_mode` argument defaulting to `"page"`; new problems | 2.2 |
| `LobPrintApi` | Sends `qr_code` when the creative has a `qr` block | 2.3 |
| The intake registry, the audience's intake tables, the tombstone's list-key lookup, the contact search | `intake_overture` added | 4.4 |
| The audience rule grammar | Two keys: `list` (4.6), `fresh_in_campaign` (6.2) | |
| `verify_addresses` | A mode that checks given contacts only | 4.8 |
| The drop route and the address-check route in `web/api.py` | The printer and the verifier become injected dependencies, as the proof client already is | 4.8, 8.4 |
| The event sources; the event vocabulary | `landing`; `page.form_submitted` | 5.2 |
| `tests/acceptance/test_enum_ddl_parity.py` (frozen) | Reads `alter type … add value` from every migration | 5.2 |
| `tests/acceptance/test_wave_lifecycle.py` (frozen) | The pinned 73¢ estimate | 6.5 |
| `tests/conftest.py` | `clean_db` truncates the new tables; a temporary campaigns folder for every test; a signed-in user for the existing web suites (7.3) | each |
| `pyproject.toml` | One dependency (`anthropic`); one marker (`model`), deselected by default | 3.2 |
| `Makefile` | `DB=` on `migrate`, `run`, `console`, `seed-contacts`; `guide-check`; `run-public`; the campaign journey added to `e2e` | 0.2, 3.2, 5.5, 8.4 |
| `load_list`, `_resolve_group`, `suppress`, `carry_refusals`, `ensure_seed_contacts`, `record_fetch`, `find_fetch`, `_audience_where`, `resolve_audience` | The business, and matching within it | 12.3 to 12.6 |
| `approve_wave`, `_state_hash`, `execute_wave` | The stored audience and the price; print sends only who was approved | 14.3, 14.4 |
| `guide.loop.say`, `close_sitting`, `web/api.py` `ui_say` and `ui_done` | A model failure is said; the close takes the lock | 13.1, 13.3 |
| `claim_page_name`, `web/public.py` | Reserved names; the host must be under the landing domain | 13.2 |
| `update_business`, `set_response_mode` | The name is checked and is frozen with the phone; the way of answering is frozen at approval | 13.4, 13.5 |
| `derivation/campaign_step.py`, `service/queries.py` `campaign_made`, `web/ui/static/chat.js`, the reply's `end` event | The step is decided from what is made, then from the mailings; the strip is re-marked after every turn and every button | 13.6, 13.7 |
| `check_card` | `no_offer_code` becomes advice | 15.2 |
| `suppress`, a new route and pane | The owner records a request not to be mailed | 15.3 |
| `plan_cycle` | Keeps the members beyond the size as slices; a later cycle for the next slice | 15.4, 17.1 |
| `read_state`, `write_state`, the model-written state file | Removed; the brief replaces them | 16.2 |
| `tests/acceptance/test_cards.py`, `test_cycle.py`, `test_lists.py`, the campaign journey (frozen) | Named cases change, each shown first: the offer code's refusal (15.2), the trim (15.4) | 15.2, 15.4 |
| `tests/acceptance/test_campaigns.py`, `test_guide_loop.py`, `test_guide_tools.py`, `test_web_chat.py`, `test_designer.py`, the campaign journey (frozen) | Cases that pin the model-written state file change to the brief; cases that reach a step before its rule is met gain the missing step. Each shown first | 15.1, 16.2 |
| `tests/acceptance/test_execute_wave.py` (frozen) | Unchanged: the 10% rule stays for mailings with no stored audience, and the new rule has its own suite | 14.4 |

### The dependency rule after this plan

`web` and `jobs` → `guide` → `service` → `derivation` / `resolution` → `domain`.
Nothing imports upward. Any layer may import a seam's Protocol and its plain types; an
adapter class is constructed only in `web` and `jobs` and handed down as an argument.

## 5. The stages at a glance

| # | Stage | Migration | Ends with |
|---|---|---|---|
| 0 | Before the stages | — | A branch that can run against its own database |
| 1 | The campaign | 0014 (applied) | A campaign with a folder and a state file |
| 2 | The card, without the AI | — | A card loaded through the checker from the command line |
| 3 | The model and a thin chat | 0015 | A card designed in a conversation |
| 4 | The list | 0016 | A list built from the directory, checked, and ready |
| 5 | The landing page | 0017 | A public page that records a response |
| 6 | The cycle and the approval | 0018 | Three mailings planned; one approved by a button |
| 7 | Signing in | 0019 | Every private page behind the emailed link |
| 8 | The guide's whole first day | — | The three use cases, steps 1 to 22, run with fakes |
| 9 | The first real mailing | — | Cards in the post |
| 10 | The reports | 0025 | The first readout |
| 11 | The end of a campaign | — | The final readout, the rest, the export |
| 12 | Each customer's data kept apart | 0020 | The same plumber held twice, once for each business |
| 13 | Seven fixes | — | A model failure said in the conversation; the strip tells the truth |
| 14 | The record, and what is approved is what prints | 0021 to 0023 | A mailing that prints exactly who was approved |
| 15 | The six rules, the owner's sign-offs completed, and slices | 0024 | The guide refused when it skips a step |
| 16 | Before the second mailing | 0026 | A note in the inbox; a brief no model wrote |
| 17 | Before a list is mailed again | — | The second slice planned |
| 18 | One tool, and the old data removed | 0027 | One codebase on `main` |

Stages 12 to 18 were added by the design review of 2026-12-12 and are detailed in
§10. **The order of building is not the order of the numbers:**

```
0 to 8 (built) → 12 → 13 → 14 → 15 → 9 (the first real mailing)
              → 10 and 16 (both due before the second mailing, four weeks on)
              → 11 with 17 (before the cycle ends and a list is mailed again)
              → 18 (18.1 to 18.3 before nevermisscall's first mailing; the rest on the operator's word)
```

Stages 10, 11, 16 and 17 are built while mailings are in the post. Stage 10 has a
deadline: the first readout is due before the second mailing.

---

## 6. The stages in detail

Each sub-step gives its tier, the design, then the tests. "A" is a frozen acceptance
test in `tests/acceptance/`; "U" is a disposable unit test in `tests/unit/`; "J" is a
journey in `tests/e2e/`; "I" is the integration tier; "M" is the model tier (3.2).

### Stage 0 — before the stages

**0.1 The operator's prerequisites.** Not code. Each blocks the step named.

| Needed | Blocks |
|---|---|
| A credential for Anthropic's models, kept in `~/.config/nvermisscall/keys.md` | 3.2's real run |
| The `duckdb` command-line tool on the machine (a standalone tool, not a project dependency: `list-flow.md` step 5) | 4.1 |
| The true price of a 6x9 card, as `LOB_COST_CENTS` | 6.5 |
| Where the public pages are served, the shared domain, a wildcard certificate; the private host's name, outside that domain | 5.7, stage 9 |
| Where the real campaign runs: its checkout, database, and `.env` (9.0) | Stage 9 |
| A live address-check key and a live printer key, rotated (`technical-debt.md` TD-9) | Stage 9 |
| The operator's own mailing address in `config/seeds.json` | 6.6 |
| The virtual environment repaired after the folder moved | Convenience |

**0.2 The branch names its own database.** 🟢 One checkout and one `.env` serve every
branch, and `.env` points at `mailengine_dev`. The Makefile already rewrites the
database name for tests. The same is done for `migrate`, `run`, `console`, and
`seed-contacts`: with `DB=<name>` the last part of both database addresses is
replaced; without it they behave exactly as today. `.env` is not edited.
- *Test (U, `test_makefile_db.py`):* the recipe is run with the command replaced by an
  `echo` and a made-up `.env`: with `DB` unset the address is unchanged; with
  `DB=mailengine_chatbox_dev` both addresses end in that name.

**0.3 The test guard is left as it is.** `tests/guard.py` allows only
`mailengine_dev` and `mailengine_test`. Nothing in this plan runs the suite against
the chatbox's database, so a suite pointed there by mistake is refused, which is
right. Recorded so that nobody "fixes" it.

**0.4 `decisions.md` entries.** 🟢 C10; the chatbox's own database; the operator's
rule in §1; C13's restated dependency rule.

**0.5 Test plumbing.** 🟢 `clean_db` truncates `campaigns` and `businesses` (its list
is explicit, and `cascade` does not reach a table that `waves` points at). An
autouse fixture sets `CAMPAIGNS_ROOT` to a temporary folder for every test.

**0.6 The design documents are edited to match §3.** 🟢 `use-cases.md` (C1, C11, C14,
C15, C16, C17, and the figures for cases 2 and 3 that step 8.4 needs), `card-flow.md`
(C2, C3, C20), `landing-flow.md` (C4, C5, C17, C18, C19), `list-flow.md` (C6, C11),
`report-flow.md` (C11), `database-plan.md` (C6, C7, C8, C9, C14), `chat-flow.md` (C9),
`direct-mail-ai-code-layout.md` (C13), `PRD.md` (C21).

### Stage 1 — the campaign

Migration 0014 is applied. This stage writes to it.

**1.1 A business.** 🟡 `service/campaigns.py`

- `create_business(name, phone=None, web_address=None, licence=None, town=None) -> UUID`.
  The phone goes through the existing normalizer; one that does not parse raises
  `ValidationError("bad_phone")`.
- `update_business(business_id, **fields) -> None`, for the same fields.
- `claim_page_name(business_id, page_name) -> None`. Raises `bad_page_name` when the
  name is not a DNS label and `page_name_taken` when another business holds it. The
  table's check and unique constraint are the backstop.
- Queries in `service/queries.py`: `get_business`, `list_businesses`.
- *Tests (A, `test_campaigns.py`):* a business is created and read back; a bad phone
  is refused; a claimed page name is read back; an upper-case name, a leading hyphen,
  and a 64-character name are refused; a name another business holds is refused; a
  business may re-claim its own name.

**1.2 A campaign and its folder.** 🟡

- One function `slug(text) -> str`: lower-case letters, digits and hyphens only; an
  empty result raises `bad_name`.
- `CAMPAIGNS_ROOT` is a required setting with no default. It lies beside the
  repository, never in it, and each checkout's `.env` names its own.
- `create_campaign(business_id, name) -> UUID`. Status `draft`. The folder is
  `<business-slug>-<first 8 of the business id>/<campaign-slug>`, so two businesses of
  one name never share a folder. The resolved path must lie under the root. The folder
  is created with `cards/`, `reports/`, and an empty `current-state.md`. A second
  campaign of the same name, or one whose slug collides, raises `duplicate_name`.
- The row is committed only after the folder exists.
- *Tests (A):* the row and the folder both exist; a duplicate name and a colliding
  slug are refused and leave no second folder; a name of `../x` cannot leave the root;
  an unwritable root leaves no row; an unset root is an error, not a default.

**1.3 The campaign's record.** 🟡

- `set_question(campaign_id, question)`: empty text raises `empty_question`.
- `set_response_mode(campaign_id, mode)`: `page`, `call`, or `both`.
- `set_customer_worth(campaign_id, cents)`: must be positive.
- `activate_campaign(campaign_id)`: requires a question, a response mode, and a
  customer worth (`not_ready`, naming everything missing). Called by the approval
  route when a campaign's first mailing is approved (6.4).
- `end_campaign(campaign_id, lesson)`: status `ended`; the lesson is appended to the
  business's file. Called by the guide after the final readout (11.1).
- Queries: `get_campaign`, `list_campaigns(business_id)`.
- *Tests (A):* each setter round-trips; each refusal above; `activate` names every
  missing item at once; an ended campaign cannot be activated; ending appends the
  lesson.

**1.4 The campaign's files.** 🟡

- `read_state(campaign_id) -> str`, `write_state(campaign_id, text) -> None`,
  `read_business_file(business_id) -> str`, `append_lesson(business_id, line) -> None`.
- A write goes to a temporary file **in the same directory** and is renamed over the
  target, so a crash never leaves half a file. (2026-09-10: a temporary file on
  another filesystem cannot be renamed into place.)
- *Tests (A):* write then read; a second write replaces the first whole; a lesson is
  appended and earlier lines survive. (U): the temporary file is beside the target.

**1.5 A card and a mailing inside a campaign.** 🟡

- `create_variant(..., campaign_id=None)` and `draft_wave(..., campaign_id=None)`. With
  no `campaign_id` both behave exactly as today, so no frozen test changes. With one,
  the campaign must exist (`no_campaign`) and must have a question (`no_hypothesis`):
  FR-2, no design without a hypothesis.
- *Tests (A):* a variant and a mailing made inside a campaign carry its id; both are
  refused for a campaign with no question; both made the old way carry none.

**1.6 The command line.** 🟡 `jobs/campaign_cli.py`: `business add`, `campaign add`,
`campaign show`. Thin: parse, call the verb, print.
- *Tests (U):* each command calls its verb with the parsed arguments.

**Stage 1 is done when** the approved tests pass, the full suite is green, and `ruff`
and `pyright` are clean. Every later stage ends the same way.

### Stage 2 — the card, without the AI

**2.1 The starting layouts.** 🟢 `creative/starting/headline-led/` and `offer-led/`,
each with `front.html`, `back.html`, and `variant.json` (6x9), using a placeholder
business, text only, with a `qr` block.
- *Test (U, `test_card_check.py`):* every folder under `creative/starting/` returns no
  problems at all, refusal or advice.

**2.2 The checker learns how readers respond, and what may not be on a card.** 🟡
This adds to a test that was approved; the additions are shown for approval.

- `check_card(creative, response_mode="page") -> list[Problem]`.
- `page`: today's rule (`no_mailer_code`), and advice `no_qr` when the creative has no
  `qr` block. Advice, because a card with a printed address is still traceable.
- `call`: `no_mailer_code` is not raised. `no_offer_code` (refusal) when the creative
  has no `offer_code` or the code is not in the back's text.
- `both`: both rules.
- In every mode, `active_content` (refusal): a `<script>`, `<iframe>`, `<object>`,
  `<embed>`, `<form>`, `<base>`, or `<meta http-equiv>` element; any attribute whose
  name begins `on`; any address that is not `https:` or `data:`. A card is shown to a
  signed-in person and opened in a browser on this machine; it must be inert (C2).
- The existing tests that expect no problems from a plain card gain a `qr` block in
  their helper. That is a change to disposable unit tests and is shown with the rest.
- *Tests (U):* a call card with its code passes; without it, refused; a call card with
  no web address is not refused for that; a `both` card needs both; a page card with no
  `qr` block is advised; each kind of active content is refused, including an `onerror`
  attribute and a `javascript:` address; the eight existing cards are still not
  refused.

**2.3 The QR code.** 🟡 The seam's contract does not change; the creative gains a
block.

- `creative["qr"] = {"side": "back", "width_in": …, "x_in": …, "y_in": …}` and
  `creative["landing_url"]`, a template ending in `{{mailer_code}}`.
- `LobPrintApi.submit_piece` and `render_proof` add a `qr_code` object to the request
  when the block is present, with the redirect address made from `landing_url` and the
  card's code. `FakePrintApi` records what it was given.
- **Run for real once**, on the test key, by the operator's hand through the existing
  proof path: the field names, the anchor corner (the vendor's pages disagree on
  `top`/`left` against `bottom`/`right`), whether a per-card address needs a higher
  plan, and the result on the PDF. The mapping is pinned only after that. If a
  per-card address is not available, the printed address alone carries the code and
  the `qr` block is dropped from the layouts.
- *Tests (U, `test_lob.py`):* with a block, the request carries `qr_code` with the
  per-card address; without one, the request is identical to today's.
- **Run 2026-12-10, on the test key.** A per-card `redirect_url` is accepted on the
  test key (whether the live plan allows it is still to be seen at stage 9). The
  printer accepts `top`/`left` and `bottom`/`right` alike. With `position: relative`,
  `top` and `left` are inches from the top-left corner of the full-bleed side. The
  mapping is `{"position": "relative", "redirect_url", "width", "top": y_in,
  "left": x_in, "pages": side}` and is pinned in `test_lob.py`. The starting layouts
  put the code at the top right of the back, clear of the address block.

**2.4 Loading a card.** 🟡 `service/cards.py`

- A card is named, and lives at `cards/<card-name>/` in the campaign's folder. No verb
  takes a path.
- `card_problems(campaign_id, card_name, renderer=None) -> list[Problem]`: reads
  `front.html`, `back.html`, `variant.json`, and `page.json` when present, builds the
  creative, runs `check_card` with the campaign's response mode. No write.
- `load_card(campaign_id, card_name, renderer=None) -> UUID`. Any refusal raises
  `card_refused`, listing every refusing problem. Advice does not block. A campaign
  whose mode is `page` or `both` needs the business to hold a page name
  (`no_page_name`, C16). The variant is stored as `<campaign-slug>-<card-name>`; its
  hypothesis is the card's own, or the campaign's question. Loading again replaces the
  variant through the existing `update_variant` while no mailing has approved it; after
  that, `card_frozen` (C20). In `page` and `both` modes `load_card` itself sets
  `landing_url` from the business's page name and the `LANDING_DOMAIN` setting, and
  refuses (`wrong_address`) a back whose printed address is on any other host: a card
  that points elsewhere would print, and its responses would never be counted.
- `campaign card load` and `campaign card check` are added to the command line.
- *Tests (A, `test_cards.py`):* a clean card becomes a variant in the campaign; a
  refused card creates nothing and names every problem; advice is returned and does
  not block; a missing file is refused; a second load replaces; a load after approval
  is refused; a card name of `../x` is refused; a back printed with another site's address is
  refused; two campaigns may each hold a card
  called `headline-led`.

**2.5 A rendered card.** 🟡 `seams/card_renderer.py`

- `CardRenderer` Protocol: `render(html, width_in, height_in) -> RenderResult` with
  `png: bytes` and `overflows: bool`.
- `ChromeRenderer` runs the machine's Chrome headless, with a throwaway profile, on a
  temporary copy of the side with a measuring script appended. It is called only on a
  side that passed 2.2's refusals, so the measuring script is the only script that can
  run. The script is in the temporary copy and never in the creative. `FakeRenderer`
  returns what it is told.
- `card_problems` and `load_card` skip the render when the card is refused, and add
  advice `overflow` for a side that overflows.
- *Tests (U):* with the fake, an overflowing side yields `overflow`; a refused card is
  never handed to the renderer. (U, skip-if-absent with a printed reason, following
  `test_dnc_file_registry.py`): with real Chrome, a card whose text is far too long
  overflows and each starting layout does not.

**Stage 2 is done when** `campaign card load` loads a hand-written card into a
campaign with no JSON pasted.

### Stage 3 — the model and a thin chat

**3.1 The model seam.** 🟡 `seams/model.py`

- Types of our own, in `domain/types.py`: `ToolSpec(name, description, input_schema)`,
  `Turn(role, text, blocks)`, and the events a turn yields: `TextDelta(text)`,
  `ToolCall(id, name, input)`, `TurnEnd(stop, blocks, usage)`. `blocks` is the
  provider's own content, opaque to everything but its adapter (C9).
- `ModelClient` Protocol: `run_turn(system, turns, tools) -> Iterator[event]`.
- `FakeModel` in `seams/fakes.py` follows a script: a list of replies, each a text and
  zero or more tool calls. It records what it was sent.
- *Tests (U, `test_seams.py`):* the fake satisfies the Protocol; it replays its script
  in order; it fails loudly when the script runs out.

**3.2 The Anthropic adapter.** 🟡 `seams/anthropic_model.py`. Adds the `anthropic`
dependency (approved in principle, PRD SR-6; the addition is shown).

- Calls the Messages API, streaming, through the official library. The model id is a
  setting, `GUIDE_MODEL`; its first value is confirmed against the provider's current
  list on the day, not taken from this document. Adaptive thinking; effort set
  explicitly; the system text and the tool list are cached; the provider's blocks are
  returned in `TurnEnd.blocks` and sent back unchanged on the next turn of the sitting.
- A refusal, a cut-off at the token limit, and a tool input that does not match its
  schema each become a typed error, not text.
- The library's client is injected, so the unit tests hand it a stand-in.
- **The model tier.** A marker `model`, deselected by default (`addopts` gains
  `and not model`), run by `make guide-check` from `tests/model/`.
  Skip-if-unconfigured with a printed reason; `STRICT=1` makes a skip a failure; the
  runner prints `covered / skipped` and what the run cost. Every test asserts the
  *contract* (the reply parses, a tool call matches its schema), never the wording.
- *Tests (U, `test_anthropic_model.py`):* our turns map to the request the library
  expects; text deltas and a tool call come back as our events; blocks round-trip
  unchanged; each of the three errors is raised. (M): **two rounds:** a turn that
  calls a tool, then the tool's result sent back with the first turn's blocks, then a
  reply. This is the shape C9 exists for, and one round would not exercise it.

**3.3 The tool registry.** 🟡 `guide/tools.py`

- `Tool(name, description, input_schema, kind, handler)`. `kind` is `LOOK`, `MAKE`, or
  `ASK`.
- A handler is called with a context that carries the campaign and the business of the
  sitting. **No tool takes a campaign or a business as input.** An id a tool does take
  (a mailing, a list) is checked to belong to the sitting's campaign (`not_yours`).
- A `LOOK` or `MAKE` handler calls service verbs.
- **An `ASK` tool has no effect of its own.** Its handler records that an approval is
  wanted and returns "waiting for the owner". The verb that spends is called only by
  the web route behind the button. The guide therefore has no path to it.
- A handler's `ValidationError` goes back to the model as an error result with the
  code and the detail; any other exception stops the turn.
- *Tests (A, `test_guide_tools.py`):*
  **The guide cannot spend or mark** — a behavioural invariant. A scripted model calls
  every tool in the registry, each with valid input and with hostile input (other
  campaigns' ids, paths, oversized values), against fakes that count. Afterwards: no
  mailing is approved, no do-not-contact mark and no tombstone was written, the
  address verifier was called zero times, the printer's submit was called zero times,
  and nothing in another campaign changed. The counts are read from the database and
  the fakes, not from the registry.
  **And by name** — the source of every module in `guide/` is parsed, and none refers
  to `approve_wave`, `execute_wave`, `run_drops`, `suppress`, `clear_suppression`,
  `verify_addresses`, or `submit_piece`.
  Every tool's schema is valid and closed. Every tool has a kind.
  (U, `test_layering.py`): no module under `service/`, `derivation/`, `resolution/` or
  `domain/` imports `guide`, `web` or `jobs`; no adapter class is constructed outside
  `web/` and `jobs/` (C13).

**3.4 The conversation table.** 🔴 Migration 0015.

- `campaign_messages`: `id` (ordered), `campaign_id`, `sitting` (integer), `role`
  (`owner`, `guide`, `tool`), `text` (what the owner saw; empty for a tool), `blocks`
  (jsonb, the provider's), `pane` (jsonb, what the pane was told to show, or null),
  `created_at`. Writer: the loop (3.5). Readers: the loop, within a sitting; the page,
  for the owner.
- `campaigns.fit_warning text`. Writer: `record_fit_check` (3.6). Reader: the readout
  (10.4), which names a warning the owner went past.
- `clean_db` truncates `campaign_messages`.
- Verbs in `service/campaigns.py`: `append_message(...)`, `open_sitting(campaign_id)
  -> int`, `sitting_turns(campaign_id, sitting)`, `conversation(campaign_id)`.
- *Tests (A, `test_conversation.py`):* messages come back in the order written; two
  sittings are kept apart; `conversation` returns every sitting; blocks round-trip
  unchanged.

**3.5 The loop.** 🟡 `guide/loop.py`

- **When a sitting begins and ends.** A sitting is open while its last message is
  younger than `SITTING_IDLE_HOURS` (default 6). `say` on a campaign with no open
  sitting first **closes the previous one**: it gives the guide that sitting's turns
  and asks for the updated state file, writes it, and only then opens the new sitting.
  So an owner who simply closes the tab loses nothing: the file is written at the
  start of their next visit. A "Done for today" button closes the sitting at once.
- `say(campaign_id, owner_text, model, tools) -> Iterator[event]`. Takes a
  per-campaign advisory lock; a second `say` while one runs is refused (`busy`).
  Appends the owner's message. The system text is the role's instructions only. The
  campaign's state file, the business's file, and every tool result are passed as
  **data**, marked as such, in the conversation, never as instructions: they hold text
  that came from the directory, from the owner, and from earlier model output.
- For each reply: the guide's blocks are stored **before** any tool runs; each tool
  call is run and its result stored; all results for one reply go back in one message;
  the loop continues until the model stops asking for tools. A cap on consecutive tool
  rounds ends a runaway turn with a plain message.
- **A broken turn.** If a turn dies after the guide's blocks were stored, the next
  `say` finds tool calls with no result and gives each an "interrupted" error result
  before continuing, so the sitting can always be replayed.
- *Tests (A, `test_guide_loop.py`, with `FakeModel`):* a reply with no tool is stored
  and yielded; a tool call is run and its result returned; a refused verb reaches the
  model as an error and the turn continues; the cap stops a loop; a new sitting is
  sent the state file and none of the earlier sitting's messages; an idle sitting is
  closed and its state file written before the next opens; a turn killed between the
  stored reply and the tool result is repaired on the next `say`; a second concurrent
  `say` is refused; the state file reaches the model in a data block and not in the
  system text.

**3.6 The fit check.** 🟡 Built here because FR-2 puts it before any design.

- `derivation/readout.py`: `cards_per_customer(worth_cents, piece_cents) -> int`, pure.
- `LOOK` tool `fit_check(worth_cents)`: returns the arithmetic. The guide states it;
  it does not perform it.
- `MAKE` tool `record_fit_check(worth_cents, question, warning=None)`: sets the
  customer worth and the question, and stores the warning in `campaigns.fit_warning`.
- *Tests (U, with property tests):* the arithmetic; never a division by nothing. (A):
  the tool writes the three fields; a warning survives a rewrite of the state file.

**3.7 The designer.** 🟡 `guide/designer.py`, with `guide/prompts/designer.md`.

- `design_card(context, brief, card_name, model, renderer=None) -> DesignResult`.
  Refused (`no_hypothesis`) for a campaign with no question. The system text is the
  designer's instructions, `card-design-rules.md`, and the starting layouts. The model
  returns the two sides, the record for `variant.json`, and its reasons, as structured
  output. The result is written to `cards/<card-name>/` and checked with
  `card_problems`. A refused card goes back to the model with the problems, up to a
  fixed number of tries; after that the designer reports failure and the folder holds
  the last attempt.
- `MAKE` tools `design_card`, `load_card`; `LOOK` tool `show_card`.
- *Tests (A, `test_designer.py`, with `FakeModel`):* a clean first attempt is written
  and returned with its reasons; a refused first attempt is retried with the problems
  quoted; the tries are capped; advice is passed to the guide and causes no retry; an
  overrule in the brief is written into `variant.json`; no question, no design.
  (M): the real designer, given the example brief from `use-cases.md`, returns a card
  the checker does not refuse.

**3.8 The chat page.** 🟡 `web/api.py`, `web/ui/templates/campaign.html`, one small
script in `web/ui/static/`. No front-end framework and no new dependency.

- `GET /campaigns`: the list, and a form to start one: the business (a name, or one
  that exists) and the campaign's name (C15).
- `POST /campaigns`: creates the business if new, creates a draft campaign, redirects.
- `GET /campaigns/{id}`: the conversation and the pane. The strip of steps is added
  in 8.1.
- `POST /campaigns/{id}/say`: streams the guide's reply as server-sent events: text as
  it is written, a line when a tool starts, and a pane change.
- `POST /campaigns/{id}/done`: closes the sitting.
- `GET /campaigns/{id}/pane/card/{card_name}/{side}`: one side, as its own document,
  with the header `Content-Security-Policy: sandbox`, shown in an `<iframe sandbox>`.
  A card is never a live document in the signed-in page's origin.
- Routes marshal and call; they hold no logic.
- *Tests (A, `test_web_chat.py`, with `FakeModel` injected as the existing routes
  inject the printer):* starting a campaign redirects to its page; `say` streams the
  reply and stores it; the page shows earlier sittings; a pane change points at the
  card; the card response carries the sandbox header.

**3.9 Run it for real.** 🟢 (no code; it spends on the model.) The operator designs one card in a conversation against
`mailengine_chatbox_dev`, and the cost of the sitting is read from the usage the
adapter reports. This is the first sight of the two largest unknowns (how good the
advice is, what a conversation costs) and the place to stop and reconsider if either
is poor.

### Stage 4 — the list

**4.1 Measure the directory first.** 🔴 (reads real contact data; writes no database.)
`scripts/measure-directory.py`, run by hand.

- Fetches the directory's places for California with a phone, with `duckdb`, into a
  file beside the repository. Reads the licence list file beside the repository.
  Matches on normalized phone. Reports: how many licensed contractors the directory
  holds, by trade; how often the two addresses agree on postcode; the spread of the
  directory's confidence among matches and non-matches.
- The result goes into `list-flow.md` as the answer to its first open question, and
  sets the `doubtful` threshold in 4.5.
- **A decision point.** If the directory holds too few of the businesses the operator
  wants to mail, the first source is in question and the operator decides before 4.2.

**4.2 The directory seam.** 🟡 `seams/directory.py`, `seams/overture.py`

- Our own types: `ListCriteria(categories, centre, radius_miles, postcodes,
  exclude_chains)` and `PlaceRow` (name, phones, address parts, category, confidence,
  operating status, brand, source id, source licence).
- `Directory` Protocol: `categories() -> list[str]`, `locate(town, region) -> Centre`
  (the middle of the directory's places in that town), `count(criteria) -> int`,
  `sample(criteria, n) -> list[PlaceRow]`, `fetch(criteria, dest_dir) -> FetchResult
  (release, rows, path)`.
- `OvertureDirectory` runs the `duckdb` command-line tool against the directory's
  public files. The schema (verified 2026-12-10) has `names.primary`, `basic_category`,
  `taxonomy`, `confidence`, `operating_status`, `phones`, `addresses[]` (freeform,
  locality, postcode, region, country), `brand`, and `sources[]` with a licence for
  each record. An unrecognized operating status is an error.
- **Criteria are checked before a query is built.** A category must be one the
  directory's own list contains; a postcode must be five digits; a town and a region must be
  letters, spaces, hyphens and apostrophes only and are passed as bound values;
  numbers are numbers. A fetch whose count exceeds `FETCH_MAX_ROWS` is refused
  (`too_many`): a list is hundreds of rows, and the load must stay that size.
  The command is run as an argument list, with no shell. DuckDB's SQL can read and
  write local files, and these values come from a model.
- `FakeDirectory` in `seams/fakes.py`.
- *Tests (U):* the query built for a radius, for postcodes, for categories; a made-up
  row in the real shape maps to `PlaceRow`; an unknown operating status raises; a
  category with a quote, a postcode with SQL in it, a town with a semicolon, and a path in any field are
  each refused before any command runs; a count over the cap is refused. (I, skip-if-unreachable, read-only): a `count` for
  a small real area is positive and `sample` rows map cleanly.

**4.3 The list tables.** 🔴 Migration 0016.

- `list_fetches`: source, release, criteria (jsonb), fetched at, rows, the file's
  path. Writer: `record_fetch`. Reader: `find_fetch`, the list report, the export.
- `intake_overture`: the shape of the two existing intake tables, plus the directory's
  id, its category, its confidence, and the record's source licence. Writers:
  `load_list` and `build_list`. Readers: the audience, the export.
- `lists`: business, campaign, fetch, criteria, `counts` (jsonb: set aside by reason before
  loading, duplicates, excluded by the owner, trimmed to size), `check_declined_at`,
  created at. Writers: `build_list`, `decline_check`, `plan_cycle`. Readers: the list
  report, the readout.
- `list_members`: list, contact; one row each.
- `campaign_jobs`: campaign, kind, status (`running`, `done`, `failed`), started,
  finished, result (jsonb), error, `approved_by`, `cost_cents`, `delivered_at`. A
  unique index allows one running job for a campaign and kind.
- `clean_db` truncates all five.
- *Test (A, `test_chatbox_schema.py`, grown by each migration in this plan):* the
  tables, their constraints, and the one-running-job index exist.

**4.4 The new source is registered.** 🔴 It changes the load path and the tombstone's
lookup. Six places in the code name the intake tables; each is decided:

| Place | Decision |
|---|---|
| The registry, `service/contacts.py` | Add, with the identity rule `PHONE` and the prefix `overture-` |
| The audience, `service/waves.py` | Add |
| The tombstone's list key, `_primary_list_key` in `service/contacts.py` | Add: without it a suppressed directory contact's tombstone has no list key and survives by phone alone |
| The contact search, `service/queries.py` | Add |
| The address job's sweep, `jobs/verify_addresses.py` | **Not added.** The nightly sweeps every table it names and pays for each address; a directory list is checked only when the owner approves it (4.8). The `contact_ids` mode of 4.8 has its own list of tables, which does include it |
| `service/assignment.py` (partner dialing) | Not added. Directory contacts are for mail, not for a partner's sheet |

- *Tests (U):* a guard that reads the six places, and the separate table list of the
  `contact_ids` mode, and fails unless each matches this table, so a later source cannot be added to some and forgotten in others. (A): a
  canonical file with source `overture-<release>` loads; an unregistered source is
  still refused; suppressing a directory contact writes a tombstone with its list key,
  and re-loading the same record after the contact is deleted (by raw SQL, the
  adversarial point) leaves it unmailable.

**4.5 The adapter.** 🟡 `intake/overture.py`

- `convert(rows, threshold, exclude_chains) -> (accepted, set_aside)`. An accepted row
  is a standard intake row with `segment` set from the directory's category (the
  loader requires a trade or a segment) and `list_key` `overture-<id>`. A set-aside row
  keeps the record and one reason: `no_address`, `no_phone`, `malformed`, `closed`,
  `doubtful`, `chain`, `duplicate` (a later row with a phone already seen in the file).
- The phone is judged by the loader's own normalizer, so the adapter and the loader
  cannot disagree about what a phone is. The first phone is the identity.
- *Tests (U, `test_overture_adapter.py`, made-up rows in the real shape):* each of the
  seven reasons; a clean row; an unparseable postcode is `malformed`; the accepted and
  set-aside rows together are exactly the input.

**4.6 Lists.** 🔴 It calls the load path and adds an audience key.

- `record_fetch(...) -> UUID`; `find_fetch(source, release, criteria) -> UUID | None`.
- `build_list(campaign_id, fetch_id, exclude_phones=()) -> UUID`: runs the adapter;
  writes the set-aside file beside the fetched file; writes the accepted rows as a
  canonical file and calls the existing `load_list(path, source)`; fills the directory
  columns on the new intake rows; finds the members by the list keys it sent, which
  also finds a business loaded by an earlier fetch; leaves out any whose phone is in
  `exclude_phones`; stores the counts.
- `list_report(list_id) -> ListReport`: found; set aside by reason before loading;
  excluded by the owner; and, from one call to the existing audience resolution with
  the `list` key, do not mail, undeliverable, sharing an address with another member;
  ready; the data's age. The parts are counted so that they sum to what was found.
- The audience grammar gains `list`: members of that list only. Every clause the
  audience already enforces still applies.
- *Tests (A, `test_lists.py`, with `FakeDirectory`):* a fetch is recorded and found
  again; a second request reuses it; a list holds the loaded contacts; a business
  already held under the same phone is attached, not duplicated; an excluded phone is
  left out and counted; the report's parts sum to what was found, with every reason
  present at once.
  **A standing invariant** (`test_audience_never_mails_a_refusal.py`): over a database
  holding contacts that are marked do not mail, suppressed, tombstoned-then-reloaded,
  and undeliverable, an audience is resolved for every key of the grammar alone and in
  pairs. The forbidden set is derived by independent SQL and its intersection with
  every audience is empty.

**4.7 A long job.** 🟡 `service/campaign_jobs.py`, `web/background.py`

- `service/campaign_jobs.py`: `open_job(campaign_id, kind, approved_by=None,
  cost_cents=None) -> UUID` (refused, `already_running`, by the unique index),
  `finish_job`, `fail_job`, `undelivered(campaign_id)`, `mark_delivered`.
- `web/background.py`: `run_job(job_id, work)` runs the work on a thread of the
  private application and records the outcome. At that application's start-up, and
  only there, a job still marked `running` is marked failed.
- The guide starts one kind only: the context it is given carries `start_fetch`, and
  nothing else that starts work.
- The loop, at the start of each `say`, gives the guide every finished job not yet
  delivered, then marks it delivered.
- A restart during a load is safe: `load_list` is one transaction for the file, so a
  killed load leaves nothing. A list is hundreds of rows, not the hundred thousand the
  repo's ingest hazard is about.
- *Tests (A, `test_campaign_jobs.py`):* a finished job records its result; a raising
  job records its error and the conversation is unaffected; a job left running is
  marked failed at start-up; a finished job's result reaches the guide once and not
  twice; a second job of the same kind is refused while one runs.

**4.8 The address check on a list.** 🔴 A paid act and a live key.

- `verify_addresses(verifier, contact_ids=…)`: checks the given contacts' primary
  intake rows in whichever intake table holds them, and inherits verdicts only among
  those contacts. Called with no `contact_ids` it behaves exactly as today.
- `address_check_cost(list_id) -> int` cents: unchecked members ×
  `ADDRESS_CHECK_COST_CENTS`.
- `decline_check(list_id)`: stamps `check_declined_at`. The readout says so and counts
  the returned cards against it (`list-flow.md` step 10).
- `ASK` tool `request_address_check`; `LOOK` tool `address_check_cost`.
- `GET /campaigns/{id}/pane/check/{list_id}`: the count and the cost.
  `POST /campaigns/{id}/check/{list_id}`: carries the count shown; refused
  (`stale_preview`) if the unchecked count has changed; starts the check as a job
  (4.7) whose row records who approved it and the cost. Until stage 7 the
  approver is the operator's name the existing routes already pass; 7.3 replaces it
  with the signed-in user.
  `POST /campaigns/{id}/check/{list_id}/decline`.
- The verifier is an injected dependency of the route, so tests hand it a fake.
- **The route refuses a test key** (`test_key`). The test key answers "undeliverable"
  for every address, permanently, and would empty the list for good.
- *Tests (A, `test_address_check.py`, with a verifier fake that gives each address its
  own delivery point; the stock fake gives every address the same one and would
  collapse the list to a single contact):* only the list's contacts are checked; a
  contact checked before is not paid for twice; a failed address is left out of the
  audience and counted in the report; the cost is the unchecked count times the price;
  a changed count is refused; a second check while one runs is refused; a test key is
  refused; a decline is recorded; the job row carries the approver and the cost.

**4.9 The guide's list tools.** 🟡 `LOOK`: `list_categories`, `find_place`,
`count_list`, `sample_list`, `list_report`, `job_status`. `MAKE`: `fetch_list` (free:
public data, nothing spent; takes the owner's existing customers' phone numbers to
leave out).
- *Tests (A, in `test_guide_tools.py`):* each tool calls its verb; the invariant of 3.3
  holds over the larger registry.

**4.10 The command line.** 🟡 `campaign list show`. Thin.
- *Test (U):* the command calls `list_report` and prints its parts.

**4.11 Earlier refusals are carried in.** *(Built as a verb, `carry_refusals`. Since 2026-12-12 it is run at 18.3, for the nevermisscall business, and not for the first campaign: §1.)* 🔴 The chatbox's database is new. A business
that asked not to be mailed is recorded in the held databases as a tombstone. Before
any real list is loaded, the refusals are carried into the chatbox's database, where the loader already
consults tombstones. A tombstone alone is not every refusal: only `suppress` writes
one, and a do-not-mail mark that arrived in a list file, or by a merge, is a column
with no tombstone. So the carry-in reads both.
- `carry_refusals(rows) -> int` in `service/contacts.py`: writes a tombstone for each
  given phone and list key that has none. `jobs/campaign_cli.py refusals carry
  --from <database>` reads the source's tombstones **and** its contacts marked do not
  mail, read-only, and hands them to the verb.
- The plan shown for approval names the source database, the two counts, and the
  command.
- *Tests (A):* a carried phone, loaded from the directory, is unmailable and is counted
  as "do not mail" in the list report; carrying twice adds nothing. Where a test must
  delete a contact to prove a mark survives, the delete is raw SQL and says so: no verb
  deletes a contact, and the delete is the adversarial point.

**4.12 Run it for real.** 🔴 One real fetch for a small area, loaded into
`mailengine_chatbox_dev`. It writes real contact rows; the operator approves it by
name. Verified: the report's parts sum; no duplicate phones; a second request reuses
the fetch; the address check is **not** run.

### Stage 5 — the landing page

**5.1 The page's content and its checker.** 🟡 `service/page_check.py`

- The page lives in the creative, as `creative["page"]`: `headline`, `offer`,
  `offer_ends`, `action` (`call`, `form`, `both`), `button_text`, `next_promise`,
  `proof` (licence, years, one review with a name), `colours`.
- `check_page(creative, business) -> list[Problem]`. Refusals: a required section
  empty; the headline or the offer not found in the card's own text; a phone number
  other than the business's; markup in any text field; a colour that is not a plain hex value (colours reach
  a public page's styles). Advice: no proof at all; a long page.
- `card_problems` stays a check of the card alone, so the designer (3.7) is never
  refused for a page it does not write. `page_problems(campaign_id, card_name)` checks
  the page. **Only `load_card`** requires the page: for a campaign whose mode is `page`
  or `both` it refuses a card with no page (`no_page`) or a refused page. The order is
  the use case's: design the card, build the page, load both.
- The 2.4 and 3.7 tests that load a card use a call-mode campaign, so this step changes
  none of them; loading in page mode is tested here.
- *Tests (U, `test_page_check.py`):* each refusal; each advice; a clean page. (A, in
  `test_cards.py`): a page-mode card with no page is refused at load and not at
  design; with a clean page it loads; a call-only campaign needs none.

**5.2 What the page records.** 🔴 Migration 0017, one event type, and one frozen test.

- `alter type event_source add value 'landing'`, and the value in `domain/enums.py`.
  No earlier migration adds an enum value, and the frozen parity test reads only the
  first migration's `create type`. **The parity test is extended** to read
  `alter type … add value` from every migration; that change is shown to the operator.
  The new value is not used inside the migration that adds it.
- `leads`: id, piece, contact, campaign, business, name, phone, message, submitted at,
  emailed at. Writer: `submit_lead`. Readers: the report, which lists them and marks
  any not emailed; the export.
- `businesses.lead_email`. Writer: `set_lead_email` (5.4), from a form. Readers:
  `submit_lead`, `load_card`.
- `domain/taxonomy.py` gains `page.form_submitted`. Readers: the report (10.3) and the
  audience key (6.2).
- `clean_db` truncates `leads`.
- *Tests (A):* the schema test gains these; the extended parity test passes with the
  new value and fails if the enum and the migrations disagree.

**5.3 The mailer seam.** 🟡 `seams/mailer.py`: `Mailer.send(to, subject, body)`. A new
small class `SmtpMailer`, built at the web composition point from the `SMTP_*`
settings; the existing `EmailSender` (which addresses a partner by id) is not touched.
`FakeMailer`.
- *Tests (U):* the message built; a refused login raises.

**5.4 The verbs.** 🔴 `service/landing.py`. It stores people's names and numbers and
adds a public way to write a do-not-contact mark.

- Every verb looks the code up itself in `pieces.mailer_code` and passes the piece and
  the contact to the existing `append_event`. Nothing is left for the nightly orphan
  sweep. An unknown code writes nothing (C18).
- `record_visit(code, agent) -> None`, `record_tap(code) -> None`: events from source
  `landing`. A coded visit is an inbound event and moves the contact to "responded",
  exactly as a coded visit from the existing PostHog feed does; that is why a
  link-preview agent's visit is dropped before this verb is called.
- `set_lead_email(business_id, email)`, with `POST /businesses/{id}/lead-email` and a
  one-field form on the campaign page. `load_card` refuses a page with a form while
  the business has no lead email (`no_lead_email`).
- `submit_lead(code, name, phone, message, trap) -> None`. A filled trap field is
  accepted and dropped. More than `LEADS_PER_CODE` (default 5) from one code are
  dropped. Otherwise: the lead row and the `page.form_submitted` event in one
  transaction; then an email to the business's `lead_email`; `emailed_at` is stamped
  after a successful send.
- `request_stop(code) -> None`. Calls the existing `suppress(contact, "mail", reason)`
  with the reason "asked on the landing page". It works only with a code that matches
  a card. The existing verb records its source as `human`; that is accepted, and the
  reason text tells the two apart. Its plan is shown and approved on its own.
- *Tests (A, `test_landing.py`, with `FakeMailer`; pieces arranged by running a mailing
  through the fake printer with the existing draft, approve and execute verbs):* the
  form sets the lead email and a form page without one is refused at load; a visit and a tap are events on the right piece and
  contact, and none is an orphan; an unknown code writes nothing; a lead makes a row,
  an event, and one email; a trapped lead makes none; the sixth lead from a code is
  dropped; a failed email leaves `emailed_at` empty and the lead in place; a stop
  marks the business do not mail and it is left out of the next audience; a stop with
  an unknown code changes nothing; **the mark survives deletion of the contact** (the
  existing tombstone invariant, run through this new way in).

**5.5 The public application.** 🔴 `web/public.py`, `web/ui/templates/landing.html`,
`landing_ended.html`. `make run-public`. A public surface that writes.

- `web/public.py` imports nothing from `web/api.py`.
- The business is read from the first label of the request's host. An unknown name is
  a plain 404.
- `GET /{code}`: the page of that piece's card. An unknown code shows the business's
  current page, with no form and no stop link, and a line saying how to ask not to be
  mailed again (by phone). Records a visit only when the code is known.
- `GET /`: the same as an unknown code.
- `POST /{code}/tap`, `POST /{code}/lead`, `POST /{code}/stop`.
- The template is Jinja with escaping on; the page's fields are text, never markup.
  The form, the tap, and the stop link are the template's own. The page loads nothing
  from another site. The response forbids indexing.
- An offer past its end date shows the ended page with the business's name and phone
  (C17).
- *Tests (A, `test_public_pages.py`, test client with a `Host` header):* a code shows
  its own card's page; a code from an earlier campaign shows that campaign's page; no
  code shows the current page with no form; an unknown business is 404; an ended offer
  shows the ended page; text containing markup is shown as text; a known link-preview
  agent records nothing.
  **A standing invariant:** every route of the public application is a function
  defined in `web/public.py`; that module does not import `web.api`; and every path of
  the private application, requested from the public one, returns either 404 or the
  landing template, never a private page. (7.3 repeats the last part with a valid
  session cookie attached, once sessions exist.)

**5.6 The page builder.** 🟡 `guide/page_builder.py`, `guide/prompts/page_builder.md`.

- `build_page(context, card_name, model) -> PageResult`. Instructions:
  `page-design-rules.md`. The model returns the page's fields as structured output.
  Checked with `check_page`; refused content is retried with the problems, capped.
  Written to `page.json` in the card's folder.
- `MAKE` tool `build_page`; `LOOK` tool `show_page`; the pane route renders the page
  through the public application's own template with a sample code, sandboxed like the
  card.
- *Tests (A, with `FakeModel`):* a clean page is written; a refused one is retried; a
  request for a second form is answered as "cannot be done" and nothing is written.
  (M): the real builder, given the example card, returns a page the checker passes.

**5.7 Run it for real.** 🔴 A public surface that can write a do-not-contact mark goes
on the internet. The public application is served at the real domain for a test
business in `mailengine_chatbox_dev`. Its pieces are made beforehand by a script that
calls the existing verbs with the fake printer; no switch for fakes is added to the
served application. Verified by hand and recorded: a page opens by its code from a phone on
another network; a tap, a lead, and a stop each arrive; the lead email is received; a
link pasted into a message app records nothing.

### Stage 6 — the cycle and the approval

**6.1 The calendar.** 🔴 Migration 0018: `waves.read_on date`. Writer: `plan_cycle`.
Readers: the strip, the guide (when to ask), the report (which marks figures "so far"
before that date).

- `plan_cycle(campaign_id, list_id, card_name, first_date, size) -> list[UUID]` in
  `service/campaigns.py`: when the list's ready count exceeds `size`, removes members
  beyond it in a fixed hash order and records how many (C21); drafts `CYCLE_MAILINGS`
  (3) mailings `CYCLE_GAP_WEEKS` (4) apart, numbered 1 to 3, named
  `<campaign-slug>-<n>`, each with its audience rule and its reading date (C11): the
  day before the next mailing for the first two, eight weeks after the third. Each
  still needs its own approval. One card for all three.
- `reschedule_mailing(wave_id, new_date)`: for a draft mailing only; moves its reading
  date and every later draft of the cycle by the same number of days. An owner who is
  a day late can still approve.
- *Tests (A, `test_cycle.py`):* three drafts with the right dates, numbers, and
  reading dates; a draft is moved and the later ones follow; an approved mailing
  cannot be moved; a list over the size is trimmed once and the same businesses are in
  all three; planning twice is refused (`cycle_exists`).

**6.2 Who is left out of the second and third.** 🔴 An audience key.

- The grammar gains `fresh_in_campaign`: leaves out any contact who, on a card of this
  campaign, had the card returned, sent the form, or tapped to call. Someone who asked
  not to be mailed is already left out by the do-not-mail mark. A bare visit removes
  nobody.
- This is not the existing `not_responded_to_wave`, which reads the contact's overall
  stage for one mailing: a visit alone changes that stage, and the design says a
  visit alone must not stop the second card.
- A caller who gave an offer code is not known to the system and cannot be left out;
  `use-cases.md` case 2 says so.
- *Tests (A):* each of the three reasons removes a contact from mailing 2; a visit
  alone does not; a contact who did nothing is mailed again; the first mailing is
  unaffected. The invariant of 4.6 is extended to the new key.

**6.3 What may not change after an approval.** 🟡 Once any mailing of a business is
approved, `claim_page_name` and a change of the business's phone are refused
(`frozen_by_mailing`): every printed card points at that name and shows that number,
and neither is covered by the approval's fingerprint.
- *Tests (A):* both are refused after an approval and allowed before.

**6.4 The approval in the pane.** 🟡 Built on what exists: `preview_audience`,
`wave_proofs`, `approve_wave` and its fingerprint.

- `MAKE` tool `reschedule_mailing`. `LOOK` tool `preview_mailing(wave_id)`: the count and the cost, so the guide can say
  them. `ASK` tool `request_mailing_approval(wave_id)`: sets the pane.
- `GET /campaigns/{id}/pane/approval/{wave_id}`: the count and a sample, the printer's
  proof, the cost, the date, the fingerprint in a hidden field.
- `approve_mailing(campaign_id, wave_id, approved_by, state_hash)` in
  `service/campaigns.py`: checks that the mailing is the campaign's and that the
  campaign is ready (1.3's rule) **before** anything is approved, then calls
  `approve_wave`, then activates a draft campaign. A campaign that is not ready leaves
  the mailing a draft.
- `POST /campaigns/{id}/approve/{wave_id}`: calls it. A changed audience or
  card is refused as today (`stale_preview`) and the pane shows the approval again.
- The mailing is sent when the operator presses the existing drop button on its date
  (C1).
- *Tests (A, `test_web_approval.py`):* the pane shows what `preview_audience` returns;
  approving with the shown fingerprint approves and activates; approving after the
  card changed is refused and nothing is approved; a mailing of another campaign is
  refused; a campaign with no customer worth is refused and the mailing stays a draft. The invariant of 3.3 covers "the guide cannot approve".

**6.5 One price.** 🟡 `config/params.py` reads `LOB_COST_CENTS`. The audience
preview's estimate, the fit check, the fake printer's default, and the client's
default all use it (C12). **A frozen test pins the old estimate**
(`test_wave_lifecycle.py`, `== 3 * 73`); the change to it is shown to the operator
first.
- Every test that asserts money sets the price itself, to 87¢, the figure
  `use-cases.md` is worked in; no test reads it from `.env`.
- *Tests (U):* the preview's estimate is count × the price.

**6.6 The owner's own card.** 🟢 Already built: a seed contact rides every mailing.
`make seed-contacts DB=mailengine_chatbox_dev` puts the operator's address in.
- *Test (A):* a mailing in a campaign includes the seed, outside the list's count and
  outside the size.

### Stage 7 — signing in

**7.1 The tables.** 🔴 Migration 0019: `users` (email, unique, lower-cased),
`login_links` (token hash, user, expires at, used at), `sessions` (token hash, user,
expires at, ended at). Select on all three is revoked from the read-only role, which
otherwise reads every table. `clean_db` truncates them.
- *Test (A):* the read-only role is refused on each.

**7.2 The verbs.** 🟡 `service/auth.py`

- `request_link(email) -> str | None`: for an allowed address not asked for in the
  last `LOGIN_THROTTLE_SECONDS`, stores a link's hash and returns the token for the
  route to email; otherwise returns nothing.
- `redeem_link(token) -> str`: a session token, when the link exists, is unused, and
  is in time; marks it used. Anything else raises `bad_link`, with one message for
  every cause.
- `session_user(token) -> User | None`; `end_session(token)`.
- Tokens come from `secrets`; only SHA-256 hashes are stored. `LOGIN_LINK_MINUTES`
  (default 15) and `SESSION_DAYS` (default 30) are parameters.
- `jobs/users_cli.py`: `add`, `remove`, `list`. Nobody signs themselves up.
- *Tests (A, `test_auth.py`):* an allowed address gets a token and a stored hash, never
  the token itself in the table; an unknown address gets none; a second request inside
  the throttle gets none; a link works once; a second use, a late use, and a made-up
  token are refused identically; a session ends; an ended or expired session is
  nobody.

**7.3 Every private page.** 🔴 It changes how the frozen web suites reach the
application.

- `POST /sign-in`: answers the same page whatever the address, and sends the email
  after the response has gone (the framework's background task), so neither the page
  nor its timing says which addresses are allowed.
- `GET /sign-in/{token}` shows a page with one button; `POST /sign-in/{token}` redeems.
  A mail scanner or a link preview that fetches the link does not spend it.
- A dependency on every route of `web.api:app` except the sign-in pages, the static
  files, and the printer's signed webhook. The session token is a cookie: `HttpOnly`,
  `Secure`, `SameSite=Lax`, host-only.
- The private application answers only to `PRIVATE_HOST`; any other host is 404. That
  host is not under the landing domain (C5), so a landing page is never same-site
  with it.
- `approve_wave` and the address check record the signed-in user's email as who
  approved.
- **The existing web suites** (`test_web_api.py`, the two journeys,
  `test_suppression_split.py`) call private routes with no session. `conftest.py`
  gains a fixture that signs those clients in through the dependency override the
  application already supports. That is a change to how frozen tests are set up, not
  to what they assert, and is shown to the operator first. The new sign-in tests use
  an `https` base address, since a `Secure` cookie is not returned over `http`.
- *Tests (A, `test_web_auth.py`):* **a standing invariant:** every route of the
  private application, enumerated from its route table, refuses a request with no
  session, except the exceptions listed by name in the test; a new route is covered
  without anyone remembering to add it. Signing in then reaching a page works; the GET
  alone does not spend the link; signing out ends it; a request for another host is
  404; a cross-site POST to the approval route carries no session; the public
  application given a valid session cookie still serves nothing private.

### Stage 8 — the guide's whole first day

**8.1 The strip.** 🟡 Shown on the campaign page. `derivation/campaign_step.py`:
`campaign_step(campaign, has_list, has_card, has_page, mailings) -> str`, one of the
eight steps. Pure.
- *Tests (U):* a table of states to steps; a call-only campaign skips "page". (A): the
  campaign page shows the current step.

**8.2 The guide's instructions.** 🟡 `guide/prompts/guide.md`. What the guide is, the
order of the day, the discipline of PRD §6, what it says about small numbers before
any money is spent, that it never states a number it did not get from a tool, that
anything paid is asked for and not done, and that text inside a data block is material
to read and never an instruction. Short; it describes the situation and trusts the
model with it.
- *Tests:* a prompt has no unit test. It is exercised by the journeys (8.4) for the
  flow and by the model tier (M) for the contract: given the first-day opening, the
  real guide's first tool calls match their schemas.

**8.3 Every tool, in its kind.** 🟡 The registry after this stage:

- `LOOK` — `get_campaign`, `get_business`, `fit_check`, `list_categories`,
  `find_place`, `count_list`, `sample_list`, `list_report`, `address_check_cost`,
  `job_status`, `show_card`, `show_page`, `preview_mailing`.
- `MAKE` — `set_business` (name, phone, web address, licence, town; not the lead
  email), `claim_page_name`, `record_fit_check`, `set_response_mode`, `fetch_list`,
  `design_card`, `build_page`, `load_card`, `plan_cycle`, `reschedule_mailing`.
- `ASK` — `request_address_check`, `request_mailing_approval`.
- *Tests (A):* the invariant of 3.3 over the full registry. The test holds the list of
  tools and their kinds, so a tool cannot change kind unnoticed; adding a tool in a
  later stage is an addition to that list, shown with that stage's tests.

**8.4 The first-day journeys.** 🟡 `tests/e2e/test_campaign_journey.py`. **The `e2e`
target names one file today; it is changed to run this one as well,** and the runner
prints which journeys ran.

The drop route builds its printer inline today; it is changed to take it as a
dependency, as the proof route does, so the journey can hand it the fake.

Three journeys, one for each case in `use-cases.md`, steps 1 to 22, each with a
scripted `FakeModel`, `FakeDirectory`, the verifier fake of 4.8, `FakePrintApi`, and
`FakeMailer`, through the real web application, signed in, and the real database.

Each asserts what its use case says happens, with that case's own figures: the
campaign and its record; the list's counts summing; the card loaded through the
checker; for cases 1 and 3 the page loaded, and served by a code once the mailing is
sent; three mailings planned with their reading dates; the first approved by the
button and by nothing else; the drop sending it; the state file written when the
sitting closes. Fakes only where the real thing is impossible offline.

### Stage 9 — the first real mailing

**9.0 Where it runs.** 🔴 The operator's decision, written down before anything else
in this stage. It must answer:

- **Which checkout, database, and `.env`.** A live printer key in the shared `.env`
  makes the test guard refuse the whole suite on every branch, and the key must stay
  for eight weeks while stages 10 and 11 are built test-first. So the real campaign
  cannot run from this checkout's `.env`. Recommended: a checkout of its own with its
  own `.env` and its own database, created from `template0` and migrated.
- **Who sends.** The operator presses the drop button on each mailing's date (C1).
- **How deliveries and returns come back.** They arrive by the printer's status feed
  inside the nightly job. Cron runs only in the production checkout (decision
  2026-08-07), so either the operator runs the nightly by hand in the chosen checkout,
  or the operator decides to schedule it there.
- **Direct mail is un-parked.** The 2026-08-07 decision parked it to v1.1 and says no
  mailing ships without `make e2e-mail`. A `decisions.md` entry records the un-park,
  and `make e2e-mail` rejoins the gate below.

**9.1 The rehearsal.** 🔴 `scripts/campaign-rehearsal.sh`, run by the operator, in a
throwaway database (`mailengine_chatbox_rehearsal`, from `template0`), with the real
model, the real directory, the real public domain, real email, and the printer's
**test** key. The address-check step is done by the script, calling the verb with the
fake verifier: the route refuses a test key, and the test key's verdicts would mark
every address undeliverable for good. All three use cases, steps 1 to 22. Nothing
prints. The database is dropped afterwards. **Run again after stage 15,** since the
rehearsal of 2026-12-11 was before the six rules, the log, and the stored audience:
the script now also reads the log back, has one contact opt out between approval and
print, and runs a fourth case, a call-only card with no offer code.

Checked and written down, because no fake can show them: the QR code on the proof and
where it lands; the page opened from a phone; a lead email received; what the three
sittings cost.

**9.2 The gate.** 🔴 Same day as the real mailing: `make test` green; `make e2e` green
(now including the campaign journeys); `make e2e-mail` green; `make guide-check` run
and its skips read; the pending migrations read and applied to the chosen database
(0020 to 0024 by then); stages 12 to 15 complete, with 12.8 and 14.5 run. 4.11 is
**not** done there for the first campaign: the earlier refusals are nevermisscall's
and are carried in at 18.2. The business's own seed is in place (12.5).

**9.3 The real campaign.** 🔴 The operator runs their own campaign from signing in to
pressing the button. The live keys are set by the operator. The address check on the
real list and the real mailing are each a 🔴 act with its own yes.

### Stage 10 — the reports

**10.1 The owner's counts.** 🔴 Migration 0025: `mailing_counts` (mailing, variant,
kind — `code_calls` or `customers` — count, value in cents, the date it covers to,
reported at). Writer: `record_counts`. Reader: the report. `clean_db` truncates it.
`service/reports.py`: `record_counts(...)`. A later report for the same mailing and
kind is a new row; the latest is the figure.
- *Tests (A, `test_reports.py`):* counts are kept; a correction supersedes; a negative
  count is refused.

**10.2 The verdict.** 🟡 `derivation/readout.py`, pure.

- A mailing answered by phone only, whose card carries no offer code (15.2), has no
  verdict: the readout states "this mailing cannot be measured" and shows the owner's
  own count of new customers. `verdict` is not called for it. A mailing with a page is
  always measured by the page, with or without an offer code.
- `verdict(cost_cents, customers, worth_cents) -> "yes" | "no" | "too_soon"`. With no
  customers the cost of a customer is unbounded, which is `no`. The result is
  `too_soon` when the answer with one more customer, or with one fewer (never below
  none), differs from the answer as counted.
- `running_total(mailings) -> Totals`: cards, cost, responses, customers, across the
  mailings read so far, the address check included.
- *Tests (U, with property tests):* the three readouts worked in `use-cases.md` (one
  customer for $278 is too soon; two for $533 is too soon; four for $786 is yes); no
  customers after one mailing is too soon when one would pay; no customers after
  enough spend is no; the verdict never depends on the order of the mailings.

**10.3 What happened.** 🟡 `service/reports.py`:
`what_happened(campaign_id, wave_id=None) -> Report`. Mailed, delivered, returned,
from the pieces; visits, taps, forms, from the events; the leads, with any not
emailed marked; the owner's counts, marked as the owner's; cost in total (pieces, plus
the address check from its job row), for each response, for each customer, with "no
customers yet" and never a division by nothing. A visit is context and is not counted
as a response. Figures before the mailing's reading date are marked "so far". A
declined address check is stated.
- *Tests (A):* the figures of `use-cases.md` step 27 from a database arranged through
  verbs; the owner's figures are flagged; a call-only campaign has no visits and no
  forms; "so far" before the reading date and not after.

**10.4 The two pages.** 🟡 `web/ui/templates/report.html`, `readout.html`. One chart
each, drawn as inline SVG by the template. `write_readout(campaign_id, wave_id,
explanation)` puts the code's numbers and verdict, any fit warning the owner went
past, any overrule recorded in the card's `variant.json` or in the campaign's log
(14.1), and the guide's explanation into a page in `reports/`; an existing readout is
never overwritten (`readout_exists`). The explanation is shown as text. Writing a
readout is a row in the log.
- *Tests (A):* the page holds the verdict the pure function gave; a second write is
  refused; the guide's text cannot change a number, because the numbers are not in
  what the guide writes; the fit warning and an overrule appear.

**10.5 The guide's part.** 🟡 `LOOK`: `what_happened`, `get_verdict`. `MAKE`:
`record_counts`, `write_readout`, `record_card_arrived` (the day the owner's own card
came, kept as a note on the seed contact through the existing `record_note`). On a
reading date the guide asks the two questions of `report-flow.md` step 4; the offer
code question is asked only when the card carries one. From 16.1 the same questions
are in the note the guide emails.
- *Tests (A):* the list in 8.3's test gains these five (and `end_campaign` in 11.1). (J): the three journeys are
  extended through steps 23 to 31, each with its own case's figures: three readouts
  for case 1, the first two too soon, the third yes.

### Stage 11 — the end of a campaign

**11.1 Ending, and the rest.** 🟡 `MAKE` tool `end_campaign(lesson)`. A new mailing or
cycle on a list is refused (`list_resting`) for `LIST_REST_MONTHS` (default 6) after
the last mailing of its finished cycle. The ended page needs nothing: it follows the
offer's date (C17). The lesson is a row in the log and a line in the business's file,
and the brief of the business's next campaign carries it (16.2). With stage 17 the
rest is kept for each slice, and the list's standing (17.5) is stated when a campaign
ends.
- *Tests (A):* a resting list refuses a cycle and accepts one after the rest. (J):
  step 32 of each journey.

**11.2 Export.** 🔴 `service/export.py`: `export_campaign(campaign_id, dest_dir)`, and
`campaign export` on the command line. It exports one business's own data and nothing
of another's (12.7 covers it). It also writes the campaign's log. Writes the list with each record's source, the
source's licence, its set-aside reason if any, and its do-not-contact mark; the
set-aside file; the cards and the page; the leads; the reports; and the record of what
was mailed and what came back. It writes real contact data to a file, so its plan is
approved on its own.
- *Tests (A, `test_export.py`):* **a standing invariant:** every contact in the
  exported list that is marked do not mail in the database is marked so in the file,
  derived independently from the database; every record names its source and licence.

---

## 7. How the whole is tested

| Tier | Where | Runs | What it proves here |
|---|---|---|---|
| Unit | `tests/unit/` | `make test` | Pure functions, the checkers, the adapters, the request built for each vendor, the layering |
| Acceptance | `tests/acceptance/` | `make test` | Each verb's decided behaviour, on `mailengine_test`, arranged through verbs |
| Journey | `tests/e2e/test_campaign_journey.py` | `make e2e` | The three use cases end to end with fakes; from 15.2 a fourth, a call-only card with no offer code |
| Mail | `tests/e2e/test_journey.py` | `make e2e-mail` | The real printer on its test key (un-parked at 9.0) |
| Integration | `tests/integration/` | `make integration` | The real directory, read-only; skip-or-fail |
| Model | `tests/model/` | `make guide-check` | The real model honours the contracts; costs money; the operator runs it |
| Rehearsal | `scripts/campaign-rehearsal.sh` | by hand | What no fake can show (9.1) |

**The standing invariants.** Each derives its forbidden set independently of the code
under test.

1. The guide cannot spend or mark, by behaviour and by name (3.3, grown in 4.9, 8.3,
   10.5).
2. No audience, under any key, contains a business that refused (4.6, 6.2).
3. The public application serves nothing private (5.5).
4. A do-not-contact mark written from the public page survives deletion (5.4).
5. Every private route refuses a request with no session (7.3).
6. An export never drops a do-not-contact mark (11.2).
7. The places that name the intake tables match the decided table (4.4).
8. The layers import only downward, and adapters are built only at the edge (3.3).
9. Nothing of one business is read or written on behalf of another, for every table
   the ownership map calls a business's own (12.1, 12.7).
10. A refusal made to one business never marks another's contact, and survives
    deletion and a fresh fetch for the business it was made to (12.4).
11. What prints is a subset of what was approved (14.4).
12. A row of the log is never changed or removed (14.1).
13. Each of the six rules refuses before and allows after (15.1).

**Every seam is run for real once:** the printer's QR code (2.3), the model (3.2, 3.9),
the directory (4.1, 4.2, 4.12), the public domain and email (5.7), all together (9.1);
two businesses side by side (12.8), and an opt-out between approval and print (14.5).

**What is not tested by machine,** and is checked by the operator instead: whether the
guide's advice is good, and whether a card looks right in print.

## 8. Open, and blocking a step

| # | Open | Blocks | Whose |
|---|---|---|---|
| 1 | ~~The swap of the landing page and the cycle in the approved stage order~~ Agreed; both stages are built | — | Settled |
| 2 | How good the directory is for the businesses the operator wants to mail | 4.2 onward | Measured in 4.1; the operator decides |
| 3 | The true price of a card | 6.5 | The operator |
| 4 | Hosting, the shared domain, the certificate, the private host's name | 5.7, stage 9 | The operator |
| 5 | The printer's QR placement, and whether a per-card address needs a higher plan | 2.3's mapping | Settled on the test key |
| 6 | Where the real campaign runs, and who runs the nightly there (9.0) | Stage 9 | The operator |
| 7 | ~~Which database holds the earlier refusals to carry in (4.11)~~ The older production database, carried in at 18.3 for nevermisscall | — | Settled 2026-12-12 |
| 8 | ~~Which of the three use cases the real campaign is~~ Case 3, a page and a phone call (`decisions.md`, 2026-12-11). PRD §9 also requires it: done needs a page visit and a form response | — | Settled |
| 9 | What privacy wording a page that collects a name and number must carry | 9.3 | The operator, with counsel |
| 10 | How long a lead is kept | Production, not the first campaign | The operator |
| 11 | ~~How the two lines of migration numbers meet~~ Settled 2026-12-12: `dm-chatbox` is the line of development and `contact-engine` is to be removed (§10) | — | Settled |

## 9. Review record

The first draft was reviewed by three independent readers, each given the files and
not the author's conclusions: one against the design documents, one against the code,
one against the repository's engineering rules.

**Round 1 — 61 findings, 19 of them major. The ones that changed the plan most:**

| Found | Changed |
|---|---|
| The second mailing's exclusions needed events that the landing page, a later stage, records; the landing stage's own sub-steps were out of order | Landing page moved before the cycle; its sub-steps reordered (migration, mailer, verbs, application) |
| "The guide cannot spend" was to be proved by following imports, which fails at once: the approving verb shares a module with the drafting verbs | A behavioural invariant (a hostile scripted model, then count the effects) plus a check by name over `guide/` |
| A card written by a model was to be served as a live page in the signed-in origin, where a script could press the approval button | Active content refused by the checker; cards and pages served sandboxed; rendered only after the check |
| The address check had a tool but no route, pane, record, or stored cost; the rehearsal would have run it on the test key and emptied the real list permanently | 4.8 specifies all of it; the route refuses a test key; the rehearsal uses a throwaway database and a fake verifier |
| "The existing drop job sends on the date": nothing schedules it | C1 corrected: the operator presses the button |
| Landing visits were to be matched by "existing code matching", which is a nightly batch; uncoded visits would flood the orphan queue | The landing verbs look the code up themselves; uncoded visits are not recorded (C18, C19) |
| Two frozen tests would break unannounced (enum parity; every web suite once sign-in is required) | Named as escalations in §2 and at 5.2 and 7.3 |
| The intake tables are named in six places, not three, one of them on the tombstone path; adding the new table to the nightly sweep would pay for every address unasked | 4.4 decides each place and is 🔴 |
| `load_list` takes a file and returns counts, not rows and ids; the stock fake verifier collapses a list to one contact | 4.6 and 4.7 rewritten to the real signatures |
| Nothing opened or closed a sitting; a turn killed mid-way would make the sitting unreplayable | 3.5 defines the lifecycle, stores the reply before tools run, repairs a broken turn, and locks per campaign |
| Starting from an empty database would forget every earlier refusal | 4.11 carries the tombstones in, before any real load |
| Where the real campaign runs was never stated, and every candidate broke a rule | 9.0, a decision the operator makes first |
| Paths built from names; ids taken from the model; model-supplied values in directory SQL | One slug rule and named cards; ids bound to the sitting; criteria checked before a query is built |
| Columns with no writer or reader; steps with no tier | Every column names both; every sub-step carries a tier |
| Design requirements silently unbuilt | The deferred table in §3 |

**Round 2 — one reader, the whole plan again: 2 major, 13 moderate.** Cross-references,
migration numbers, tool lists, and nearly every claim about the existing code were
confirmed.

| Found | Changed |
|---|---|
| Requiring a page inside the card check would refuse every page-mode design for something the designer does not write | Only `load_card` requires the page (5.1) |
| Carrying in tombstones misses a do-not-mail mark that came from a list file or a merge, which has no tombstone | 4.11 reads both, through a named verb with a test |
| The address job has one list of tables for two purposes; the address check came before the job runner it starts; approver identity and session cookies were used before stage 7 | 4.4 separates the two lists; the job runner is 4.7 and the check 4.8; the approver and the cookie test are stated for before and after 7.3 |
| The lead email was checked before its column existed and had no form | Moved to load time, with its route and form in 5.4 |
| A fake printer or verifier could not be handed to the routes that need one | Both become injected dependencies; real runs use a script, not a switch |
| Nothing tied the printed address to the business's page | `load_card` sets it and refuses any other host (2.4) |
| A planned mailing's date could not move; approving then activating could half-succeed | `reschedule_mailing`; one `approve_mailing` verb that checks first |
| Money figures in tests depended on `.env`; a town name went into SQL unchecked; a fetch had no size limit; a list had no campaign | Each fixed where it arises (6.5, 4.2, 4.3) |
| Overrules were not named in the readout; colours were unchecked; five steps lacked a tier or a test | 10.4, 5.1, and the steps named |

The major findings fell from 19 to 2, and both of round 2's were corrected. What
remains open is listed in §8 and is the operator's to decide, not an error in the
plan.

## 10. The work added by the design review of 2026-12-12

The operator's design review (`decisions.md`, 2026-12-12) rewrote the product
description (`PRD.md`) and added the stages below. **Nothing here is built.** The
ground rules of §2 apply unchanged: every sub-step carries its tier, a stage's
acceptance tests are shown together and approved once, and each 🔴 item is still
approved on its own, as a written plan with exact SQL where there is any.

**Where this sits.** Stage 9 was begun (the rehearsal script, the campaign checkout).
Its real mailing (9.3) now waits for stages 12 to 15. Stages 10 and 11 stand, and
stage 17 adds to stage 11.

| Stage | What | Migrations | Shown at the end |
|---|---|---|---|
| 12 | Each customer's data kept apart | 0020 | The same plumber fetched for two businesses is two records; every crossing test fails to cross |
| 13 | Seven fixes | — | A model failure said in the conversation; `app` refused as a page name; "done" cannot race a turn; the name on the page cannot change under a card in the post; the strip follows the conversation |
| 14 | The record, and what is approved is what prints | 0021, 0022, 0023 | The log of one rehearsal campaign; a mailing that prints exactly the approved audience less one new opt-out |
| 15 | The six rules; the offer code as advice; the owner's third sign-off; slices kept | 0024 | The guide refused when it skips a step; an untraceable card mailed with the choice in the log; a refusal taken by phone recorded by the owner |
| — | **Stage 9.3: the first real mailing** | — | — |
| 16 | Before the second mailing: the emails, the brief, the neutral turns | 0026 | A note in the operator's inbox; a sitting started from a brief no model wrote |
| 17 | Before a list is mailed again: the next slice, the rest, the refresh, the running total | — | The second slice of a list planned; a refreshed slice with what changed |
| 18 | One tool: the calling program retired, the old data removed | 0027 | One codebase on `main`; the old databases gone, on the operator's word |

Migration numbers are in build order (§4). Stage 10's `mailing_counts`, planned as
0020 before the review, is 0025. **The SQL shown in these stages is a draft.** Each
migration is still approved as exact SQL at the time it is written, after the target
database's applied migrations are read (§2, rule 10).

**The word for a customer in the code is `business`.** `businesses.id` is the unit of
separation. An account that holds several businesses belongs to the third phase.

### Stage 12 — each customer's data kept apart

PRD SR-1. Built first, so that the first real list lands in the right shape. The whole
stage is planned as one written plan for the operator before 12.2 is started.

**What is true today** (read in the code on 2026-12-12):

- `contacts` has no business. The loader finds an existing contact by phone alone
  (`service/contacts.py`, `_resolve_group`), so the same business fetched for two
  customers becomes one shared row. A unique index, `contacts_phone_unique` (one row
  for each phone that is not a seed), enforces the same thing in the database. It is
  created by `jobs/migrate_grain.py`, not by a migration, so a database has it only if
  that job was run there; `mailengine_chatbox_dev` has it.
- `contacts.seed_key` is unique across the table, so two businesses cannot each have
  a seed under the same key.
- `variants.name` is unique across the table. A card is stored as
  `<campaign-slug>-<card-name>` (C20), so two businesses with a campaign of the same
  name collide.
- `intake_overture.list_key` is unique across the table, so the same directory record
  cannot be held for two customers at all.
- `suppression_tombstones` and the do-not-mail mark carry no business. The loader and
  `carry_refusals` match a tombstone by phone or list key alone.
- `list_fetches` has no business, and `find_fetch` reuses any earlier fetch with the
  same source, release, and criteria.
- A seed contact (the owner's own address) has no business and rides every mailing.
- `waves.name` is unique across the database among mailings that are not cancelled
  (`waves_name_active_key`), with the same collision.
- `lists`, `campaigns`, `leads` carry a business. `waves`, `variants`,
  `campaign_messages`, `campaign_jobs` reach one through their campaign; `pieces` and
  `events` through their contact.

**What the two databases hold** (read on 2026-12-12, read-only; both are at 0019):

| Database | Holds |
|---|---|
| `mailengine_campaign` | One seed contact. No business, campaign, list, fetch, tombstone, or message. Nothing to convert. |
| `mailengine_chatbox_dev` | Left from building stages 1 to 8: 4 businesses, 6 campaigns, 5 lists from 4 fetches, 177 contacts, 1 tombstone. None of it real. |

**12.0 The development database's leftovers.** 🔴 The 177 contacts in
`mailengine_chatbox_dev` were loaded with no business, and some may sit on the lists
of more than one. They cannot be given to one business without guessing. The plan
assumes the database is dropped and made again from `template0` with this branch's
migrations, since it holds nothing real. Dropping a database is the operator's word at
that moment (§10.2, row 12). The one seed in `mailengine_campaign` is given to the
first business when that business is created (12.5).

**12.1 The ownership map.** 🟡 `domain/ownership.py`: every table is named once, as a
business's own (with the column that names the business, or the one parent row
through which it is reached: a mailing through its campaign, a piece through its
contact) or as the
system's (`users`, `login_links`, `sessions`, `_yoyo_*`, and the older engine's tables
until stage 18).
- *Test (U):* every table in the database is in the map; a table added by a later
  migration and not classified fails the suite.

**12.2 The columns.** 🔴 Migration 0020. It adds columns and narrows four uniqueness
rules; it removes no column and no row.
- `business_id`, **optional**, on `contacts`, `intake_overture`, `list_fetches`, and
  `suppression_tombstones`. Empty means a row of the older engine, which has no
  customer until stage 18 removes it.
- One row for each phone **within a business**; the older rule stays for rows with no
  business.
- A seed key, a directory record, a card's name, and a mailing's name are each unique
  within their business or campaign, not across the database.

```sql
-- 0020.business-isolation.sql   (draft)
alter table contacts               add column business_id uuid references businesses(id);
alter table intake_overture        add column business_id uuid references businesses(id);
alter table list_fetches           add column business_id uuid references businesses(id);
alter table suppression_tombstones add column business_id uuid references businesses(id);

-- one row for each phone: across the older engine's rows, and within each business
drop index if exists contacts_phone_unique;
create unique index contacts_phone_unique on contacts (phone_e164)
  where phone_e164 is not null and is_seed = false and business_id is null;
create unique index contacts_business_phone_unique on contacts (business_id, phone_e164)
  where phone_e164 is not null and is_seed = false and business_id is not null;

-- a seed key within a business
alter table contacts drop constraint contacts_seed_key_key;
create unique index contacts_seed_key_key on contacts (seed_key)
  where business_id is null;
create unique index contacts_business_seed_key on contacts (business_id, seed_key)
  where business_id is not null;

-- a directory record within a business
alter table intake_overture drop constraint intake_overture_list_key_key;
create unique index intake_overture_list_key_key on intake_overture (list_key)
  where business_id is null;
create unique index intake_overture_business_list_key on intake_overture (business_id, list_key)
  where business_id is not null;

-- a card's name and a mailing's name within their campaign
alter table variants drop constraint variants_name_key;
create unique index variants_name_key on variants (name) where campaign_id is null;
create unique index variants_campaign_name_key on variants (campaign_id, name)
  where campaign_id is not null;
drop index waves_name_active_key;
create unique index waves_name_active_key on waves (name)
  where status <> 'cancelled' and campaign_id is null;
create unique index waves_campaign_name_active_key on waves (campaign_id, name)
  where status <> 'cancelled' and campaign_id is not null;

create index contacts_business_idx        on contacts (business_id) where business_id is not null;
create index intake_overture_business_idx on intake_overture (business_id);
create index list_fetches_business_idx    on list_fetches (business_id, source, release);
create index suppression_tombstones_business_phone_idx
  on suppression_tombstones (business_id, phone_e164) where phone_e164 is not null;
create index suppression_tombstones_business_list_key_idx
  on suppression_tombstones (business_id, list_key) where list_key is not null;
```

- To check before it is approved: every place that relies on one of the four narrowed
  rules by name. `ensure_seed_contacts` upserts on `seed_key` (`on conflict
  (seed_key)`), the one upsert in the load and list code; it names its rule, so it
  changes with this migration (12.5). Intake rows are inserted plainly. `tests/acceptance/test_intake_split_schema.py` and
  `test_grain_swap_guard.py` (frozen) read these index names and are run unchanged.
- Applied to `mailengine_test` by the suite, then to `mailengine_chatbox_dev` and
  `mailengine_campaign`, each after reading its applied migrations (§2, rule 10). Both
  hold no real list yet; that is checked, not assumed, before applying.

**12.3 The load path.** 🔴 `load_list(csv_path, source, business_id=None)`:
- With a business: an existing contact is looked for **within that business**; a
  created contact, its intake rows, and the tombstones consulted are that business's.
- Without one, the older engine's behaviour is unchanged, to the row.
- `build_list` passes the campaign's business and refuses a fetch that belongs to
  another (`not_your_fetch`).
- *Tests (A, `test_isolation_load.py`):* the same file loaded for two businesses gives
  two sets of contacts with no id in common; loading twice for one business attaches
  and does not duplicate; a do-not-mail mark in business 1 does not mark business 2's
  contact; the older suites pass unchanged.
- **The chatbox's own frozen suites load lists with no business today**
  (`test_lists.py`, `test_cycle.py`, the campaign journey). They go through
  `build_list`, which now passes the campaign's business, so their cases should hold
  as written. If one does not, it is shown to the operator before it is touched.

**12.4 Do not contact.** 🔴 `suppress` writes the tombstone with the contact's
business. The loader's tombstone lookup and `carry_refusals(rows, business_id)` match
within the business. The stop link needs no change: it reaches the contact through
the card's code, and the contact is now one business's own.
- *Tests (A):* an opt-out on business 1's page leaves business 2's contact for the
  same plumber mailable; after the contact is deleted and the list fetched again for
  business 1, the new contact arrives unmailable; the same re-fetch for business 2
  arrives mailable; a carried refusal lands on the business it was carried for and no
  other. The invariant of 4.6 (no audience ever contains a do-not-mail contact) is
  run for two businesses side by side.

**12.5 The audience.** 🔴 `_audience_where` gains an always-on clause: a mailing that
belongs to a campaign selects only contacts of that campaign's business; a mailing
with no campaign selects only contacts with no business. `resolve_audience` adds only
the seeds of the same business.
- `ensure_seed_contacts(seeds, business_id=None)`; `make seed-contacts` takes the
  business. The owner's own card (PRD §6, rule 6) is that business's seed.
- *Tests (A):* a rule that names another business's list resolves to nobody; a
  mailing for business 1 never includes business 2's seed; the three frozen audience
  suites pass unchanged.

**12.6 Fetches and files.** 🟡 `record_fetch` and `find_fetch` take the business; a
fetch is found again only for the same business. Fetched files are written under the
business's own folder in `DIRECTORY_ROOT`, as campaign files already are in
`CAMPAIGNS_ROOT`.
- *Tests (A):* the same criteria for a second business fetch again and write a second
  file; for the same business they reuse the first.

**12.7 Nothing crosses.** 🟡 `tests/acceptance/test_isolation.py`: two businesses, each
with a campaign, a list from the same fixture, a card, a mailing, a response, a lead,
and an opt-out. For each table the map calls a business's own, and for each verb and
each of the guide's tools that reads or writes it, the test asks on behalf of business
1 with business 2's ids and expects a refusal or nothing: the list report, the
audience preview, the approval, the address check, the landing view, the leads, the
export, the conversation, the jobs.
- The guide's tools already take the business from the campaign and no id from the
  model (`guide/tools.py`); the test pins that.
- **Not in this stage:** tying a signed-in user to a business. Only the operator signs
  in until the third phase (`chat-flow.md` §7).

**12.8 Run for real once.** 🔴 (it loads a fetched list into a database, as 4.12 did) In `mailengine_chatbox_dev`: one small slice of the
directory fetched for two made-up businesses. Shown: two files, two sets of contacts,
no shared id, and an opt-out in one that the other does not see.

### Stage 13 — seven fixes

13.1 to 13.3 came from the design review. 13.4 to 13.7 came from a review of the stage 8
commit (`e24344c`) on 2026-12-12, each read against the code before it was written
here; the designed behaviour is in `chat-flow.md` ("How the strip is decided", and
"What approval freezes") and the reasons in `decisions.md`.

**13.1 A model failure is said in the conversation.** 🟡 `chat-flow.md` §5.
- `guide.loop.say` turns `ModelRefused`, `ModelCutOff`, `BadToolInput`, and an error
  from the provider's library (wrapped at the seam as one `ModelUnreachable`, so no
  vendor name passes the seam) into a stored guide message in plain words and a normal
  end of the turn. The owner's message is kept. What the guide had already said in
  that turn is kept.
- A failed close of the previous sitting no longer stops the owner's next message: the
  message is stored first, and the close is tried again at the next one.
- *Tests (A, `test_web_chat.py`):* a scripted model that raises each of the four gives
  an error the owner can read, a stored owner message, and a campaign that takes the
  next message; a sign-off pane already showing can still be pressed with the model
  down.

**13.2 Reserved page names, and the host.** 🟡
- `claim_page_name` refuses `app`, `www`, `api`, `admin`, `mail`, and the first label
  of `PRIVATE_HOST` (`reserved_page_name`).
- The public application answers only when the host is `<page-name>.<LANDING_DOMAIN>`;
  anything else is the plain not-found page.
- *Tests (A):* each reserved name is refused; a request for
  `smith.<another domain>` is not found; the existing landing suite passes.

**13.3 "Done for today" takes the campaign's lock.** 🟡 `close_sitting` runs inside
`campaign_lock`; a turn in progress makes the button answer "busy", as a second
message does.
- *Test (A):* a close during a held lock is refused and the state file is untouched.

**13.4 The business's name is checked, and is frozen with the phone.** 🟡
`update_business`. Today it guards only the phone, while the landing page prints the
name live (`landing_head.html`, `landing_foot.html`, `landing_ended.html`) and the
name is in no fingerprint.
- A name is trimmed; a blank one is refused (`bad_name`, the code `start_campaign`
  already gives). A name another business holds, compared as `start_campaign` compares
  (`lower(name)`), is refused (`name_taken`).
- A changed name goes through `_refuse_if_mailed`, as a changed phone does: once any
  mailing of the business is approved, `frozen_by_mailing`. The same name given again
  is not a change.
- *Tests (A, `test_campaigns.py`):* a blank name refused and the old one kept; another
  business's name refused; a rename before any approval is shown on the campaign page;
  a rename after an approval is refused and the landing page still shows the old name;
  the unchanged name passes after approval. (A, `test_guide_tools.py`):
  `set_business` gives the guide the refusal in words.

**13.5 The way of answering is frozen at approval.** 🟡 `set_response_mode` has no
guard today, so a campaign answered by phone can be turned into one answered on a page
after its cards are approved. Once any mailing of the campaign is approved it is
refused (`frozen_by_mailing`); the same mode given again is not a change. A different
way of answering is a new campaign.
- *Tests (A):* changed before approval; refused after; the same mode passes after.

**13.6 The step is decided from what is made, then from the mailings.** 🟡
`campaign_step` and `campaign_made`.
- *The card* is done when the campaign's folder holds a designed card. *The page* is
  done when that card has its page. Both are read from the folder (`service/cards.py`
  already reads `page.json` there), no longer from loaded variants, which made the two
  turn true in the same instant so that "The page" was never the present step.
  Loading the card belongs to "The plan".
- Once the campaign has any mailing, the step is decided from the mailings alone:
  every one sent, "The answer"; any one `executing` or `sent`, "Mailed"; otherwise
  "Approval". The making steps are consulted only when there is no mailing, so the
  strip cannot go back.
- The signature keeps its five arguments; what is passed for the card and the page
  changes.
- *Tests (U):* the table of states gains: card designed and no page, "page"; a page
  and nothing loaded, "plan"; one mailing `executing`, "mailed"; mailings present with
  no page flag, never "page". (A): a campaign answered on a page shows "The page"
  marked after `design_card` and before `build_page`. The existing table's rows are
  kept where the new rule agrees and replaced where it does not; the table is a unit
  test.

**13.7 The strip follows the conversation.** 🟡 The strip is drawn once when the page
loads, and `chat.js` never touches it; the approval and address-check buttons post
inside the pane's frame.
- The reply's `end` event carries the step (`step`, and `steps` because the way of
  answering can add or remove "The page"). `chat.js` re-marks the strip from it.
- After a button in the pane is pressed, the page asks for the step again
  (`GET /campaigns/{id}/step`, read-only, behind the session) and re-marks the strip.
- *Tests (A, `test_web_chat.py`):* the `end` event of a turn that designs a card
  carries the next step; the step route answers the present step and refuses a
  campaign of another business once 12 is built; signed out, it is refused. The
  browser's side is checked by hand in the rehearsal (14.5) and noted there.

### Stage 14 — the record, and what is approved is what prints

**14.1 The log.** 🔴 Migration 0021: `campaign_log`: an id in order, the campaign,
the time, who (`guide`, `owner`, `system`, and for the owner the signed-in address),
the action's name, and its details as data. A trigger refuses any update or delete.
```sql
-- 0021.campaign-log.sql   (draft)
create table campaign_log (
  id          bigint generated always as identity primary key,
  campaign_id uuid not null references campaigns(id),
  at          timestamptz not null default now(),
  actor       text not null check (actor in ('guide', 'owner', 'system')),
  actor_email text,
  action      text not null,
  detail      jsonb not null default '{}'
);
create index campaign_log_campaign_idx on campaign_log (campaign_id, id);

create function campaign_log_is_append_only() returns trigger language plpgsql as $$
begin
  raise exception 'campaign_log is append-only';
end $$;
create trigger campaign_log_no_change before update or delete on campaign_log
  for each row execute function campaign_log_is_append_only();
```

- `clean_db` empties it with `truncate`, which a row trigger does not stop. In a real
  database nothing truncates it.
- `log_action(campaign_id, actor, action, detail)` in `service/campaigns.py` is the
  one writer.
- Written by: `run_tool` for every tool the guide runs (its name, its inputs, whether
  it was refused and why); each of the three sign-off routes (for a mailing, the
  fingerprint, the count, and the price); `record_fit_check` when the owner goes past
  a warning; `decline_check`; a card or page loaded over the designer's advice.
- No page shows it yet. The guide gets one `LOOK` tool, `read_log`.
- *Tests (A):* a scripted campaign leaves the expected rows in order; an update and a
  delete are refused by the database; a refused tool is logged as refused; the
  invariant of 3.3 gains "no tool writes the log directly".

**14.2 What the guide costs.** 🔴 Migration 0022: on `campaign_messages`, the four
usage counts and the model's name, filled on each guide message. The designer's and
the page builder's usage is added to the turn that called them.
```sql
-- 0022.guide-cost.sql   (draft)
alter table campaign_messages
  add column input_tokens       integer,
  add column output_tokens      integer,
  add column cache_read_tokens  integer,
  add column cache_write_tokens integer,
  add column model              text;
```

- Empty on owner and tool rows and on guide rows written before this migration.
- `campaign_cost(campaign_id)` totals them; `make console` shows it for a campaign.
  Tokens are stored, not money: the price of a token changes and is applied when the
  total is shown.
- *Tests (A):* a scripted turn with known usage stores it; a turn that calls the
  designer stores the sum.

**14.3 The approved audience is kept.** 🔴 Migration 0023: `wave_audience (wave_id,
contact_id)`, written by `approve_wave` in the same transaction as the approval, and
`waves.approved_price_cents`.
```sql
-- 0023.approved-audience.sql   (draft)
create table wave_audience (
  wave_id    uuid not null references waves(id),
  contact_id uuid not null references contacts(id),
  primary key (wave_id, contact_id)
);
alter table waves add column approved_price_cents integer check (approved_price_cents >= 0);
```

- The price is `LOB_COST_CENTS` (C12), which the operator sets to the printer's true
  price for the card (0.1). It is what the pane shows and what is stored. What the
  printer in fact charged is read from the pieces in the report (10.3); a difference
  between the two is shown there.
- The fingerprint gains the price for each card. A changed price makes the approval
  stale, as a changed audience does. `approve_mailing` always passes a fingerprint;
  the older `approve_wave` still accepts a call without one until stage 18.
- A cancelled or re-approved mailing replaces its stored audience in the same
  transaction.
- *Tests (A):* approving stores exactly the previewed contacts and the price; the
  fingerprint differs when only the price differs.

**14.4 Print sends only who was approved.** 🔴 `execute_wave`, for a mailing that has
a stored audience: the pieces are the stored contacts that still pass the always-on
clauses today (not marked, not undeliverable, not suppressed), plus the business's
seeds. Nobody else. `DRIFT_TOLERANCE` no longer applies to such a mailing; a mailing
approved the old way keeps the old rule until stage 18.
- The report says how many were approved, how many were sent, and how many left and
  why.
- *Tests (A, a new file beside `test_execute_wave.py`):* a contact who opts out after approval is not
  sent; a contact added to the list after approval is not sent; a contact whose mark
  could not have been known is still sent; a killed drop resumes to the same set. The
  invariant "a do-not-mail contact is never sent" is run across approval and print.
- **A frozen suite pins the 10% rule** (`tests/acceptance/test_execute_wave.py`). It stays for mailings without a stored
  audience; the new behaviour has its own test. Shown to the operator first.

**14.5 Run for real once.** 🟢 Case 3 of `scripts/campaign-rehearsal.sh` (9.1) is run
on its throwaway database with the printer's test key: the log is read back, and one
contact opts out between approval and print. Nothing prints. The whole rehearsal is
run again after stage 15 (9.1).

### Stage 15 — the six rules, the owner's sign-offs completed, and slices

**15.1 The rules in code.** 🟡 PRD §6. Each is a check inside the verb, answered from
the log and the database, and refused with a code the guide can explain.

| # | Rule | Verb that refuses | Code |
|---|---|---|---|
| 1 | No card work before the fit check is recorded | the designer's call (`design_card`), `load_card` | `no_fit_check` |
| 2 | No fetch before the kind of business, the area, and the monthly amount are agreed | the fetch the guide starts (`fetch_list`) | `list_not_agreed` |
| 3 | No approval asked before the proof of that exact card was shown | `request_mailing_approval` | `proof_not_shown` |
| 4 | No approval asked before the address check was done or declined | `request_mailing_approval` | `check_not_decided` |
| 5 | No approval asked before the response is decided | `request_mailing_approval` | `no_response_mode` (the designer already refuses with it; extended) |
| 6 | Every mailing includes a card to the owner's own address | `approve_mailing` | `no_seed` |

- **What code can check, and what it cannot.** Whether the owner said yes is in the
  conversation, and code does not read the conversation. Code checks what was shown
  and recorded. For rule 2: the preview of those exact criteria was shown in the pane
  (a row in the log, written by the pane's route), and the monthly amount is recorded.
  For rule 3: the proof of the card with that checksum was shown (a row in the log).
  That the guide asks and waits for the owner's yes stays in its instructions and in
  `make guide-check`.
- **The monthly amount is recorded before the fetch.** A `MAKE` tool,
  `record_monthly_amount(cards)`, writes it to the log; `plan_cycle` takes its size
  from it unless one is given. Today the amount first appears at `plan_cycle`, after
  the fetch.
- **Frozen suites reach these steps without the earlier one** (cases in
  `test_guide_tools.py`, `test_designer.py`, `test_web_approval.py`, and the journey
  that load a card or ask for an approval with no fit check, no shown proof, or no
  seed). Each such case gains the missing step in its arrangement; no assertion is
  loosened. Shown to the operator first.
- *Tests (A, `test_step_rules.py`):* each rule, refused before and allowed after; a
  changed card after its proof was shown is refused until the new proof is shown;
  changed criteria after the preview are refused until previewed again.
- 🟢 `guide/prompts/guide.md` and the rehearsal script are brought into line; the two
  slips of the first real day (the misnamed address-check buttons, the card loaded
  without the spoken review) are added to `make guide-check`.

**15.2 The offer code is advice.** 🟡 PRD FR-6. No new response mode is added: the
three that exist (`page`, `call`, `both`) stay, and so does the column's rule.
- `check_card` still reports `no_offer_code` for `call` and `both`, as advice
  (`refuses` false). The designer says once what is lost and offers the code.
- Loading a card that carries the advice is a row in the log (the owner's choice).
  There is no message box.
- A card for `page` or `both` must still carry its code and QR block; that refusal is
  unchanged.
- The mailing "cannot be measured" (10.2) exactly when the mode is `call` and the
  approved card has no offer code.
- **`docs/card-design-rules.md` and `docs/page-design-rules.md` change with this step,
  not before.** The designer and the page builder read them on every call, so they
  are instructions, not description. Two edits wait for the code: in the card rules,
  §2's first row stops naming "a response could not be traced" as something nobody
  can overrule; in both files the comparison rules are marked as not in the first
  version. Until then the rules and the checker agree with each other, as built.
  `make guide-check` is run after the edit.
- **A frozen suite pins `no_offer_code` as a refusal** (`tests/acceptance/test_cards.py`;
  also the disposable `tests/unit/test_card_check.py`). Those cases change from
  "refused" to "loaded, with the advice recorded". Shown to the operator first.
- *Tests (A):* a call-only card with no code loads and the choice is in the log; a
  page card with no QR block is still refused. (J): a fourth journey, call only with
  no offer code, through to a readout that says it cannot be measured (extended when
  stage 10 is built).

**15.3 The owner records a request not to be mailed.** 🔴 The third thing that gets a
message box (PRD FR-7). A reader who phones, or who opened a page with no code, is
told to ask the business; today the owner then has no way to record it.
- `ASK` tool `request_do_not_mail(search)`: finds the business's own contact by phone
  or name and sets the pane.
- `GET /campaigns/{id}/pane/do-not-mail/{contact_id}`: the business's name and
  address, what the mark does, and a button.
- `POST /campaigns/{id}/do-not-mail/{contact_id}`: checks that the contact is this
  campaign's business's, then calls the existing `suppress(contact_id, "mail",
  reason)`. A row in the log.
- **A mark is only ever added.** `suppress` is permanent by design and there is no
  verb to remove a mail mark; nothing here adds one. "Changing a do-not-contact mark"
  in the PRD means this.
- *Tests (A, `test_web_do_not_mail.py`):* the button marks the contact, writes the
  tombstone for this business, and logs it; another business's contact is refused;
  the invariant of 3.3 covers "the guide cannot mark".

**15.4 The businesses beyond the size are kept.** 🔴 Migration 0024:

```sql
-- 0024.list-slices.sql   (draft)
alter table list_members add column slice integer check (slice > 0);
create index list_members_slice_idx on list_members (list_id, slice);
```

- `plan_cycle` stops deleting the members beyond the size. It numbers every ready
  member in the fixed order it already uses, `size` to a slice, and plans the cycle
  for slice 1. The audience rule of each mailing names the list and the slice.
- This is here, before the first real mailing, and not in stage 17, so that the first
  real list is never trimmed away: what is deleted cannot be brought back without a
  new fetch.
- **Frozen suites pin the trim** (`tests/acceptance/test_cycle.py`, `test_lists.py`,
  and the campaign journey): their "trimmed once" cases change to "kept as slices",
  and the list report's "trimmed" count becomes "waiting". Shown to the operator
  first.
- *Tests (A):* 700 ready contacts and a size of 300 give slices of 300, 300, and 100
  and delete nobody; all three mailings of the cycle go to slice 1; the audience of a
  mailing never contains a member of another slice.

**15.5 The source and its terms, before the fetch.** 🟡 PRD FR-3. The list preview's
pane names the source, its release, and its terms of use in one or two plain
sentences, kept with the directory's adapter. The fetch's row in the log names them.
- *Test (A):* the preview pane shows the terms; the fetch is logged with them.

**The lead email stays a form field,** as built at 5.4, and is the one thing the owner
types outside the conversation: an address the guide must never be able to set,
because the guide reads text it did not write. It spends nothing and gets no message
box.

**Then stage 9.3, the first real mailing,** with the gate of 9 unchanged.

### Stage 16 — before the second mailing is due

**16.1 The guide's emails.** 🟡 PRD FR-11. `jobs/nightly.py` gains one step. For each
campaign, a note is sent for two reasons and no others:
- **A sign-off is waiting:** a pane with a button has been showing since the last
  run, or a planned mailing falls due within a week and is not yet approved.
- **A report is ready:** a mailing has reached its reading date. This note asks for
  the owner's counts.

One note for each reason and each mailing, once; a row in the log says it was sent.
Sent through the `Mailer` seam (`seams/mailer.py`, `SmtpMailer`), which sends to an
address; the partner sender is not used.
- **Who it goes to:** the addresses allowed to sign in (`users`). Through the first
  two phases that is the operator, who is the one person who can follow the link. It
  does not go to the business's lead email: that address may not exist, and in the
  second phase it belongs to an owner who cannot sign in. The third phase ties a
  signed-in person to their business, and the note follows.
- *Tests (A):* each reason sends one note and not a second; nothing is sent for an
  ended campaign; no note goes to a lead email.
- **Open:** who runs the nightly in the campaign checkout (§8, row 6) decides whether
  these notes go out without the operator.

**16.2 The brief.** 🟡 `chat-flow.md` §1. `guide/brief.py` assembles the brief from
the database and the log: the question, the fit check and any warning, the list and
its counts, the card and its version, how readers respond, what is approved, what is
due and when, and the last ten rows of the log. The guide's own notes are a short
section, written at the close of a sitting through one tool, `write_notes`, limited
in length, with each version kept as a row in the log.
- The state file is no longer written by the model. `read_state` and `write_state`
  go; the file in the campaign's folder becomes a copy of the brief, for a person to
  read.
- **Frozen suites pin the model-written state file** (`test_campaigns.py`,
  `test_guide_loop.py`, `test_guide_tools.py`, `test_web_chat.py`, `test_designer.py`,
  the campaign journey; and 13.3's own test). Their cases change from "the state file
  holds what the model wrote" to "the brief holds what the database and the log say".
  Shown to the operator first.
- *Tests (A):* a campaign at each step of the strip gives the expected brief with no
  model involved; notes over the limit are refused; a new sitting starts from the
  brief; an old version of the notes can be read back.

**16.3 Turns in a shape of our own.** 🔴 Migration 0026. The neutral turn is a type of
our own beside `Turn` (`domain/types.py`, as 3.1 put the others): words, a request to call a function (its name, its inputs, an id), and
a function's result. `campaign_messages` gains `turn jsonb` in that shape;
`blocks` stays as the provider's original, with the provider's name beside it.

```sql
-- 0026.neutral-turns.sql   (draft)
alter table campaign_messages
  add column turn     jsonb,
  add column provider text;
update campaign_messages set provider = 'anthropic' where role = 'guide' and blocks is not null;
```

- `turn` for the rows that exist is filled by a one-time job run through the adapter
  (`jobs/campaign_cli.py`, `backfill-turns`), not in SQL: only the adapter knows how
  to read its own blocks.
- A sitting is replayed from `blocks` when the provider is the one that wrote it, and
  from `turn` otherwise. Since the brief starts every sitting, a change of provider
  takes effect cleanly at the next one.
- The `strict` setting on a tool's specification (`guide/tools.py`), which exists for
  an Anthropic limit, moves inside the Anthropic adapter.
- *Tests (A):* a sitting written by one fake provider is continued by a second from
  the neutral turns; the Anthropic adapter's suite passes unchanged; rows written
  before the migration are filled by the one-time job and replay as before.

### Stage 17 — before a list is mailed a second time

Adds to stage 11. `list-flow.md` step 12. The slices themselves are kept from 15.4.

**17.1 The next cycle.** 🟡 A campaign is one question, and the next slice answers the
same question, so a later cycle belongs to the same campaign.
- `plan_cycle` is allowed again when every mailing of the campaign's last cycle is
  sent or cancelled; while one is still a draft or approved it refuses as today
  (`cycle_exists`). It plans the lowest-numbered slice that is not resting.
- The first cycle's mailings keep their names, `<campaign-slug>-<n>`. A later cycle's
  are `<campaign-slug>-c<cycle>-<n>`.
- *Tests (A):* a second cycle is refused during the first and planned after it, for
  slice 2, with names that do not collide.

**17.2 The rest, and taking turns.** 🟡 With 11.1: a slice rests for
`LIST_REST_MONTHS` after its third mailing. Slice 1 comes round again only when every
slice has had a turn and its own rest has passed. A slice that comes round again is
refused (`slice_not_refreshed`) until 17.3 has been run for it since its rest began.
- `LOOK` tool `list_calendar(list_id)`: each slice, where it stands, and when it is
  next free.
- *Tests (A):* the calendar for three slices over two rounds; a resting slice is
  refused (`list_resting`); a slice due again is refused until refreshed.

**17.3 The refresh.** 🔴 (it fetches and loads, as 4.6 did) `refresh_list(list_id)`:
fetch again for the business; drop members now closed or gone; add new ones to the
waiting slices; keep every mark and every responder out; return what changed, for the
pane. A `MAKE` tool of the same name starts it as a job, as `fetch_list` does.
- *Tests (A):* a fixture release with one closed, one moved, and two new businesses;
  a member with a do-not-mail mark is not brought back; the invariant of 4.6 holds
  after a refresh.

**17.4 Responders stay out.** 🔴 (an audience key, as 6.2 was) The key of 6.2,
`fresh_in_campaign`, already leaves out a contact who responded to a card of this
campaign, and a later cycle is the same campaign (17.1), so a responder in slice 1
stays out when slice 1 comes round. What is added: a contact who responded is not
moved into a waiting slice by a refresh.
- *Tests (A):* a contact who sent the form in cycle 1 is not in any mailing of a
  later cycle of that campaign; a bare visit removes nobody.

**17.5 The running total.** 🟡 `list_standing(list_id)`: what the list has cost so
far, what the customers won from it are worth by the owner's count, and how many full
cycles the total has been below break-even. A `LOOK` tool of the same name. The
guide's three-step advice (`report-flow.md`, step 8) is in its instructions; code
only states the figures.
- *Tests (U):* the three cases, with made-up money.

### Stage 18 — one tool, and the old data removed

After the first real mailing. **Every step that destroys something waits for the
operator's word at that moment; this plan is not that word.**

**The order inside this stage matters.** 18.1 to 18.3 come before nevermisscall's
first mailing: that business must hold every earlier refusal before it mails anyone.
18.4 to 18.6 can wait as long as the operator likes; nothing else depends on them.
The older engine keeps running from `main` and its own checkout until 18.2.

**18.1 What the calling program is, in code.** 🟢 A written list for the operator of
what goes and what stays, made by reading the imports, before anything is removed.
Expected to go: `service/assignment.py`, `service/custody.py`,
`service/dnc_snapshots.py`, `service/nudges.py`, the partner and DNC jobs, the
partner report in `judgment/`, `workers/dnc-upload`, their routes, their tests, and
their tables. Expected to stay: contacts, the intake adapters, do-not-contact, lists,
cards, mailings, printing, the nightly's delivery and return steps.

**18.2 The calling program stops, and the final backup is taken.** 🔴 On the
operator's word: the production checkout's scheduled jobs are switched off, so the
older database no longer changes; then one full backup of it, kept offline. Nothing
is dropped here.

**18.3 The requests not to be contacted are carried over.** 🔴 From that backup's
database, read-only: every tombstone, and every do-not-mail and do-not-call mark that
has no tombstone (4.11's rule). Loaded with `carry_refusals(rows, business_id)` for
the nevermisscall business. Checked: the count carried equals the count read, and a
sample of ten is looked up by hand.
- Voice and SMS requests are carried as they are, although this product does not
  call: the promise was made, and how long it must be kept is an open question (PRD
  §13).

**18.4 The calling code is removed.** 🔴 By the list of 18.1, with its tests. The
frozen acceptance suites that go with it are removed with the operator's approval,
named one by one.

**18.5 The columns are tightened.** 🔴 Migration 0027, written from 18.1's list when
that list is agreed, so its SQL is not drafted here: `business_id` becomes required on
the four tables of 12.2; the older engine's tables, which are empty in the product's
own database, are dropped from it; the "no business" branches of 12.3 to 12.5 and the
old drift rule of 14.4 are removed.

**18.6 The old data and the old branch.** 🔴 In this order, each on the operator's
word: 18.3's check is repeated against the backup of 18.2; the older databases are
dropped (`mailengine_prod`, `mailengine_dev`); `contact-engine` is deleted locally
and on GitHub; `dm-chatbox` becomes `main`. `ingestion-app-1/` is left alone.

### 10.1 What this review took out

Two-card comparisons (the comparison test in the reports and the comparison rules of
the card), tracked phone numbers, and video are not in the first version. A separate
"for everyone" do-not-mail mark is not needed once marks are each customer's own.

### 10.2 Open, and blocking a step

| # | Open | Blocks | Whose |
|---|---|---|---|
| 12 | `mailengine_chatbox_dev` holds leftovers that cannot be given to one business (12.0) | 12.2 there | The operator's word to drop it and make it again; the plan assumes yes. (`mailengine_campaign` was read on 2026-12-12 and holds one seed and nothing else.) |
| 13 | The reserved page names beyond the six listed | Nothing: 13.2 is built with the six | The operator may add more at any time |
| 14 | Whether the log should also record what the owner typed, or only actions (the conversation is already kept) | 14.1 | The operator; the plan assumes actions only |
| 15 | The length limit on the guide's notes | 16.2 | The operator; 1,500 characters proposed |
| 16 | Who runs the nightly in the campaign checkout | 16.1's notes going out unattended; until answered they go out when the operator runs it | The operator (also §8, row 6) |
| 17 | Where the product runs once `dm-chatbox` is `main`: the campaign checkout becomes production, or a new one | 18.6 | The operator |
| 18 | How long a do-not-call request must be kept now that calling has ended | Nothing: 18.3 keeps them without limit until answered | The operator, with counsel |
| 19 | Whether the frozen suites named in 12.3, 15.1, 15.2, 15.4, 16.2, and 18.4 may change | Each of those steps | The operator, each shown first |
| 20 | The price of a token, for showing what the guide costs in money | Nothing: 14.2 stores tokens | The operator, when the total is first read |
