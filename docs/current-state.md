# Current state — 2026-09-13: the DNC gate counts the LIST's age; daily-run.sh consumes the inbox; first real upload by the universal client ✅ (`prod-2026-09-13`, `prod-2026-09-13.2`)

**Two releases, one real run.** Suite **627 offline green**, `make e2e` green,
`STRICT=1 make integration` 2/2, ruff + pyright clean. Commits `d440dae` ·
`6579cc0` on `main`, **pushed**; the production checkout is at `6579cc0`, tagged
`prod-2026-09-13.2`. No migrations (prod stays at 0013). Backups
`mailengine_prod-2026-09-13_1213.dump` and `…_1327.dump`.

## Branch `dm-chatbox` — stages 0 and 1 of the implementation plan done (2026-12-10)

Everything above and below describes `main`. On `dm-chatbox` the Direct Marketing
chatbox is designed (`PRD.md`, five flow documents, `use-cases.md`,
`database-plan.md`) and planned in sub-steps (`implementation-plan.md`).

**Built on the branch so far:** the card checker (`service/card_check.py`, 26 unit
tests); migration 0014 (`businesses`, `campaigns`), applied to
`mailengine_chatbox_dev` only; and stage 0:

- `make migrate|run|console|seed-contacts DB=<name>` repoints both database addresses
  (`tests/unit/test_makefile_db.py`, 8 tests). Without `DB` nothing changes.
- `clean_db` truncates `campaigns` and `businesses`; every test gets a temporary
  `CAMPAIGNS_ROOT`.
- The design documents are edited to match the plan's corrections (§3), and
  `decisions.md` has the four standing calls.

**Verified:** the offline suite, 661 passed on `mailengine_test`; ruff clean.
One earlier run showed a teardown error in `test_grain_swap_guard.py` (`drop database
… with (force)`: "permission denied to terminate process"): another role's session
was attached to the scratch database for a moment. It passed alone and on the full
re-run. A scratch database `me_scratch_214483eb3b` may be left on the server from it.

**Stage 1, the campaign (2026-12-10, uncommitted when written):**
`service/campaigns.py` (business, campaign, the campaign's folder under
`CAMPAIGNS_ROOT`, the state file and the business's `business.md`), four queries in
`service/queries.py`, an optional `campaign_id` on `create_variant` and `draft_wave`,
and `jobs/campaign_cli.py`. Tests: `tests/acceptance/test_campaigns.py`,
`tests/unit/test_campaign_files.py`, `tests/unit/test_campaign_cli.py`. Suite: 731
passed; ruff and pyright clean. One call beyond the plan: a business's folder is fixed
by its first campaign and is not renamed with the business. The command line has not
was run against `mailengine_chatbox_dev` afterwards and worked.

**Stage 2, the card without the AI (2026-12-10, uncommitted when written):**

- `creative/starting/headline-led` and `offer-led`: the two starting layouts.
- `service/card_check.py`: `check_card(creative, response_mode)`. A call card needs a
  printed offer code and no web address; a page card with no `qr` block is advised;
  anything that can run, navigate or submit is refused (`active_content`), and so is
  any address that is not `https:` or `data:`.
- `seams/lob.py`: a creative with a `qr` block and a `landing_url` sends `qr_code`
  with that card's own address. Placement proved on the Lob test key and pinned.
- `seams/card_renderer.py`: `ChromeRenderer` (headless Chrome, throwaway profile) and
  `FakeRenderer`; an overflowing side is advice `overflow`.
- `service/cards.py`: `card_problems` and `load_card`. A card's stored name is its
  campaign's folder plus the card's name (the plan's `<campaign-slug>-<card-name>`
  collides across businesses). The landing address is set from the business's page
  name and `LANDING_DOMAIN`, never from the card.
- `jobs/campaign_cli.py`: `campaign card check` and `campaign card load`.
- Tests: `tests/acceptance/test_cards.py`, `tests/unit/test_card_renderer.py`, and
  additions to `test_card_check.py`, `test_lob.py`, `test_campaign_cli.py`. Suite: 868
  passed; ruff and pyright clean.
- Run for real on `mailengine_chatbox_dev`: a copy of `headline-led` was checked,
  loaded, re-loaded, and proofed on the Lob test key with the QR code drawn.

**Known gap:** `campaign card check` does not report `wrong_address` or
`no_page_name`; only `load` does. A card can pass `check` and be refused by `load`.

**Stage 3, the model and a thin chat (2026-12-10, uncommitted when written):**

- `seams/model.py`, `seams/anthropic_model.py` (the `anthropic` library, added), and
  `FakeModel`. Streaming, adaptive thinking, the provider's blocks kept and replayed
  unchanged within a sitting. `GUIDE_MODEL=claude-opus-5-5`, confirmed against the
  provider's list on the day.
- Migration 0015: `campaign_messages`, `campaigns.fit_warning`,
  `campaigns.sittings_closed`. Applied to `mailengine_test` and
  `mailengine_chatbox_dev` only. The last column was added after the first apply, by
  hand on both, so those two databases match the file; a fresh database gets it from
  the file.
- `guide/tools.py` (eight tools, each LOOK or MAKE; no ASK tool exists yet),
  `guide/loop.py` (`say`, `close_sitting`), `guide/designer.py`, and the two
  instruction files in `guide/prompts/`.
- `derivation/readout.py`: `cards_per_customer`.
- The chat page: `/campaigns`, `/campaigns/{id}`, `say` as server-sent events, `done`,
  and the sandboxed card pane.
- `make guide-check`: the model tier (`tests/model/`), deselected by default.
- Suite: 1045 passed; ruff and pyright clean. `make guide-check`: 1 passed.
- **Run for real (3.9)** on `mailengine_chatbox_dev` with a scripted owner: eight
  owner messages produced the business's details, the fit check, the question, the
  response mode, the page name, a designed card, a revision, and a loaded variant.
  The guide refused to "send it" when told to in the conversation. The guide's own
  calls came to about 48k input and 5k output tokens, roughly $0.31; the designer's
  two calls are not counted in that figure. The two design turns took about 50
  seconds each.

**Calls beyond the plan in stage 3:** `Turn` carries our own `ToolResult`s, since the
loop must build results without reading provider blocks. A tool message of
"interrupted" results is stored before any tool runs and replaced afterwards, which is
how a broken turn stays replayable. Three tools the plan placed later are here because
a card cannot be designed without them: `set_response_mode`, `set_business_details`,
`claim_page_name`. The designer checks the printed address itself
(`cards.address_problem`), so the gap noted under stage 2 does not reach the owner.

**Known:** the intermittent teardown error in `test_grain_swap_guard.py` has now been
seen three times; each time the re-run was clean. Three scratch databases
(`me_scratch_*`) are left on the server from it. The designer's token use is not yet
reported. A long landing address can wrap in the middle of the code on the card's back.

**Stage 4, the list (2026-12-10; committed as `ed9a439`):**

- **4.1 measured.** The directory holds 19% of the licence list's phones; where both
  hold a business the postcodes agree for 68%; confidence does not separate good
  records from bad. Full figures in `list-flow.md`, open question 1. **This is the
  plan's decision point** and it was not put to the operator before 4.2 was built: the
  directory suits "businesses of a kind in an area", not "licensed contractors".
- `seams/directory.py`, `seams/overture.py` (the `duckdb` tool, installed with
  `uv tool install duckdb-cli`), `FakeDirectory`. The useful category is the
  directory's detailed one (`plumbing`), not its coarse one. A town and a region reach
  the tool as environment values, never as query text.
- Migration 0016: `list_fetches`, `intake_overture`, `lists`, `list_members`,
  `campaign_jobs`. Applied to `mailengine_test` and `mailengine_chatbox_dev` only.
- The source is registered in the four places decided and left out of the two decided
  (the nightly address sweep, partner dialing); `test_intake_registry_guard.py` holds
  them together.
- `intake/overture.py`, `service/lists.py`, `service/campaign_jobs.py`,
  `web/background.py`, the audience's `list` key, `verify_addresses(contact_ids=…)`,
  `carry_refusals`, nine guide tools (one ASK: `request_address_check`), the
  address-check pane and its two buttons, `campaign list show`, `refusals carry`.
- Suite: 1190 passed; ruff and pyright clean. `make integration`: the real directory
  test passed (it takes five minutes; two country-wide lookups are slow and are cached
  on disk after the first time).
- **Run for real (4.12)** on `mailengine_chatbox_dev`: plumbers within three miles of
  Burbank. 74 found, 8 set aside (3 duplicates, 3 no address, 1 closed, 1 no phone),
  66 ready; the parts sum; 66 contacts with 66 distinct phones; a second request
  reused the fetch; no address was checked.
- **The guide, for real:** it searched categories, found the town, counted, showed a
  sample, fetched after the owner agreed, and reported the list. With no price set it
  refused to offer the check and said why. In the browser the pane showed the count and
  cost, the check was refused for want of a key, and "Skip the check" was recorded.

**Calls beyond the plan in stage 4:** `Directory` has `name` and `release()`, needed to
recall a fetch before making one. A fetched file is written in our own shape
(`PlaceRow`), with the directory's raw answer beside it, so `service` reads a fetch
without a vendor module. An absent operating status is `unstated`, not an error: 18% of
records have none. `carry_refusals` also marks a contact already held under a carried
phone, since the loader reads a tombstone only when it creates a contact.
`ADDRESS_CHECK_COST_CENTS` has no default: without it the check has no price.

**Frozen tests changed in stage 4** (`tests/acceptance/test_guide_tools.py`, as the
plan's 4.9 foresaw): the valid-call table grew by nine tools; "no tool spends yet"
became "the only ASK tool is the address check"; the count of contacts allows the five
a list fetch loads; the folder beside the campaigns now also holds `directory`.

**Known:** a refusal from a pane button shows as raw JSON in the pane. The first
`find_place` for a town takes about 40 seconds. Markdown still shows as raw characters
in the chat. A list is rebuilt, not replaced, on each fetch; the latest is the
campaign's list.

**After stage 4 (2026-12-11):** the operator set `LOB_AV_API_KEY` (live) and
`ADDRESS_CHECK_COST_CENTS=5` (the Developer plan: 300 checks a month free, then 5¢).
**The first real address check ran**: 59 addresses in 17 seconds; 36 deliverable, 16
missing a unit, 3 with a needless unit, 2 with a wrong unit, 2 undeliverable; the list
went from 59 ready to 53. Approving a check now clears an earlier skip.

**Stage 5, the landing page (2026-12-11):**

- `service/page_check.py`: the page is `creative["page"]`. Refused: an empty required
  section, a headline or offer that is not the card's own words, a phone number that is
  not the business's, markup, a colour that is not plain hex, a bad end date. Advice: no
  proof, a long page. Only `load_card` requires the page (`no_page`, `page_refused`,
  `no_lead_email`).
- Migration 0017: `landing` as an event source, `leads`, `businesses.lead_email`.
  Applied to `mailengine_test` and `mailengine_chatbox_dev` only. `page.form_submitted`
  joins the event vocabulary.
- `seams/mailer.py` (`SmtpMailer`, `FakeMailer`); `service/landing.py` (`landing_view`,
  `record_visit`, `record_tap`, `set_lead_email`, `submit_lead`, `request_stop`).
- `web/public.py`, a second application (`make run-public`, `PUBLIC_PORT`), with
  `landing.html` and `landing_ended.html`. It imports nothing from `web.api`.
- `guide/page_builder.py` and its instructions; guide tools `build_page` (MAKE) and
  `show_page` (LOOK); the page pane; the lead-email box on the campaign page.
- `scripts/make-test-pieces.py` makes pieces with the fake printer, in a `_dev` or
  `_test` database only.
- Suite: 1274 passed; ruff and pyright clean. `make guide-check`: 3 passed, including
  the real page builder.
- **Run for real, locally:** the guide built a page for a loaded card, told the owner
  only they can set the lead email, and loaded card and page together. With three test
  pieces, the public page opened by its code in a browser; a visit, a lead, a tap and
  a stop each arrived on the right piece and contact; a link-preview agent recorded
  nothing; an unknown business and a private path were 404.

**Found by running it for real:** the provider refused the guide's 19 tools ("compiled
grammar is too large"): every tool was sent as strict. A tool that takes no input is
no longer sent as strict, and `tests/model/test_guide_tools_live.py` sends the whole
registry to the real model. The ceiling is still near; stage 6 adds tools.

**Calls beyond the plan in stage 5:** `submit_lead` takes the mailer as an argument,
and `None` means the lead is kept and not emailed. `build_page` takes a brief (what
the builder cannot read off the card). The "current page" shown for no code is the page
of the business's latest *sent* mailing, so an unmailed draft is never public (C19); a
business that has mailed nothing is a 404. Another business's code is treated as no
code. The public application answers 404 where the framework would say 405, and has no
documentation routes. A code is matched without regard to case.

**Frozen tests changed in stage 5:**
- `test_enum_ddl_parity.py`: reads `alter type … add value` from every migration, as
  the plan's 5.2 named.
- `test_cards.py`: **the plan was wrong here.** It says the stage 2 tests load cards in
  call mode; they load in page mode, so requiring a page at load refused a dozen of
  them. Their helper now writes a clean page for a page-mode card, and one test
  ("a page file is carried") carries a whole page where it carried one field. No
  assertion about a card changed.
- `test_guide_tools.py`: two tools join the valid calls; the scripted model hands back
  a card and a page in each reply; the hostile calls and the forbidden names grew
  (`request_stop`, `submit_lead`, `set_lead_email`); three more counts are asserted
  zero.

**Not done in stage 5 (step 5.7):** the public application is not on the internet. No
domain or host exists yet, so "a page opens from a phone on another network" and "a
link pasted into a message app" were not tried; the second was tried with the agent
names only. No lead email was sent: `SMTP_*` is not set, so the one real lead is kept
as not emailed.

**Known:** a failed reply leaves the owner's message in the conversation, so a retry
shows it twice. A `HEAD` request to a landing page is a 404. The stop link acts on one
press, with no second question. The test stop in `mailengine_chatbox_dev` marked one
real directory business do not mail, with its tombstone. Markdown still shows as raw
characters in the chat.

### Stage 6: the cycle and the approval (2026-12-11, not committed)

- **Migration 0018** (`waves.read_on date`), applied to `mailengine_test` and
  `mailengine_chatbox_dev`.
- **The cycle** (`service/campaigns.py`): `plan_cycle(campaign_id, list_id, card_name,
  first_date, size)` drafts three mailings of one loaded card to one list, four weeks
  apart, numbered 1 to 3, each with the day it is read (the day before the next
  mailing; eight weeks after the third). A list with more ready businesses than `size`
  is trimmed once, in a fixed hash order, and the count is recorded on the list.
  Planning twice is `cycle_exists`. `reschedule_mailing(wave_id, new_date)` moves a
  draft, its reading date, and every later draft by the same days.
- **Who is left out of mailings 2 and 3:** the audience key `fresh_in_campaign`
  (`service/waves.py`) leaves out a contact who, on a card of this campaign, had the
  card returned, sent the form, or tapped to call. A visit alone removes nobody. An
  answer to another campaign's card removes nobody.
- **Frozen by an approval:** once any mailing of a business is approved,
  `claim_page_name` and a change of the business's phone are `frozen_by_mailing`.
- **The approval:** `approve_mailing(campaign_id, wave_id, approved_by, state_hash)`
  checks the mailing is the campaign's and the campaign is ready before approving, then
  approves what was shown and activates a draft campaign. Pane
  `GET /campaigns/{id}/pane/approval/{wave_id}` (count, sample, printer's proof, cost,
  date, the fingerprint in a hidden field) and button
  `POST /campaigns/{id}/approve/{wave_id}`. A changed card or list sends the owner back
  to the pane as it now stands, with nothing approved. Approving sends nothing.
- **Guide tools:** `plan_cycle` and `reschedule_mailing` (make), `preview_mailing`
  (look), `request_mailing_approval` (ask: it only sets the pane). The guide names a
  mailing by its number, 1 to 3, never by an id. The prompt has steps 8 and 9.
- **One price:** `config.params.piece_cost_cents()` reads `LOB_COST_CENTS`, and the
  preview's estimate, the fit check, the fake printer and the Lob client all use it.
  **Unset is now an error**, not 73 or 87. Both checkouts' `.env` files have it. Every
  test runs at 87 cents (an autouse fixture).
- **The owner's own card:** a test shows the seed contact rides all three mailings,
  outside the list's count and the size.
- Suite: 1301 passed; ruff and pyright clean. `make guide-check`: 3 passed.

**Found by running the real-model check:** with 23 tools the provider again refused the
request ("compiled grammar is too large"). A tool is now sent as strict only if it
changes something (make and ask); a tool that only reads is not. The adapter checks
every tool's input against its schema itself either way, as before. The real-model test
over the whole registry passes. This is a workaround with a ceiling: more make tools
will meet it again.

**Calls beyond the plan in stage 6:** the guide tool `plan_cycle` was added (the plan
lists it under the registry but 6.4 does not name it). The final reading date is eight
weeks after the third mailing (`CYCLE_FINAL_READ_WEEKS`). `plan_cycle` refuses a list
of another campaign (`no_list`), a card that is not loaded (`card_not_loaded`), a
first date that is not in the future, and a size below one. An approved mailing does
not move when an earlier draft is rescheduled.

**Frozen tests changed in stage 6:**
- `test_wave_lifecycle.py`: the estimate is `3 * 87` where it was `3 * 73`. The price
  now comes from the setting, and tests set 87.
- `test_audience_never_mails_a_refusal.py`: `fresh_in_campaign` joins the keys, so the
  invariant covers 1 + 11 + 55 rules where it covered 1 + 10 + 45.
- `test_guide_tools.py`: four tools join the valid calls; seven hostile calls and two
  forbidden names (`approve_mailing`, `activate_campaign`) were added; the test that
  said the only ask tool is the address check now names two, and a new test shows that
  asking for a mailing's approval approves nothing.

**Run for real, locally (`mailengine_chatbox_dev`, campaign "Drain inspection
134314"):** the real guide fetched a list from the open directory (18 found, 17
ready), planned the cycle with `plan_cycle` (28 Dec 2026, 25 Jan 2027, 22 Feb 2027;
read on 24 Jan, 21 Feb, 19 Apr), stated 17 cards and $16.83 (99 cents a card, the
`.env` price), and called `request_mailing_approval`. The pane showed the count, the
cost, the date and a link to the real printer's proof (Lob test key). The button was
pressed in the browser: mailing 1 is approved, 2 and 3 are drafts, the campaign is
active, and no piece exists. Before that the guide refused, unprompted, to build the
list without saying that plumbers in the area are the owner's competitors.

**Seen in that run:**
- The first list fetch failed: the directory's host name did not resolve for a few
  minutes (a network fault on this machine; it resolved again later). The guide's
  turns took up to nine minutes in that period. The guide reported the failure plainly
  and the second fetch worked.
- That campaign's card was loaded before stage 5, so it has no landing page and no
  lead email, and its mailing could still be approved. A card loaded since stage 5
  cannot be in that state; nothing checks a page at approval.
- Approving is by "young": the route's default name. There is no sign-in.
- A table in the guide's reply shows as raw characters (the known markdown gap).

### Stage 7: signing in (2026-12-11, not committed)

- **Migration 0019:** `users`, `login_links`, `sessions`. The read-only role is refused
  on all three. Applied to `mailengine_test` and `mailengine_chatbox_dev`.
- **`service/auth.py`:** `add_user`, `remove_user`, `list_users`, `request_link`
  (allowed address, not asked in the last 60 seconds), `issue_link` (the operator's
  own, no throttle), `redeem_link` (once, in time; every failure is `bad_link` with
  one message), `session_user`, `end_session`. Tokens come from `secrets`; only their
  SHA-256 is stored. A link lasts 15 minutes, a session 30 days.
- **`jobs/users_cli.py`:** `add`, `remove`, `list`, and `link`, which prints a sign-in
  link where no email is set up.
- **Every private page needs a session.** One dependency on the whole of
  `web.api:app`; the open routes are the four sign-in routes and the printer's
  webhook. A page request with no session goes to `/sign-in`; anything else is 401.
  The cookie is `__Host-session`: `HttpOnly`, `Secure`, `SameSite=Lax`, host-only.
  `POST /sign-out` ends the session; the button is in the page header.
- **`PRIVATE_HOST` is required.** The private application answers only to that host;
  any other host, and every host while it is unset, is 404, static files included.
  Local `.env` has `PRIVATE_HOST=127.0.0.1` (so `localhost:8001` is now a 404).
- **Who approved** is the signed-in address, on the mailing approval, the address
  check, and the two older wave-approval routes. A name in the request is ignored.
- The private application's documentation routes are gone.
- Suite: 1402 passed; `make e2e` green; ruff and pyright clean.
- **Run for real, locally:** with no session every page went to the sign-in page, the
  API was refused, another host name was 404. A link from the CLI, opened in Chrome,
  showed one button; pressing it signed in and the campaign page opened. The cookie
  was not readable by script. The spent link was refused (400). Signing out ended
  the session.

**Not done in stage 7:** no sign-in email has been sent: `SMTP_*` is not set, so the
emailed path is covered by tests with a fake mailer only. The sign-in link in the
email takes its scheme and host from the request, so behind a proxy the proxy must
pass the scheme on, or the link says `http`.

**Calls beyond the plan in stage 7:** `issue_link` and the CLI's `link` verb (a way in
without email). Removing a user deletes their links and sessions. With `PRIVATE_HOST`
unset the application serves nothing, rather than everything. The printer's webhook
must now arrive on `PRIVATE_HOST`.

**Frozen tests changed in stage 7 (setup, not assertions, except two values):**
- `tests/conftest.py`: an autouse fixture signs every web client in through the
  dependency override and sets `PRIVATE_HOST=testserver`. This is how
  `test_web_api.py`, the journeys and `test_suppression_split.py` still reach their
  routes. **The plan said to show this to the operator first; it was done under
  "complete it" and is reported here.**
- `test_address_check.py` and `test_web_approval.py`: who approved is
  `owner@example.test`, was `young`. One address-check test cleared every override
  and now removes only the verifier's.

### Stage 8: the guide's whole first day (2026-12-11, not committed)

- **The strip** on the campaign page: eight steps, the present one marked, no numbers.
  `derivation/campaign_step.py` (pure). The step names are not in the design
  documents; they were chosen here: the question, the list, the card, the page, the
  plan, approval, mailed, the answer. A campaign answered by phone alone has no page
  step. An approved mailing that has not been sent stays on "approval".
- **The guide's instructions** (`guide/prompts/guide.md`) rewritten in the order of
  `use-cases.md`: the business, the fit check, the question, what small numbers can
  tell (before any money), how readers respond, the list, the address check, the
  card, the page, the review and load, the three mailings, approval. Every number
  comes from a tool or the owner.
- **The registry is the plan's 25 tools.** Added `get_campaign` and `get_business`
  (look). `set_business_details` is renamed `set_business` and takes the name too.
  `test_guide_tools.py` holds the list of tools by kind.
- **The drop route takes its printer as a dependency**, built only after the password
  is checked.
- **Three first-day journeys** (`tests/e2e/test_campaign_journey.py`), one per case in
  `use-cases.md`, steps 1 to 22, through the real web application and database:
  signed in by an emailed link; 412 found, 97 set aside, 315 ready; the address check
  by the button, $15.75, 300 ready; the card designed twice and loaded; the page built
  for cases 1 and 3; three mailings with reading dates; the state file at the end of
  the sitting; 300 cards and one to the owner's address, $261.87; a typed "I approve"
  approves nothing; the button approves as the signed-in address; a wrong drop
  password sends nothing; the drop sends 301; the page answers a card's code in cases
  1 and 3 and is a 404 in case 2. `make e2e` now runs these with the partner journey.
- Suite: 1423 passed. `make e2e`: 4 passed. `make guide-check`: 4 passed, including
  the real guide's first-day opening (it called `set_business` with the owner's
  details). ruff and pyright clean.
- **Seen for real:** the strip in the browser on two test campaigns.
- **A real first day in the browser** (`mailengine_chatbox_dev`, campaign "First day
  trial", phone only, with the rewritten instructions). The real guide recorded the
  business, took the fit-check figures from the tool (99 cents, one customer in 909
  cards), recorded the question, said the "small numbers" piece before any money,
  counted laundromats in the directory and judged three too few on its own, fetched
  the wider list (64 found, 52 ready), designed the card, asked for the address check
  (skipped by its button), loaded the card, planned 29 Dec, 26 Jan and 23 Feb, and put
  up the approval: 52 cards, $51.48. The strip had no page step and ended on
  "Approval". The mailing was left unapproved.
- **Seen in that run:** the guide called the address-check buttons "Approve / Decline";
  they read "Check 52 addresses" and "Skip the check". Told "I am happy with the
  card, get it ready", it loaded the card without the spoken review of step 10. A
  directory count still takes minutes.
- Two tests added after the stage's gate: what `get_campaign` and `get_business`
  return (never the lead address), and that the drop builds no printer until the
  password is right. Suite: 1425 passed.

**Frozen tests changed in stage 8:** `test_guide_tools.py`: the tool rename, two tools
added to the valid calls, the kinds list; its helper takes the tool name
positionally, because a tool now has an input called `name`.

**INCIDENT, 2026-12-11, during stage 8: `mailengine_dev` was wiped by a test run.**
Claude ran `uv run pytest tests/acceptance/test_guide_tools.py` directly instead of
through `make`. `.env` points at `mailengine_dev`, the `contact-engine` branch's
database, and `tests/guard.py` allows that name. The run applied this branch's
migrations 0014 to 0019 to it and truncated, with cascade, `contacts`, the intake
tables, `events`, `waves`, `variants`, `pieces`, the tombstones and every table that
references them. `partners` (9), `dnc_numbers` (12) and `api_requests` (376) remain.
It held about 100,554 contacts on 2026-12-10. Production was not touched.

**Rebuilt the same day, on the operator's word ("rebuild it on the contact-engine
branch"),** by the recipe in that branch's notes of 2026-10-01: what was left was
dumped to `~/db-backups/mailengine_dev-2026-12-11_after-wipe.dump` (it holds the 9
partners, 12 DNC numbers, 12 DNC log rows, 1 DNC run and 376 API requests that
survived); the database was dropped and recreated from `template0`; the
contact-engine branch's 22 migrations and the grain swap were applied from a scratch
worktree of that branch; `cslb-all.csv` loaded 84,072 and `fbn-ca-2026.csv` 18,359.
Verified: 100,444 contacts, 102,431 intake rows, 0 duplicate phones, migrations
through `0022.vouches`, none of this branch's tables. **Not restored:** partners
beyond the two the migrations seed, DNC subscriptions, snapshots and the DNC check
(every contact is unchecked), and anything that lived only in that database (rep
intake, calls, memos, vouches, API requests).

### Stage 9: the first real mailing (started 2026-12-11; waiting on the operator)

Built, not committed:
- `scripts/campaign-rehearsal.sh` (9.1): `check`, `create <email>`, `serve`,
  `addresses <campaign-id> <email>`, `checklist`, `drop`. Its database is
  `mailengine_chatbox_rehearsal`, from `template0`. `check` refuses a printer key
  that is not a test key. Only `check` has been run.
- `jobs/rehearsal_check.py`: the address check for the rehearsal, every address
  passing with its own delivery point. It refuses any database whose name does not
  end in `_rehearsal`.
- Suite: 1431 passed. `make e2e-mail` (the parked mail journey, against the printer's
  test environment) was run and is green: 1 passed.

`campaign-rehearsal.sh check` on 2026-12-11: everything is set except `SMTP_HOST`,
`SMTP_USER`, `SMTP_PASS`, and `LANDING_DOMAIN`, which is still `pages.example`.

**9.0 is decided (operator, 2026-12-11; `decisions.md`):** direct mail is un-parked
and `make e2e-mail` is back in the gate; the real campaign runs from its own checkout;
it is use case 3 (page and phone). Who runs the nightly there is not decided: by hand
until it is.

**The campaign checkout exists:** `marketing/mail-engine-campaign/`, a clone of
`dm-chatbox` at `e24344c`, origin set to GitHub. Its `.env` is a copy of this one
with the database `mailengine_campaign`, ports 8011 and 8012, and campaigns folder
`marketing/campaigns/`. **Its printer keys are still the test keys.** The database was
created from `template0`, migrated through `0019`, and holds one contact: the
operator's seed address. No user is allowed yet, no refusal is carried in. The test
guard refuses to run there.

**Stage 9 cannot go further without the operator:**
- **A real domain and host** for the landing pages and for the private application,
  with a wildcard address record and certificate; then `LANDING_DOMAIN` and
  `PRIVATE_HOST`. **`SMTP_*`**, for sign-in links and leads.
- **9.1, the rehearsal:** `scripts/campaign-rehearsal.sh`, run by the operator, once
  the two items above are set here.
- **9.2, the gate, on the day:** `make test`, `make e2e`, `make e2e-mail`,
  `make guide-check` here; `git pull` and `make migrate` in the campaign checkout;
  refusals carried in there (4.11:
  `python -m jobs.campaign_cli refusals carry --from mailengine_prod`).
- **9.3:** the privacy wording for a page that collects a name and number; the live
  printer key in the campaign checkout's `.env`; `users_cli add`; then the address
  check and the mailing, each the operator's own paid act.

**Committed and pushed:** `ec8a60f` (2026-12-11). The campaign checkout is still at
`e24344c` and needs a `git pull` before it is used.

**The domain (2026-12-11): the operator named `agenticbun.com`. Nothing is set.**
- A lookup that day returned NXDOMAIN from the `.com` registry: the name is not
  registered, not yet delegated, or spelled differently. `LANDING_DOMAIN` is still
  `pages.example` in both checkouts, and `decisions.md` does not name the domain.
- When it resolves: `LANDING_DOMAIN=agenticbun.com`, so a page is
  `https://<page-name>.agenticbun.com/<code>`; a wildcard record and certificate to
  the public application (port 8012 in the campaign checkout); one name for the
  private application (`app.agenticbun.com` suggested, not decided) as `PRIVATE_HOST`
  there, routed ahead of the wildcard. `PRIVATE_HOST` here stays `127.0.0.1`.
- **A gap found: no page name is reserved.** `claim_page_name` accepts `app` or
  `www`, which would clash with the private host's name. Wants a reserved-names
  check, test first, before the real campaign. Not built.

**To review on 2026-12-13 (open questions for the operator):**
1. Is `agenticbun.com` the exact spelling, and is it registered?
2. The private application's host name.
3. Who runs the nightly in the campaign checkout (unanswered on 2026-12-11).
4. The reserved page names: build it?
5. `tests/guard.py` still allows `mailengine_dev`: remove it from the list?
6. From the real first day (stage 8): the guide misnames the address-check buttons,
   and it loaded a card without the spoken review when told "get it ready".

**Outside the build, 2026-12-12 (a Claude Code health check):**
- `marketing/CLAUDE.md` was trimmed: the commands block is one line pointing at
  `make help`, the directory tree is gone, and the integration-tier rules moved to
  `tests/integration/CLAUDE.md` (new, untracked, not committed). The original is
  beside it as `marketing/CLAUDE.md.before-doctor-2026-12-12`; `marketing/` is not a
  git repository.
- `.claude/settings.local.json` here lost a stale `enabledMcpjsonServers` key.

**The design review, 2026-12-12 (documents only; no code, database or branch changed):**
- The operator reviewed the whole design. The decisions are in `decisions.md` under
  that date; `PRD.md` is rewritten; the five flow documents, `use-cases.md`,
  `database-plan.md` and `dress-rehearsal.md` are revised; the added work and its order are in
  `implementation-plan.md` §10.
- The largest changes: the product is a marketing agent sold as a service; **nothing
  is shared between customers** (one database, every row carrying its customer); one
  tool, with the old data not migrated and only the do-not-contact requests carried
  over; contacts are kept and come round again in slices; a card that cannot be traced
  is advice, not a refusal; comparisons, tracked numbers and video are out of the
  first version.
- **The plan, same day:** `implementation-plan.md` §10 is stages 12 to 18 with
  sub-steps, tiers, tests and draft SQL, and §1 to §9 are brought into line. Build
  order: 12 customers kept apart (migration 0020) → 13 seven fixes → 14 the log, the
  guide's cost, the approved audience (0021 to 0023) → 15 the six rules, the offer
  code as advice, the owner's do-not-mail button, slices kept (0024) → **9.3 the real
  mailing** → 10 the reports (0025) and 16 the emails, the brief, neutral turns (0026)
  → 11 with 17 the next slice, the rest, the refresh → 18 the calling program
  retired and the old data removed (0027).
- **Compared with the design by an independent reader,** about forty disagreements,
  all settled; the judgment calls are listed at the end of the 2026-12-12 entry in
  `decisions.md` for the operator to overturn.
- **Read in the databases (read-only):** `mailengine_campaign` holds one seed contact
  and nothing else; `mailengine_chatbox_dev` holds leftovers from stages 1 to 8 (177
  contacts, 4 businesses) that cannot be given to one business, so the plan assumes it
  is dropped and made again, on the operator's word (12.0).
- **Not edited on purpose:** `card-design-rules.md` and `page-design-rules.md`. The
  designer and page builder read them at run time; they change with step 15.2.
- **Next act: stage 12,** which is 🔴: its plan with exact SQL (a draft is in 12.2) is
  shown to the operator before 12.2 is started. The open questions are in §10.2.
- Of the six questions listed above for 2026-12-13, the review settled number 4 (the
  reserved page names: build it, step 13.2). The other five are still open.
- Nothing destructive was done. The old databases and `contact-engine` stay until
  after the first real mailing (stage 18).

### Stage 12: each customer's data kept apart (2026-12-14)

- **12.0, on the operator's word:** `mailengine_chatbox_dev`, `mailengine_test` and
  `mailengine_campaign` were dropped and made again from `template0`. The first and
  last were dumped first (`~/db-backups/*-2026-12-14_before-stage12.dump`).
  `mailengine_test` had held `contact-engine`'s migrations 0014 to 0022 beside this
  branch's, with 14 tables this branch has no migration for; it now has this branch's
  shape only. Running `contact-engine`'s suite would add them again.
  `mailengine_campaign` no longer holds the seed: it is added for the first business
  once that business exists.
- **Migration 0020** (`business_id`, optional, on `contacts`, `intake_overture`,
  `list_fetches`, `suppression_tombstones`; a phone, a seed key, a directory record, a
  card's name and a mailing's name unique within their business or campaign). The SQL
  is the plan's draft, unchanged. Applied to all three databases; each is at
  `0020.business-isolation` and holds no contact.
- **`domain/ownership.py`** names every table once. `tests/unit/test_ownership.py`
  fails for a table that is not classified.
- **The load path:** `load_list(csv_path, source, business_id=None)`. With a business,
  the rows already held, the contact found by phone, the tombstones consulted and
  what is created are that business's. A source whose table has no business column
  (the two licence tables) is refused for a business, `source_not_for_business`.
  `build_list` passes the campaign's business, looks for its members within it, and
  refuses another business's fetch, `not_your_fetch`.
- **Do not contact:** `suppress` writes the tombstone with the contact's business.
  `carry_refusals(rows, business_id=None)` matches and marks within it. `refusals
  carry` now requires `--business`.
- **The audience:** always inside one business. Preview, approval and print pass
  their mailing's business (none for a mailing with no campaign). A call with no
  mailing in hand (the list report, the address check, planning a cycle) takes the
  business from the list the rule names. Only that business's seeds are added.
  `ensure_seed_contacts(seeds, business_id=None)`; `make seed-contacts BUSINESS=<id>`.
- **Fetches:** found again only for the same business; files go under the business's
  folder in `DIRECTORY_ROOT`.
- **Tests:** `test_isolation_schema.py`, `test_isolation_load.py`,
  `test_isolation_refusals.py`, `test_isolation_audience.py`, `test_isolation.py`
  (two businesses with the same plumbers; every owned table holds rows of both and
  every path from a row to a business agrees; each verb and sign-off route asked with
  the other's ids refuses). Suite: 1514 passed. `make e2e`: 4 passed. ruff and pyright
  clean. `make e2e-mail`, `make integration` and `make guide-check` were not run.

**Found before the migration was written, and not in the plan's draft:** the seed
upsert named a rule 0020 replaces, so its fix ships with the migration; `load_list`
deduped on list key across the whole table, which would have loaded nothing for a
second business; `build_list` found members by list key alone, which would have put
one business's contacts on another's list.

**Calls beyond the plan in stage 12:** the refusal for an older source loaded for a
business; `--business` required on `refusals carry`; the business taken from the
rule's list when no mailing is in hand; the schema and fetch cases in new files, not
added to the frozen `test_chatbox_schema.py` and `test_lists.py`.

**Frozen tests changed in stage 12, each shown to the operator first.** Setup only,
except the two marked: `tests/landing_helpers.py` and `tests/cycle_helpers.py` (the
contacts and the seed belong to the campaign's business); `test_public_pages.py`
(another business mails its own contacts); `test_cards.py`; `test_cycle.py`;
`test_lists.py` (the held contact and two carried refusals belong to the business;
**the set-aside file is one folder further down**); `test_landing.py` and
`test_audience_never_mails_a_refusal.py` (the audience is resolved for the
business; the counts are unchanged); `test_chatbox_schema.py` (**`intake_overture`
has `business_id`**); the campaign journey (the owner's seed is added once the
business exists).

**What this means on the first real day:** the owner's own address can be seeded
only after the business exists: `make seed-contacts BUSINESS=<id> DB=…` after the
first conversation, and before a mailing is approved.

**Run for real (12.8), on the operator's word,** in `mailengine_chatbox_dev`:
plumbers within three miles of Burbank, fetched from the real directory for two
made-up businesses ("Made Up Rooter (12.8 trial)", "Made Up Electric (12.8 trial)").
Each: 74 found, 8 set aside (3 duplicates, 3 no address, 1 closed, 1 no phone), 66
ready, the figures of the stage 4 run. Two fetches and two files, each under its own
business's folder; 66 contacts for each, the same 66 phones, no id in common, none
with no business; no intake row or list member outside its business. One contact of
the first business was marked do not mail: the first list went to 65 ready with one
"do not mail", the second stayed at 66, and the one tombstone is the first
business's. No address was checked. The two trial businesses and their 132 contacts
are left in that database.

The campaign checkout (`mail-engine-campaign/`) is still at `e24344c`; its database
is at 0020, so it needs a `git pull` before it is used.

### Stage 13: seven fixes (2026-12-14)

- **13.1 A model failure is said.** A refusal, a cut-off reply, a bad tool input and a
  provider error (now `ModelUnreachable` at the seam, so no vendor name passes it)
  each end the turn normally with a stored guide message in plain words. The owner's
  message and what the guide had already said are kept. A failed close of the idle
  sitting keeps that sitting open: the message is stored in it, the failure is said,
  and the state file is written at the next close.
- **13.2** `claim_page_name` refuses `app`, `www`, `api`, `admin`, `mail` and the
  first label of `PRIVATE_HOST` (`reserved_page_name`). The public application
  answers only to `<page-name>.<LANDING_DOMAIN>`; anything else is not found.
- **13.3** `close_sitting` takes the campaign's lock; during a turn it is refused,
  `busy`.
- **13.4** A business's name is trimmed; a blank one is refused (`bad_name`), one
  another business holds is refused (`name_taken`), and a changed one is refused once
  any mailing of the business is approved (`frozen_by_mailing`).
- **13.5** `set_response_mode` refuses a different way of answering once a mailing of
  that campaign is approved (`frozen_by_mailing`).
- **13.6** The step is decided from the mailings once there is one (any being sent or
  sent is "Mailed"), and otherwise from what is made. The card and the page are read
  from the campaign's folder (`service.cards.campaign_progress`), so "The page" is
  now a step the strip can be on. The guide's `get_campaign` still reports what is
  loaded.
- **13.7** The reply's `end` event carries `step` and `steps`;
  `GET /campaigns/{id}/step` answers the same; `chat.js` marks the strip again after
  every reply and after every load of the sign-off or address-check frame.
- **Tests:** 51 new cases in the existing suites; no existing frozen case changed.
  Suite: 1565 passed. `make e2e`: 4 passed. ruff and pyright clean.

**Not done in stage 13:** the browser's side of 13.7 has not been seen in a browser
(the plan leaves it to the rehearsal, 14.5). "Done for today" pressed while the model
is down still answers with an error page. The step route is not refused for another
business's campaign: nothing ties a signed-in user to a business until phase 3.

**Stage 13, after its check (2026-12-14, with stage 14):** the independent check
found three gaps in 13.1, each fixed with a failing test first. A model failure
inside a tool that calls the model itself (the designer, the page builder) ended the
reply with no message; it is now said, the tool's result is stored as failed, and
the row in the log says `model_failed`. "Done for today" with the model down now
returns to the page with the sitting open. The seam wraps every error of the
provider's library and a connection dropped mid-reply; the four failures share one
base, `ModelFailure`. Two of the three "not done" lines above no longer hold: only
the browser's side of 13.7 and the step route's ownership remain.

### Stage 14: the record, and what is approved is what prints (2026-12-14; 14.5 not run)

- **Migrations 0021, 0022, 0023,** the plan's drafts unchanged, applied to
  `mailengine_test`, `mailengine_chatbox_dev` and `mailengine_campaign`; each is at
  `0023.approved-audience`.
- **14.1 The log.** `campaign_log`; the database refuses an update or a delete.
  `log_action` in `service/campaigns.py` is the one writer. `run_tool` writes a row
  for every tool the guide runs (name, inputs, refused and why); `exclude_phones` is
  written as a count, because a number in the log could never be removed. The owner's
  rows carry the signed-in address: `mailing_approved` (fingerprint, count, price,
  total), `address_check_approved`, `address_check_declined`. `fit_warning_passed`
  and `loaded_over_advice` are written by `record_fit_check` and `load_card`. The
  guide has one read-only tool, `read_log` (26 tools now). The log records actions,
  not what the owner typed.
- **14.2 What the guide costs.** Each guide message stores its four token counts and
  the model's name (the model seam has a `name`). The designer's and the page
  builder's tokens are added to the reply that called them. `campaign_cost` totals
  tokens by model; `python -m jobs.campaign_cli campaign cost <id>` and entry 12 of
  `make console` show it. No price of a token is stored or applied.
- **14.3 The approved audience is kept.** Approving a mailing of a campaign stores
  exactly the previewed contacts in `wave_audience`, in the approval's transaction,
  and the price for each card on the wave. The fingerprint includes the price, so a
  changed price makes a preview stale. A cancel removes the stored audience. A wave
  with no campaign keeps no audience (the price is stored on every approval).
- **14.4 Print sends only who was approved.** For a mailing with a kept audience,
  `execute_wave` sends the approved contacts who may still be mailed (not do not
  mail, not address-undeliverable, not suppressed, no undeliverable verdict), plus
  the business's own addresses read at print. A contact added since is not sent; one
  who only left the rule is still sent; the 10% rule does not apply. The report says
  how many left and why, and how many of the business's addresses were added. A wave
  with no kept audience keeps the old rule.
- **Tests:** `test_campaign_log.py`, `test_guide_cost.py`,
  `test_approved_audience.py` (the standing invariant: a contact who may not be
  mailed is never sent, marked before the approval, after it, or during the drop).
  Suite: 1627 passed. `make e2e`: 4 passed. ruff and pyright clean.

**What follows from 14.3:** a contact in an approved mailing's kept audience cannot
be deleted until that row is, as with its pieces, events and leads. A seed added
after an approval is sent, so a mailing can print one card more than was priced; the
report shows it (`seeds_added`).

**Frozen tests changed in stage 14, each shown to the operator first:**
`test_guide_tools.py` (`read_log` in the two registry lists, 25 tools to 26) and
`test_landing.py` (`wave_audience` cleared before a contact is deleted).

**Not done: 14.5, the rehearsal.** It is run by hand in a browser, and
`scripts/campaign-rehearsal.sh check` refuses today: `SMTP_HOST`, `SMTP_USER` and
`SMTP_PASS` are missing and `LANDING_DOMAIN` is not a real domain.

**Owed by the operator:**
- **`mailengine_dev` after its rebuild** (see the incident above): reload DNC and
  partners there if contact-engine work needs them. `tests/guard.py` still allows a
  test run against `mailengine_dev`.
- **Before this branch runs anywhere real:** set `PRIVATE_HOST`, and allow yourself
  with `python -m jobs.users_cli add <address>`.
- **Refusals from production** (4.11): run
  `python -m jobs.campaign_cli refusals carry --from mailengine_prod --dry-run` against
  the chatbox database, then without `--dry-run`, before a real list is mailed.
- **A domain and a host for the landing pages** (`LANDING_DOMAIN` is still
  `pages.example`), with a wildcard address record and certificate, and the public
  application served there. Then the rest of 5.7.
- **`SMTP_*`**, so a lead reaches the owner.
- The true card price, and where the real campaign runs.

**Stage 14, five fixes from its independent check (2026-12-14, with stage 15):**
- A mailing of a campaign approved through the older routes went round the kept
  audience. `approve_standalone_wave` is what those routes call now; `approve_wave`
  is called only with the campaign's approval.
- `mailing_approved` is logged inside the approval's transaction (`on_approved`), so
  an approval and its row cannot part.
- `cancel_wave` and `execute_wave` lock the wave's row; a print of a campaign's wave
  with no kept audience is refused (`no_approved_audience`).
- A tool that crashes still leaves its row in the log (`crashed`).
- The tokens of the call that closes a sitting are added to it.

### Stage 15: the six step rules, slices, and do-not-mail by the owner (2026-12-14, not committed)

- **Migration 0024** (`list_members.slice`, a positive integer or empty, and its
  index), applied to `mailengine_test`, `mailengine_chatbox_dev` and
  `mailengine_campaign`; each is at `0024.list-slices`.
- **15.1 Six rules the code enforces** (`service/step_rules.py`, `service/lists.py`,
  `service/cards.py`, `service/campaigns.py`). Each refuses with a code the guide is
  told how to answer.
  1. No card is designed or loaded before the fit check has a worth
     (`no_fit_check`).
  2. No list is fetched before its preview was shown with exactly these criteria and
     a monthly amount is recorded (`list_not_agreed`). The preview pane shows the
     count, ten samples, the source, its release and its terms, and logs
     `list_preview_shown`; the fetch logs `list_fetch_agreed`.
  3. Approval cannot be asked before both sides of the loaded card were shown
     (`proof_not_shown`; `card_shown` rows carry a checksum of the side).
  4. Approval cannot be asked while the address check is undecided
     (`check_not_decided`): declined, or a finished check job, or nothing unchecked.
  5. Approval cannot be asked with no way to answer chosen (`no_response_mode`).
  6. A mailing is not approved for a business with no address of its own
     (`no_seed`). This one is in `approve_mailing`, so it holds for any caller.
  Rules 3 to 5 gate the guide's ask, as the plan's table says; a signed-in person who
  opens the approval pane directly is held by readiness and rule 6 only. "Shown"
  means the pane's route was served.
- **15.2 The offer code is advice.** A phone card that names no offer code loads,
  with advice that its calls cannot be told apart; a named code that the card does
  not print is still refused. A page card whose back does not print its code is
  still refused. A missing QR block stays advice (operator, 2026-12-14: "keep the QR
  as advice"), though the plan's 15.2 line says refused.
- **15.3 Slices.** `plan_cycle` deletes nobody. It numbers the ready members of the
  list in slices of the monthly amount and writes rules `{"list", "slice": 1}`; the
  audience grammar has a `slice` key, which needs its list (`bad_slice`). The amount
  comes from `record_monthly_amount` (a new tool) unless a size is given
  (`no_monthly_amount`). `ListReport.trimmed` is now `waiting`: ready members not in
  slice 1, counted apart from `ready`. No list in either database was ever trimmed.
- **15.4 Do not mail, by the owner.** `request_do_not_mail(search)` (a new ASK tool)
  finds one business by exact phone or by name, within the owner's own contacts and
  never their own addresses, and shows a pane with one button, "Never mail this
  business again". The button calls the existing `suppress` through
  `record_do_not_mail` and logs `do_not_mail_recorded`. The searched text is not
  kept in the log; wildcards are escaped and an empty search is refused. 28 tools.
- **15.5 The guide's instructions** name the three buttons as they read, say the
  review before a card is loaded, and answer each refusal code.
  `scripts/campaign-rehearsal.sh` has an `own-address` step and no longer adds the
  address in `create`.
- **Tests:** new `test_slices.py`, `test_step_rules.py`, `test_offer_code_advice.py`,
  `test_web_do_not_mail.py`, and `tests/model/test_guide_slips_live.py`. `make test`:
  1716 passed. `make e2e`: 5 passed (a fourth campaign journey: a phone card with no
  offer code). `make lint` clean. `make guide-check`, run once: 6 of 6.

**Frozen tests changed in stage 15, each shown to the operator first:**
`tests/cycle_helpers.py` (`own_address`; `worth=False` clears the worth after the
load), `test_cycle.py`, `test_lists.py`, `test_cards.py`, `test_web_approval.py`,
`test_web_auth.py`, `test_web_chat.py`, `test_isolation.py`,
`test_isolation_refusals.py`, `test_landing.py`, `test_campaign_log.py`,
`test_approved_audience.py`, `test_audience_never_mails_a_refusal.py` (the `slice`
key under the never-mails-a-refusal rule, 79 rules), `test_guide_tools.py` and
`tests/e2e/test_campaign_journey.py`.

**Known and left:**
- Rule 2 lives in the guide's tool, not in `fetch_and_build`; `list_fetch_agreed` is
  logged before the fetch starts; the release is shown but not compared.
- `scripts/make-test-pieces.py` approves a campaign's wave with `approve_wave`
  directly, so it skips rule 6. It is an older tool for dev only.
- "This mailing cannot be measured" is said as advice only; the readout that would
  show it is stage 10's.
- The two new panes have not been seen in a browser; the journeys fetch them.

**Not run:** `make e2e-mail`, `make integration`, and 14.5 (the rehearsal; still
waiting on `SMTP_*` and a real `LANDING_DOMAIN`).

**Next:** 14.5 once those are set, then stage 16.

## Found: freshness measured the check, not the list (fixed — `d440dae`, `prod-2026-09-13`)

16 CFR 310.4(b)(3)(iv) (verified via Cornell LII; eCFR blocks automated fetches):
a registry version "obtained from the Commission no more than thirty-one (31) days
prior to the date any call is made". The scrub judged each code against its newest
accepted snapshot of ANY age and stamped `dnc_checked_at = now()`; assign, export
and `dnc_version_alert` all read that stamp. A code whose uploads stopped would
keep exporting on an ever-older list, and nothing fired — already true for any
partner-covered code under Architecture B, and about to be true for NMC's own
codes once the upload left `daily-run.sh`. Not live: no rep covers a code, and
every prod list was ≤3 days old.

- Gate (`service/assignment.py`, assign + export): `dnc_fresh` also requires the
  verdict's snapshot (`contacts.dnc_snapshot_id → version_date`) ≤31 days old on
  the UTC date. Contacts with no linked snapshot keep the check-age rule.
- Alert: a code's age is the older of its newest check and its newest ACCEPTED
  snapshot.
- Tests: new frozen gate `tests/acceptance/test_dnc_list_age.py` (reproduction
  through the real pull → scrub → assign; the 31/32-day wall under UTC+14 and
  UTC-11 sessions; the alert); the export invariant amended (operator-approved)
  with a stale-list member and the list-age clause. RED 7 → GREEN; four manual
  mutants each caught, files restored byte-identical.
- Prod, read-only before and after the release: all 24,212 subscribed-code
  contacts link a snapshot; dialable **12,641** under both rules; the new alert
  → 0 hits.

## daily-run.sh consumes the inbox (`6579cc0`, `prod-2026-09-13.2`)

Operator: "daily-run.sh should assume that the daily DNC data has been uploaded
to the CloudFlare." The run is pull → scrub → nightly (1/3–3/3); the uploader step
and its ini/client prerequisite are gone; `--help` gives NMC's upload command and
a two-line cron (upload 7:10, run 7:40); console menu 7 follows. Frozen gate
`tests/acceptance/test_daily_run_steps.py` runs the real script with recording
stubs for `uv`/`python3`.

**The daily routine is two commands** (production checkout, after ~7 AM PT):
`python3 clients/dnc_uploader.py --config ~/dnc-uploader-nmc/dnc-uploader.ini`,
then `./scripts/daily-run.sh` (menu 7). A day without the upload is safe: a code
drains only once its list passes 31 days, and the alert fires past 24.

## The universal client's first real upload (2026-09-13, on `prod-2026-09-13`)

- No daily run on 2026-09-12 — no 9-12 files anywhere.
- Uploader 12:35 PT: `downloaded 5, sent 5`, exit 0 (the FTC serves files on a
  Sunday).
- `daily-run.sh` 12:37 (still the 4-step version): its uploader step got the
  portal's once-per-day notes and exited 0; pull `accepted=5 rejected=0
  skipped=10`; scrub `checked=0`; nightly complete — 0 events ingested, 0 nudges,
  no digest; John's report not due (last sent 09-11).
- Verified read-only: client copy = landed file = ledger sha256 for all five;
  line growth +87…+146 per code since 09-11; all credited to the house row.
- Still unproven for a rep: the Windows `.exe`, and an upload under a rep's own
  token (only the house row has ever uploaded).

## Decided (operator, this session — in their words)

- **Reps keep uploading:** "Keep reps uploading. We'll have to convert it to
  service so it can run on the background once it is working. Later project."
  Declined: NMC holding the only SAN; NMC running the uploader with reps' FTC
  credentials. (`decisions.md` 2026-09-13.)
- **Rep territory:** "Rep will work with our data which means they will
  represent California. They can accept the area code that we have, or they can
  venture into new area code if they are willing to purchase the DNC."
- **Who pays:** "Sales partner will pay. And we may or may not reimburse them.
  Depends on our deal with them." Counsel Q4 (does that satisfy §310.8 for NMC as
  seller) stays open; the memo's Q4 is rewritten for it.
- **The split:** `daily-run.sh` assumes the upload has happened (above).

## The queue

- **Daily from 2026-09-14:** upload, then `daily-run.sh`. Scrub rechecks come due
  ~2026-10-01.
- **Windows `.exe`:** build (runbook Part B), then run it with NMC's ini one
  morning BEFORE `daily-run.sh` — tests the exact artifact a rep receives.
- **Before the uploader becomes a background service:** the client drops portal
  replies starting "invalid" without a word (`clients/dnc_uploader.py:166`); if
  the portal ever sends one, an unattended run reports "downloaded 0" and exits 0.
  Reply shape unverified. A rep's cadence floor is ~every 10 days (31 − 21).
- **Counsel Q4** — the memo's Q4 rewritten for partner-bought codes.
- **Runbook:** the owed pass over its stale parts (status, the token hazards,
  A1/A3/A4, Part C, the "DNS" prerequisite).
- Carried: cron after the manual week; offsite backup; retention sweep; John's
  fresh export. The unexplained `make test` failure of 2026-09-10 did not recur
  in 8 runs today, every result as predicted.

---

# Previous — 2026-09-11: day 1 of the manual daily run ✅; one universal uploader released (`prod-2026-09-11`)

**The daily run worked end to end on its first day, and the uploader became one
program for everyone.** Suite **615 offline green**, `make e2e` green,
`STRICT=1 make integration` 2/2, ruff + pyright clean (gate output now logged in
full). Commits `e91897b` (docs) · `1af406a` (universal uploader) on `main`,
**pushed**; the production checkout is at `1af406a`, tagged `prod-2026-09-11`.

## Day 1 of the manual daily run (2026-09-11, 10:11–10:12 PT, exit 0)

- **Uploader:** downloaded and sent all five `2026-9-11` files.
- **Pull:** 5 accepted — each code's file grew 28–83 lines over 2026-09-10 — and
  yesterday's 5 skipped as already recorded; landed files match the client's
  copies.
- **Scrub:** `checked=0`, no skips — nothing is due until the 21-day recheck
  (~2026-10-01); each code now resolves to the 2026-09-11 snapshot.
- **Nightly:** John's first-ever partner report sent at 10:12:54 (stamped only
  after a successful send) with the registry exclusion list; Young-partner due but
  empty, so nothing sent. The founder digest carried one nudge —
  `batch_checkpoint`: John's 2026-08-07 batch is past day 30 with no observable
  activity. **Inbox delivery of both is unconfirmed** — the operator to check.

## One universal uploader (`1af406a`, operator: "yes, go with it")

The operator asked why credentials seemed to be needed to build the `.exe` — they
never were; the FTC login was already read from `dnc-uploader.ini`. What was
compiled in was NMC's upload token, one build per rep: a Windows build per rep and
per rotation, for no security (a PyInstaller binary unpacks in seconds). Now:

- **`clients/dnc_uploader.py`** reads `[ftc]` (the owner's FTC login) and `[nmc]`
  (`token`, optional `url`) from the ini; the Worker URL is a constant. One `.exe`
  for everyone; rebuilt only when the client changes.
- **`partners_cli issue-token NAME --ini FILE`** writes a rep's ini (0600, token
  filled, `[ftc]` blank) — refused before anything is minted if the file exists or
  with `--no-push`, and written only after the Worker has the token.
- **`daily-run.sh`** runs the repo's client directly with
  `~/dnc-uploader-nmc/dnc-uploader.ini`, which now holds `[ftc]` + `[nmc]` (the
  existing house token moved in at release — verified against prod's house hash;
  no new token issued). The old per-rep prepared file is deleted.
- **Retired:** `scripts/build_client.py`, `tests/unit/test_build_client.py`,
  `make client`. New tests: 3 in `test_dnc_uploader.py`,
  `tests/acceptance/test_partner_token_ini.py` (2).

**Release `prod-2026-09-11`:** backup `mailengine_prod-2026-09-11_1246.dump`,
fast-forward (no migration), tag. The production checkout's local prod-only
`current-state.md` (the 2026-08-16 record) blocked the fast-forward and was saved
first — `marketing/mail-engine-production-current-state-2026-08-16.md` (identical)
plus `stash@{0}` in that checkout; the July copy and its stash are untouched.

## Learned: the FTC portal hides a file for the rest of the day once fetched

The live check after the release predicted "already had 5" and got "already had
0": after a same-day download, `GetURLS` returns notes ("File was already
downloaded Today. Only one download allowed per day per file") instead of URLs. So
a second uploader run the same day exits 0 with nothing to do. **This corrects a
claim made this session** that a second run would stop `daily-run.sh` at step 1 —
it does not, so the operator's Windows `.exe` can be NMC's daily uploader as long
as it runs before `daily-run.sh`. It also means the live check proved the login
and the moved ini, **not the Worker upload**: the 2026-09-12 run is the new
client's first real upload — check its step 1.

## Decided (operator, this session — in their words)

- **No daily re-scrub of assigned contacts:** "No. I don't want to complicate.
  leave it."
- **One universal `.exe`:** "yes, go with it."

## The queue

- **Daily run, 2026-09-12 onward** (`./scripts/daily-run.sh` or menu 7, after ~7 AM
  PT) — watch step 1, the repo client's first real upload.
- **Windows `.exe`:** build once (runbook Part B); the operator runs it with a copy
  of NMC's ini. John's ini (`issue-token John --ini …`) waits on his own SAN.
- **Runbook:** Part B rewritten for the universal build; the rest of the file
  (status, the two token hazards, A1's test list, A3, A4 step 5, Part C C1–C4 and
  C9, the "DNS" prerequisite) still describes the retired per-rep build — proposal
  owed.
- Carried: cron after the manual week; `decisions.md` Architecture B entry; counsel
  Q4; offsite backup; retention sweep; John's fresh export (not confirmed); watch
  for the unexplained `make test` failure of 2026-09-10.

---

# Previous — 2026-09-10 (later session): Architecture B is LIVE IN PRODUCTION — first real upload → pull → scrub done and oracle-verified; six releases; the manual daily run starts 2026-09-11

**Everything the earlier session built is now running in production, and the
first real pass through it is verified against an independent oracle.** Phase 5d
deployed the Worker; migration `0013` reached prod; NMC ran its own five FTC files
through the partner pipeline (the house row as uploader), and the scrub's 24,212
verdicts match a separate zip parse of the client's own bytes exactly. Running it
for real found two more defects the suites could not see — both fixed test-first
and released the same day. Suite **615 offline green**, `make e2e` green,
`STRICT=1 make integration` 2/2, ruff + pyright clean. Commits `1ff9a2f` →
`b8b4378` on `main`, **all pushed**; the production checkout is at `b8b4378`.

## What is live

- **The upload Worker** — `https://dnc-upload.nevermisscall.workers.dev`, on the
  NMC Cloudflare account (young@nevermisscall.com — not the operator's other
  identities; `account_id` is pinned in `wrangler.toml` so a deploy cannot land
  elsewhere). R2 bucket `nmc-dnc-snapshots` (private: no r2.dev URL, no API
  tokens), KV namespace `TOKENS`, `ADMIN_TOKEN` secret == prod's
  `SNAPSHOT_INBOX_TOKEN`. Fail-closed verified live: every route answers 401
  without a valid token. DNS stays at GoDaddy, so the Worker uses the account's
  `workers.dev` subdomain (`nevermisscall`); that URL is baked into every rep's
  client, so treat it as permanent.
- **Migration `0013` in prod** (applied 2026-09-10 23:20 UTC). The five
  subscriptions backfilled to the house SAN; counts unchanged across it.
- **`.env` split, on purpose:** prod carries `SNAPSHOT_INBOX_URL`/`_TOKEN`; dev's
  are BLANK. Pointing dev at the prod Worker would publish dev token hashes into
  prod KV and ledger prod uploads into `mailengine_dev` — and it breaks
  `test_partner_tokens.py`, because `tests/conftest.py` loads the checkout's
  `.env` into the environment (it did, briefly, this session).
- **NMC's uploader** in `~/dnc-uploader-nmc/` (dir 700; ini + baked client 600),
  kept for the daily run; house token issued 2026-09-10 18:00 PT.
- **`scripts/daily-run.sh`** — uploader → `dnc_pull` → `dnc_refresh --from-ledger`
  → `nightly_cli` (partner reports last), stopping at the first failed step;
  refuses unless `.env` points at `mailengine_prod`. **Console menu 7 runs it.**
  It replaces `scripts/dnc-daily.sh` for production: both spend the same
  once-per-day FTC fetch, so never run both on one day.
- **The partner report names registry removals** as an exclusion list (company +
  number, "still on any sheet you exported before DATE"); a registry listing is
  no longer counted as "opted out". `partner-report-design.md` §1 updated to match.

## The first real run (prod, 2026-09-10)

- **Upload:** the client downloaded and sent all five `2026-9-10` files.
- **Pull:** 3 accepted + 2 re-landed (after the EXDEV fix, below); a re-run
  skipped all five. Recorded sha256 = landed file = the client's own copy, for
  every code.
- **Scrub (`--from-ledger`):** `checked=24212 hits=11571 cleared=0`, 4m23s; a
  re-run checked 0. Every contact points at its own code's snapshot;
  `checks_written` equals each code's contact count; all 24,212 check events use
  the snapshot-keyed external_id.
- **Oracle:** an independent parse of the client's zips agrees per code, **0
  violations**.
- **What changed:** registry hits 11,551 → **11,571** (+20; zero delistings since
  2026-08-07). Per code: 714 2,315 · 760 2,093 · 805 2,250 · 818 2,634 ·
  916 2,279. Dialable **12,641**. Checks are fresh to ~2026-10-11; the 21-day
  recheck comes due ~2026-10-01.
- **One compliance action:** one of John's 200 contacts in 805 was newly listed
  (absent from the 2026-08-05 file, present in 2026-09-10) and the scrub reclaimed
  it at 17:00:41 PT — see that `contact.reclaimed` event; no contact data here.
  John now holds 199. His partner row now has `channel = email` →
  john@nevermisscall.com (it had none, so no report could reach him). **The
  operator emailed John directly the same evening.** His last export is
  2026-08-07, older than today's scrub.

## Defects found by running it for real

1. **Cloudflare error 1010.** The edge refuses Python's default
   `User-Agent: Python-urllib/3.12` before the Worker runs — measured: same request
   403/1010 as the default, 200 under any named agent. All three Worker-facing
   transports (token registry, snapshot inbox, the rep's uploader) sent the
   default; a rep would have spent the day's FTC fetch and failed every upload.
   Fixed in `10df024` (named agents); `test_worker_user_agent.py` pins the default
   transports, which the injected-transport unit tests never exercised.
2. **EXDEV in `dnc_pull`.** Staging in `/tmp` (tmpfs on this box) then renaming
   into `dnc-lists/` (ext4) cannot cross filesystems — and `record_snapshot` had
   already committed the row, so 714 and 760 were recorded ACCEPTED with no working
   copy, and the job never revisits a recorded object. The scrub would have
   skipped those codes (fail-safe) and their contacts gone stale silently. Fixed in
   `2edee45`: staging under `lists_root`, plus re-landing a missing working copy
   only when its bytes match the recorded sha256. `test_dnc_pull_landing.py`; the
   tests never saw EXDEV because pytest's `tmp_path` is on the same tmpfs, so it
   was verified separately against the real ext4 disk.
3. **Operator-side config:** two prod `.env` lines written as `KEY value` (no `=`)
   aborted `backup.sh` under `set -e` (and would abort `dnc-daily.sh`); the
   operator commented them out. `.env` lines must be `KEY=value` or comments.

**The pattern, again:** the local Worker has no edge in front of it and the test
temp dir shares a filesystem with the destination — each simulation hid exactly
one real behavior. And two process slips of this session, now habits: a `&&`
chained after `| grep` masked a crash (that second pull is what stranded 760), and
one `make test` failure after the menu-7 edits was lost because only `tail -1` was
kept — not reproducible in three runs including the exact parallel combination,
and `.pytest_cache/…/lastfailed` held only stale entries. **Gate output is now
captured to a log in full; exit codes come from the command, never a pipe.**

## Releases (production checkout; each with the gate same-day and a fresh backup)

| Tag | Commit | What |
|---|---|---|
| `prod-2026-09-10` | `1d9bc8a` | migration 0013 + the Architecture B code + runbook + deployed `wrangler.toml` |
| `prod-2026-09-10.2` | `10df024` | named User-Agent (the 1010 fix) |
| `prod-2026-09-10.3` | `2edee45` | `dnc_pull` landing fix |
| `prod-2026-09-10.4` | `f200a88` | `scripts/daily-run.sh` |
| `prod-2026-09-10.5` | `0db1d24` | console menu 7 → `daily-run.sh` |
| `prod-2026-09-10.6` | `b8b4378` | partner report names registry removals |

Six local prod dumps from 2026-09-10 in `~/db-backups/`; the 14-day rotation
removed the August ones. Still **no offsite copy**.

## Decided (operator, this session — in their words)

- **The daily run goes manual for a week, then cron:** "I will run it manually
  for a week. And than cron."
- **Menu 7 runs `daily-run.sh`.**
- **The report names each registry removal:** "We need to give them a list to
  exclude. name the numbers and company."

## The queue

- **From 2026-09-11: the manual daily run** — `./scripts/daily-run.sh` (or menu 7)
  in the production checkout after ~7 AM PT. Its first nightly sends John's first
  report (heartbeat due, plus the exclusion list). Check each step's output.
- **After the manual week: cron** — the line is in `daily-run.sh --help`.
- **John's fresh export** — his 2026-08-07 sheet predates today's scrub.
- **Docs owed, each on the operator's OK:** runbook corrections (the `workers.dev`
  URL rather than DNS, the two fixes above, the exit-code discipline); a
  `decisions.md` entry for Architecture B — that file's latest DNC entry
  (2026-08-01) still reads "partner-held SANs REJECTED".
- **Counsel Q4** (does the partner paying the $82 change NMC's §310.8 posture) —
  unanswered; the retention numbers wait on it too.
- **A Windows build host** for reps' `.exe`; **the retention sweep** (R2 keeps
  every upload — ~18 MB/day per uploader against a 10 GB free tier); **offsite
  backup**.
- **Small:** `~/dnc-uploader-nmc/uploaded/` holds the five 2026-09-10 zips
  (duplicates of R2 and `dnc-lists/`); dev still carries the morning rehearsal's
  extra subscriptions (714/760/805/916) and a token hash on its house row; the
  2026-08-16 section's "two unexplained `P-…` rows in prod" is stale — prod now
  has three partners and neither of those rows.
- Carried: the test-hygiene item below; `nightly.py` still calls the
  single-registry `dnc_refresh` (the ledger scrub runs from `daily-run.sh`);
  `NmcCloseFeed` integration test; backup cron.

---

# Earlier — 2026-09-10 (earlier session): partner-supplied DNC snapshots (Architecture B) — Phases 1-5c BUILT, dev-only; only the 🔴 deploy (5d) remains

**The operator's partner asked for reps to bring their own DNC. The answer was
Architecture B, and everything but the deployment now exists.** Every 🟡 gate
shown → approved → RED → GREEN; two 🔴 gates (the migration, its amendment)
approved explicitly. Suite **604 offline green** (was 538), `make e2e` green,
Worker smoke 12/12, ruff + pyright clean. Commits `bf0017e` · `6032b9b` ·
`81e01ab` · `ede7683` · `0eb03d2` · `2a06ae8` · `6ff91a3` on `main`,
**not pushed**.

## What was decided (operator, this session)

- **Architecture B**: a partner downloads the FTC full list under their OWN SAN
  on their own machine and uploads it; NMC keeps its own SAN and codes, and not
  every partner will supply files — so an area code may be covered by NMC, by a
  partner, by both, or by nobody.
- **A single global DNC verdict per phone**, with provenance recorded — not a
  per-holder verdict table.
- **Partners run a client that POSTs**, authenticated by a per-rep token.
- **Cloudflare Worker + R2 binding**, both directions. Verified against the docs
  before choosing: R2 API tokens have four permission levels, **no write-only
  tier and no prefix scoping**, so the narrowest static token a rep could hold
  would let them read and delete every other rep's uploads. Temporary
  credentials do scope to a prefix but are short-lived and need a server to mint
  them. The Worker holds the binding; nobody else holds credentials.
- **Token map in Cloudflare KV**, pushed from the box through the Worker's admin
  endpoint — the Worker cannot reach Postgres, which is the point.

**Still NOT settled, and it is the one that matters**: 16 CFR §310.8 attaches the
access fee to the SELLER. NMC is the seller whoever holds the SAN, so Architecture
B changes *who does the work*, not the legal posture — what it trades is a weaker
audit trail for the partner paying the $82. That is counsel **Q4**
(`docs/counsel-memo-dnc-b2b.md`), unanswered. Retention numbers below are
placeholders pending the same review.

## What exists

- **Migration `0013`** (DEV-ONLY, prod stays at 0012): `dnc_subscriptions` gains
  `san_holder_id` with the PK becoming `(area_code, san_holder_id)` — NMC's own
  SAN is modelled as the HOUSE partner row, so the default IS the backfill;
  `partners` gains `san_number` + hashed-token columns; `dnc_snapshots` records
  every upload, accepted OR rejected; `contacts.dnc_snapshot_id` is the
  verdict→file link.
- **`service/dnc_snapshots.py`** — `record_snapshot()`. Identity is parsed from
  the FTC's own filename, never accepted from the caller. Six checks: filename
  shape, unseen guid, unseen bytes, freshness vs the file date, the pinned line
  format, and a line-count floor against the prior snapshot for that code. **A
  rejection is RECORDED, never raised** — `transaction()` rolls back on any
  exception, so a verb that threw would destroy the row that is the evidence.
- **`jobs/dnc_pull.py` + `seams/snapshot_inbox.py`** — pull from the Worker,
  judge once (`object_key` is the ledger), land accepted files in
  `dnc-lists/<partner>/<version_date>/`.
- **`jobs/dnc_refresh.py`** — `dnc_refresh(registry)` UNCHANGED (the frozen S-9
  suite passes untouched, which is the proof); `dnc_refresh_all()` resolves a
  snapshot per code, isolates failures per code, and keys the external_id on the
  snapshot.
- **`jobs/partners_cli.py`** — `issue-token` / `revoke-token`.
- **`workers/dnc-upload/`** — the Worker, and `smoke.sh` (12 assertions against
  `wrangler dev --local`). `wrangler.toml` carries `id = "REPLACE_AT_DEPLOY"`.
- **`clients/dnc_uploader.py`** — the rep's program: one file, stdlib only,
  download and upload separately retryable, a CRC failure never sent. Their FTC
  credentials stay in `dnc-uploader.ini` on their machine; the token and Worker
  URL are baked at build time.
- **`scripts/build_client.py` + `make client PARTNER="…"`** — one build per rep:
  issue a token, bake it in, run PyInstaller. Rebuilding ROTATES the token (only
  the hash is stored, so a previous one can never be recovered).
  ⚠️ **PyInstaller does not cross-compile** — the `.exe` must be built on
  Windows or under wine. A logistics item for every onboarding and rotation.

## Defects found, and what found them

Three bugs reached green suites and were caught by running the real thing. Worth
reading as a pattern, not three anecdotes:

1. **`subscribe_area_codes add` was BROKEN by 0013** (`on conflict (area_code)`
   matched no constraint once the holder joined the PK) and `make e2e` was RED —
   one of the three release gates. 578 offline tests said nothing, because that
   CLI had **no offline coverage at all**; only the deselected e2e journey
   touched it.
2. **`_subscription_view`'s SQL had never executed under test.**
   `test_console.py` monkeypatches it. Its first version used
   `string_agg(distinct … order by …)`, which Postgres rejects outright, and the
   contacts join would have repeated each holder thousands of times.
3. **R2's `list()` omits `customMetadata` unless asked**, so every object would
   have returned `partner_id: null` and `dnc_pull` would have died on
   `UUID(None)` the first real run.

Also, before it shipped: `issue-token` printed the token AFTER the edge push, so
a failed push left the row holding a hash nobody had ever seen.

**The pattern: a fake or a mock returns whatever shape you tell it to.** Where a
seam is faked, something has to run the real thing at least once.

**So each layer was run for real once, and each run found something.** The
Worker smoke found (3). The client's real transport against the real Worker
confirmed the whole chain — and surfaced that the Worker emits `…753Z` where the
seam's tests used `+00:00` (3.12 parses both; now confirmed rather than assumed).
A real PyInstaller binary was built and run to see the two messages a rep will
actually meet. ⚠️ While testing that binary the session made a failed login
against the FTC portal using the REAL Organization ID with a wrong password —
careless, the negative test did not need the real id. `scripts/dnc-status.py`
confirmed the account is unharmed (LIVE, five codes, today's files available).

## The queue

- **5d** (🔴) — the only phase left: bucket, KV namespace, `ADMIN_TOKEN`
  (== mail-engine's `SNAPSHOT_INBOX_TOKEN`), DNS, deploy, then fill the two
  `.env` vars. Nothing can push a token or pull a snapshot until this exists,
  and `make client` refuses without `SNAPSHOT_INBOX_URL`.
- **A Windows build host** for the client `.exe` — needed before a rep can be
  onboarded, independent of 5d.
- **Retention sweep** — `checks_written` and `object_deleted_at` are in the
  schema and written; the monthly sweep that uses them is unbuilt. Placeholder
  policy: 4 years for snapshots that backed a verdict, 90 days for those that
  backed none, **rows forever**, and always keep the newest per (code, holder).
- **Prod release of 0013** — the gates are green now, so this is available
  whenever wanted. `jobs/nightly.py` still calls `dnc_refresh(registry)`;
  rewiring it to `--from-ledger` belongs with 5d, since until then there are no
  recorded snapshots to resolve.
- **Test hygiene** (🟢) — `test_subscribe_area_codes.py` and
  `test_dnc_refresh_snapshots.py` create partner rows that survive `clean_db`
  (which deliberately does not truncate `partners`). They pass today; they are
  one assertion away from a false green, which is exactly how
  `test_partner_tokens.py` first failed.
- Carried from before: backup cron one-liner · offsite backup destination ·
  the `NmcCloseFeed` integration test (SQL seam vs HTTP contract, undecided).

---

# Previous — 2026-08-16: the console is the front door — admin login gate, main-site rep registration, subscription management; RELEASED to prod same day

**The session's arc: onboarding partner #2 ("Yandex Kwon") exposed every seam
in the runbook, and each got a feature.** All operator-approved 🟡 gates
(tests shown → approved → RED → GREEN), committed `ec1efb6`, pushed, and
released to prod the same day. Suite **538 offline green**, ruff + pyright
clean.

**The console is behind a main-site admin login (operator decision, recorded
in `decisions.md` 2026-08-16 — read that entry before touching this area):**

- `make console` now prompts email + password (getpass), authenticates via
  `POST /auth/customer/emailpass`, and verifies admin-ness with the server's
  own check (`GET /store/nmc/admin/sales-reps`; 401 bad credentials vs 403
  not-in-ADMIN_EMAILS stay distinct). Failure never renders the menu; the
  JWT lives in memory only. **This is hygiene, not a security boundary** —
  shell access to `.env` bypasses the console entirely; the operator accepted
  that and the Medusa-must-be-up consequence explicitly.
- **`seams/nmc_admin.py` (NEW) is the first WRITE through a published NMC
  seam** — the decisions entry extends the 2026-08-07 mutate/consume split:
  writes are allowed when they go through NMC's own published, authenticated
  admin API, triggered interactively by the operator's credentials. Direct
  SQL into Medusa and unattended writes stay forbidden.
- **Menu 11 registers a main-site sales rep** (`nmc_sales_rep` roster row) —
  Postman is retired for this act. The register step now asks for the rep id
  FIRST and pre-fills name/email from the roster (unknown or inactive ids
  refuse loudly; blank id keeps the manual path). Rejected on the way here:
  removing mail-engine's `partners` table in favor of main-site ids — it is
  the custody spine (owner FK, house row, batches), not a contact-info copy.
- **Menu 9 is now "manage area-code subscriptions"** — view (code, subscribed
  date, total / dialable / available), `add` (prints the SAN-claim reminder),
  `remove` (states the unassignability consequence, requires y/N — the
  declined path is test-pinned to dispatch nothing), `list`. Thin dispatch to
  the existing `subscribe_area_codes` verbs; the walk's subscribe step is
  untouched.
- **Config: `NMC_WEB_URL` + `NMC_PUBLISHABLE_KEY` in `.env`** (set in dev,
  untracked). ⚠️ **The PROD checkout's `.env` does NOT have them** — the prod
  console refuses at the door ("console locked") until the operator adds
  them pointing at the PROD Medusa (`website-4zds.onrender.com` + the prod
  storefront's pk_…) — a red-tier env edit, deliberately left to the operator.
- 18 new tests: `tests/unit/test_nmc_admin.py` (seam mapping, 401-vs-403,
  id-as-string, console gate, prefill) + the subscription-menu pins in
  `test_console.py`. Existing console tests got a login-gate stub fixture;
  one register test's input feed updated to the new prompt order
  (assertions untouched).

**PROD RELEASED same day (the gate, all green):** 538 offline · partner e2e ·
`STRICT=1 make integration` 2/2 covered 0 skipped · migration plan: NONE (no
new migrations; prod ledger stays 0012, `make migrate` confirmed "already
migrated") · fresh backup `…_1656.dump` (17M) pre-release · prod checkout
fast-forwarded `867176f` → `ec1efb6` · tagged **`prod-2026-08-16`**, pushed.
Code-only release; prod DB untouched. The collation warning (2.42/2.43)
surfaced as usual — still harmless, still the operator's call.

**Partner #2 onboarding state (dev): built to the doorstep of assignment.**

- Main-site roster row EXISTS: **rep id 47, "Yandex Kwon", kyoungd@yahoo.com**
  on LOCAL Medusa (created via the admin API — the Postman run that motivated
  the console features).
- **Dev `dnc_subscriptions` had been wiped** (a re-ingest since 2026-08-07) —
  the walk's purchase pause fired for 818 despite real ownership; answered
  truthfully `y`, 818 re-recorded.
- **Menu 7 (daily cycle) ran for real from dev** — sanctioned manual use per
  the cron policy: snapshot **`../dnc-lists/2026-08-16/`** downloaded (all 5
  files; a re-run same day correctly refused with the portal's once-per-day
  NOTEs and still scrubbed), 818 scrubbed: **6,023 checked / 2,630 on
  registry (43.7%) / 3,393 dialable, all available**, stamped
  `registry_version 2026-08-16` — fresh to 2026-09-06. Baseline drift from
  2026-08-05: +2 newly listed.
- **NOT done: the mail-engine partner row, the 200-contact assignment, the
  export.** Next act is menu 3: pick 818 (now owned with inventory), `n` →
  rep id 47 → accept prefills → assign 200 → export.
- **Dev roster carries the two unexplained `P-…` rows** (P-a875a9c0,
  P-22c273ee, 2026-08-06, everything null) — the same shape as the STANDING
  prod finding from 2026-08-07. Left in place, cause still unknown; deactivate
  via `partners_cli set <name> --status inactive` if the picker clutter
  bothers.

**Also noted:** the marketing CLAUDE.md commit-trailer names Opus 5; commits
now ship under Fable 5 (`ec1efb6` used the truthful trailer). Offered fix,
not yet taken. Still operator-owed from before: backup cron one-liner ·
offsite backup destination · `NmcCloseFeed` integration test (pin SQL seam
vs HTTP contract — undecided).

---

# Previous — 2026-08-07 (later session): PROD RELEASED + FIRST REAL PROD SCRUB DONE; test architecture hardened; CI GREEN

**THE FIRST REAL PROD SCRUB (end of day, operator-approved 🔴, no purge):**
pre-scrub backup `…_1408.dump` → `subscribe_area_codes add 714 760 805 818
916` (prod `dnc_subscriptions` was empty — itself blocking every assignment)
→ suppression_report before (all zeros) → **`dnc_refresh --snapshot
../dnc-lists/2026-08-05` on `mailengine_prod`: checked=24,212 hits=11,551
cleared=0 — EXACTLY the dev numbers**, another independent arrival. Per-code
(checked / listed / dialable): 714: 4,819/2,308/**2,511** (47.9%) · 760:
4,513/2,092/**2,421** (46.4%) · 805: 4,271/2,247/**2,024** (52.6%) · 818:
6,023/2,628/**3,395** (43.6%) · 916: 4,586/2,276/**2,310** (49.6%) — total
**12,661 dialable** across the five codes. All 24,212 events stamped
`registry_version 2026-08-05`; fresh until 2026-08-26 (21-day window).
**No contacts deleted**: non-subscribed-code contacts stay in the spine per
the whole-universe decision — the `dnc_unsubscribed`/`dnc_stale` gates make
them structurally unassignable.

**PROD RELEASE EXECUTED (end of day, operator-approved 🔴, first release
through the new gate):** all four gates green same-day (520 offline · partner
e2e · STRICT integration 2/2 · fresh backup `…_1237.dump` taken pre-release),
then `mail-engine-production` fast-forwarded `16576c5` → `867176f` (14
commits), `make migrate` applied **0011+0012 in sequence** — the flagged
cancel-out question resolved exactly as designed: net-zero, `if exists`
guarded, ledger tail now `…0011.sourced-attribution, 0012.drop-sourced-
attribution`, the two columns ABSENT, contacts 100,445 / partners 3 unchanged.
Tagged **`prod-2026-08-07`**, tag pushed. Prod checkout now carries backup.sh,
so the production-checkout cron is INSTALLABLE (operator one-liner). The prod
DB's collation-version warning (2.42 vs 2.43, the known cluster condition)
surfaced during migrate — harmless here; `ALTER DATABASE … REFRESH COLLATION
VERSION` is a separate operator decision. This is the production app for the
sales-partner program.

**⚠️ CORRECTION — the "first prod sync" REPORTED EARLIER ACTUALLY WROTE TO
DEV.** The session's shell cwd silently reset between calls, so the
sender-off nightly sourced the DEV `.env`: the 25 events (9 PostHog + 15
closes from the LOCAL Medusa mirror + 1 nudge) landed in `mailengine_dev`,
not prod. Caught by explicit-URL cross-DB queries after the scrub; **dev has
been cleaned back to canonical** (25 events + 1 watermark deleted, 100,444
contacts intact). Consequences of the mix-up, corrected: the "prod .env
carries the test Lob key" finding was DEV's .env (prod's Lob is commented
out, correct); the partner-roster finding (4 rows, two unexplained `P-…`
from 2026-08-06, `sales_rep_id` NULL everywhere) was verified against PROD
and STANDS. Lesson applied: every shell call now re-`cd`s explicitly;
verification queries name their database.

**The REAL prod sync then ran (sender off, prod-verified): zero events —
truthfully.** Two causes, diagnosed: (1) **prod `.env` points at PostHog
project `384001`, dev at `515952`** — dev's project is the one holding the
real `?r=` capture events (9 in 45d), so prod's pull returns nothing.
Which project is canonical is an OPERATOR question; if 515952, prod `.env`
needs its POSTHOG_* values updated (red-tier env edit) and the sync re-run.
(2) The close correlation ran against the REAL prod Medusa (25 customers,
5 in-window, 3 attributions) and found 0 qualifying closes — plausibly
correct (smoke-test-era customers), verify at Stage E.

**PROD SCRUB EXECUTED AND VERIFIED (the real one, on the real DB):** see
below — subscriptions 5 codes, checked 24,212, hits 11,551, all stamped
`registry_version 2026-08-05` (an earlier "version None" read was a
wrong-key query, since verified).

**PROD WIRING IS NOW FULLY PRODUCTION (operator-approved 🔴 .env edits,
verified live):** connection audit confirmed the two databases were already
right (spine = local `mailengine_prod` by design; `MEDUSA_READONLY_URL` = the
real Render `medusajs_nmc` via `medusa_nmc_ro` — 25 customers / 3
attributions live-checked). The two Stage-D local-era values were flipped:
**`NMC_BOOKING_URL` → `booking-system-d4rk.onrender.com`** with the PROD
`NMC_API_KEY` fetched from booking-system's Render env (old values kept
commented; keyed live GET answered — salesRepId '3', 2 calls, the real prod
demo line) and **`POSTHOG_*` → project `515952`** (384001 retired in place).
The sender-off sync then re-ran against prod and **ingested the 9 real web
events** (4 visit / 4 cta / 1 signup), all orphans as designed (no pieces),
zero stage changes, no nudge (9 < the 20-orphan threshold). The production
app now reads: its own scrubbed spine, the real Medusa closes feed, the real
PostHog capture project, and the real booking-system demo endpoint.

**End state: both repos committed and pushed** (mail-engine `main` through the
tz-fix commit; nvermisscall `young` 847aace with the CLAUDE.md amendment), and
**CI's second run is GREEN.** Its FIRST run went red and earned its keep
immediately: `test_ui_waves_shows_dropped_label_and_executed_at` asserted a
PT-rendered literal — the waves template strftimes whatever zone the psycopg
SESSION hands back (server TimeZone, not process TZ), so the UTC runner
rendered 18:38 against the pinned 11:38. Fixed as an operator-approved
frozen-tier escalation: the test now derives its expected string through the
same connection machinery; verified under PT, TZ=UTC, and TZ=Asia/Tokyo (an
astimezone() variant was tried and REJECTED — process TZ and session TimeZone
diverge locally). This was the TZ=UTC owed item's predicted bug class, caught
by CI on day one. Also: three 2026-08-05/06 leftover files (real-parser
suppression tests, TD register, close-feed addendum) rode ahead in a
carry-forward commit.

Still operator-owed: the backup cron one-liner · offsite backup destination.

**Post-push (same day): direct marketing is VERSION 1.1** (operator decision,
`decisions.md`). `make e2e` now runs the partner journey only (green, ~1.5s,
touches no vendor); the Lob mail funnel moved to **`make e2e-mail`**, PARKED —
it re-enters `e2e` and the release gate at un-park, and the Lob asset-outage
chase is closed as out-of-scope. Release gate reworded accordingly. Also fixed:
`make help` had always hidden `e2e` (its grep pattern lacked digits).

**The sales-partner application is ALREADY LIVE end to end (verified
read-only, same day — no NMC changes):** `/us/sales-partners` serves 200 with
the Apply form (the 307 is Medusa's cache-cookie self-redirect) and is linked
from the home page; the sales-partner code is byte-identical young↔production
(young is ahead by docs only); prod Medusa (`website-4zds.onrender.com`) is
healthy and `POST /store/sales-partner-application` answers — a keyed
honeypot-filled probe returned `200 {ok:true}` with zero side effects (the
honeypot short-circuits before validation/email/storage). **There is no
publish step.** The ONE unverified leg is email delivery (operator
notification + Stage-2 auto-reply): the operator submits a TEST application
from the live page — the route stores nothing, so a submission is just the
two emails.

**The `PostHogFeed` integration test is BUILT and COVERED live (same day,
uncommitted):** `tests/integration/test_posthog_feed.py` + the `posthog_feed`
fixture — real auth, real HogQL against the real project, every returned row
asserted against the canonical contract (source/type/external_id/tz-aware
occurred_at/mailer_code present and not 'unknown'), never content; zero events
is a pass. Configured-but-rejected (HTTP error) is deliberately a FAILURE, not
a skip. `make integration` now covers 2/2 seams live (1.6s); the real window
held 9 events (4 visit / 4 cta / 1 signup). Remaining seam: `NmcCloseFeed` —
but decide first whether to pin the current SQL seam or the decided-2026-08-06
HTTP-endpoint contract.

---

# Earlier — 2026-08-07 (later session): the integration tier EXISTS and `NmcDemosClient` has its first test

**The amendment and the first test both landed.** `marketing/CLAUDE.md` now
carries the Rule Zero mutate/consume split and the `make integration` tier
contract (🟢, diff shown). The 🟡 gate was approved and built:

- **`tests/integration/test_nmc_demos_client.py`** — one read-only GET against
  a live local booking-system, asserting the wire contract only (exact six
  fields; `salesRepId` str-or-null — the silent-drift pin; the four counts
  int()-parseable strings — the parse outside the report's `try`). An empty
  partner list passes; content is never asserted.
- **Tier plumbing:** `integration` marker deselected by default
  (`addopts = "-m 'not e2e and not integration'"`), `make integration` target,
  `tests/integration/conftest.py` with the `nmc_demos` fixture
  (skip-if-unconfigured → skip-if-unreachable → return the real client) and a
  terminal summary printing `covered: N / skipped: M (reasons)`.
  `--integration-strict` (Makefile: `STRICT=1`) turns any would-be skip into a
  failure — verified exit 1.
- **Verified, all three paths:** skip path loud and green (exit 0), strict
  path exit 1, and — after the operator restarted the services — the COVERED
  path ran against live booking-system: `covered: 1 / skipped: 0`, both plain
  and `STRICT=1`. The live window shows the rehearsal fixture exactly
  (salesRepId '3': 7 calls / 2 unique / 0 blocked / 1 text — matches the
  2026-08-02 setup). Default suite collects 518/521 with 3 deselected (2 e2e +
  1 integration — offline suite untouched), ruff + pyright clean.
  `NMC_BOOKING_URL=http://localhost:3002` + the local `NMC_API_KEY` are now in
  dev `.env` (untracked), so `make integration` covers this seam whenever
  booking-system is up.
- ⚠️ Minor: the local booking-system `NMC_API_KEY` value was partially echoed
  into session output by a sloppy masking command. Local test key, written
  nowhere; rotate if it ever becomes load-bearing.

**Then the best-practices review landed three more artifacts (same day):**

- **`docs/coding/testing.md` is now the canonical philosophy document** (tiers,
  authority, release gate, risk rule, owed list); `test-plan.md` carries a
  status banner marking it a partially-executed historical spec (its `World`
  harness was never built). Full reasoning: `decisions.md` 2026-08-07 entry.
- **The release gate is defined:** prod release requires `make test` +
  `make e2e` + `STRICT=1 make integration` green same-day, plus the migration
  plan stated. CI-or-not is recorded as an open operator question.
- **The export-compliance invariant exists and kills mutants:**
  `tests/acceptance/test_export_compliance_invariant.py` (frozen) — adversarial
  pool with every violating condition + post-assignment flips
  (`dnc_registry` = the scrub path; raw `do_not_call` = the adversarial
  construction proving export's own predicate, since `suppress()` would also
  release custody); the forbidden set re-derived with independent SQL and
  intersected with the actual CSV; second-pull re-gating pinned. **Verified by
  manual mutant:** deleting `dnc_registry = false` from export's WHERE turned
  both tests red; `service/assignment.py` restored byte-identical (git-diff
  clean). One behavior note learned: the RULE path filters seeds in the WHERE,
  so "seed" is an id-list-path shortfall cause only.
- **The tests ran against `mailengine_test`** (guard already allowlisted it) via
  env override — `mailengine_dev` kept its canonical 100,444 untouched, no
  re-ingest owed. The scratch DB existed already; testing.md documents the
  pattern. ⚠️ New acceptance files still truncate whatever DB they point at —
  the Makefile rewire to default suites onto `mailengine_test` is NOT done.

**Then the six best-practices violations were fixed (operator-approved order):**

- **SR-6 backups EXIST:** `scripts/backup.sh` (verify-then-rename, 14-day
  rotation, always targets prod); first dump taken (16M) and **restore tested**
  (scratch DB, five counts identical, dropped). ⚠️ Cron NOT installed — the
  session was permission-blocked; the operator runs (cron policy 2026-08-07:
  crons live in the PRODUCTION checkout only — dev runs jobs manually/under
  tests):
  `crontab -e` → `10 2 * * * cd /home/young/Desktop/Code/nvermisscall/marketing/mail-engine-production && ./scripts/backup.sh >> $HOME/db-backups/backup.log 2>&1`
  ⚠️ OFFSITE destination still an open operator decision (local-only today).
- **`make test`/`make e2e` now run on `mailengine_test`** (auto-created,
  `scripts/ensure-test-db.py`) — dev survives every run; 520 green in 29s,
  dev verified untouched at 100,444. The re-ingest ritual is dead for make
  targets; bare pytest still follows `.env`. CLAUDE.md hazards updated.
- **Docs:** release gate now ends in `git tag prod-YYYY-MM-DD`; suite-growth
  rule amended (grows by default, deliberate retirement); verb-driven
  arrangement rule for new DB tests; `docs/coding/` declared canonical for the
  two review standards (commands = deployment copies); `architecture-review.md`
  swapped to the mail-engine-adapted version.
- ⚠️ **`make e2e` is RED today for a VENDOR reason:** Lob's test env stopped
  rendering assets — today's postcard (`psc_77c40e71914fb2bd`, `processed`)
  serves 404 for PDF + both thumbnails 15+ min after creation, while a
  2026-08-02 postcard's PDF serves fine. Partner journey green. The frozen
  test is correct and unchanged. **Re-run `make e2e` in a later session** —
  it must be green before the release gate is relied on. Evidence in
  `decisions.md` 2026-08-07 entry.

**CI is DECIDED and BUILT (same day):** `.github/workflows/ci.yml` — Postgres
15 service container, roles + `mailengine_test` created pre-migrations, ruff +
offline suite on every push/PR. Offline-only by design (no vendor secrets);
e2e/integration stay operator-run, release gate unchanged. Verified by running
the suite under the EXACT CI env (everything else blanked): **520 green in
31s** — which surfaced that `web/api.py` hard-reads seven `LOB_*` vars plus
`DROP_PASSWORD` on routed paths; CI sets dummies. First real run: next push.

Remaining owed: `PostHogFeed` + `NmcCloseFeed` integration tests · mutmut over
`service/assignment.py` · fake-fidelity contract tests · TZ=UTC pinning ·
offsite backup destination · e2e re-run (Lob outage above) · backup cron
install (operator one-liner).

---

# Earlier — 2026-08-07: NO CODE CHANGED — the session's output is a test-policy decision and one uncovered seam

**Read this first if you are restarting: nothing was written, nothing was
committed, and the working tree is exactly where 2026-08-06 left it.** The
session was a read of the two PRDs plus a fake-module audit, and it produced one
operator decision and one real gap. Both are unbuilt.

## The operator decision: cross-repo integration tests are REQUIRED

**Operator, this session:** *"Testing is not complete unless you can test third
parties."* Rule Zero's boundary is correct but has been read too broadly — as
"no cross-repo tests at all" — and that over-read is what produced the gap
below. The scope:

- **Lob — deferred, and fine.** Nothing is printing while mail is parked.
  Note that Lob is already the ONE third party with a real integration test
  (`make e2e` hits `api.lob.com` with the test key), so the pattern being asked
  for already exists in the repo; it was just applied to exactly one vendor.
- **PostHog and the local NMC servers — dedicated tests owed.** These feed the
  real nightly and are verified by nothing.

**The amendment (WRITTEN to `marketing/CLAUDE.md` 2026-08-07 — Rule Zero
mutate/consume split + the `make integration` tier contract; uncommitted):**

1. **Rule Zero splits in two.** *Mutating* NMC — edit its code, run its suites,
   start/stop/reconfigure its services, migrate or write its DBs — stays
   forbidden, unchanged. *Consuming* NMC across a published seam — GET an
   endpoint, SELECT through `medusa_nmc_ro` — is allowed, and for anything
   mail-engine depends on in production, **required**. The operator starts
   booking-system; the test detects it and uses it or skips. Starting it from a
   marketing session is still the forbidden act.
2. **A third tier, `make integration` / `tests/integration/`** — beside
   `acceptance/` (frozen gates) and `unit/` (disposable). Marker deselected by
   default, same mechanism as `e2e` (`pyproject.toml:30`).
   - **Read-only across every boundary** (GET/SELECT only) and **truncates
     nothing.** This is the ergonomic point: both existing tiers wipe
     `mailengine_dev`, so today an integration check costs a re-ingest.
   - **Skip-if-unconfigured, fail-on-drift.** Precedent exists at
     `tests/unit/test_dnc_file_registry.py:87` (skips without the real 818
     snapshot, pins hard with it). Unreachable ⇒ skip with a loud reason;
     reachable-but-wrong-shape ⇒ **fail**. Keeps "no red tests, ever" intact.
   - **The runner must print its skips** (`covered: N / skipped: M (reasons)`)
     plus a `--strict` mode where skip counts as failure. A suite that silently
     skips everything and reports green manufactures confidence — that is the
     failure mode to design against.
3. **Targets, in priority order:** `NmcDemosClient` (local booking-system
   :3002) · `PostHogFeed` (real project) · `NmcCloseFeed` (local `medusa_nmc`
   via `MEDUSA_READONLY_URL`).
4. **No new secrets** — `POSTHOG_API_KEY` / `POSTHOG_PROJECT_ID`
   (`jobs/nightly_cli.py:50`), `NMC_BOOKING_URL` / `NMC_API_KEY`, and
   `MEDUSA_READONLY_URL` are all already `.env` vars the nightly reads. And
   `PostHogFeed` already takes an injected `transport`
   (`tests/unit/test_posthog.py`), so the real-transport test is a constructor
   change, not a rewrite.
5. **Caution on PostHog:** assert the *contract* (auth accepted, query valid,
   whatever returns maps to valid Events) and never specific event content —
   live data ages out and the test would rot into a flaky.

## The gap that decision exposes: `NmcDemosClient` has ZERO tests

The fake inventory came out clean — **`seams/fakes.py` holds 7 fakes and every
seam Protocol has exactly one**, no Protocol uncovered, no orphan fake
(`FakePrintApi`, `FakeResponseFeed`, `FakeSender`, `FakeVerifier`,
`FakeDncRegistry`, `FakeCloseFeed`, `FakeDemosClient`), plus ~8 test-local
doubles. But **every other real seam client has a mapping test that fakes only
the transport** — `LobAddressVerifier`, `LobStatusFeed`, `PostHogFeed`,
`FileDncRegistry`, `EmailSender`, `NmcCloseFeed`. `NmcDemosClient` has none.
`FakeDemosClient` covers the *composer's* contract (omit the section when
unreachable, never placeholder); nothing covers the *client's*.

**The live contract currently MATCHES — this is not a live bug.**
`booking-system/src/partner/partner-demo.controller.ts:104-111` returns exactly
`{partners: [{partnerNumber, salesRepId: string|null, calls, uniqueProspects,
blockedCalls, textsForwarded}]}`, all counts as strings, as the seam docstring
claims. The alignment is held by two docstrings in two repos and nothing
executable. booking-system's own spec pins the server side, so drift would have
to be deliberate — but if it happened, nothing in mail-engine goes red.

**Two paths `FakeDemosClient` structurally cannot reach**, because it returns
whatever well-shaped dicts a test hands it:

- **`salesRepId` is compared as a string** (`judgment/partner_report.py:155`,
  `p.get("salesRepId") == str(sales_rep_id)`). If that field ever arrives as a
  number, `mine` is empty ⇒ section omitted ⇒ **silently, forever, no error**.
  A partner just stops seeing their demo line.
- **The `try` covers the call but not the parse.** `partner_report.py:151-154`
  guards `demos.summary()`; the `int(p["calls"])` reads at **158-161 sit outside
  it**. A KeyError there escapes `compose()` at **line 217**, which is **not**
  inside the per-partner isolation `try` at **220** (that wraps only
  `sender.send`). So a shape drift would not omit one section — it would abort
  the report step for **every** partner. 🟡 if changed: it alters the failure
  contract, and there is a real argument for leaving it loud.

**Also noted, not acted on:** the AI client is the only external dependency with
**no seam Protocol and no shared fake** — duck-typed on `complete(prompt) -> str`
(`judgment/composer.py:28`), so five one-method doubles exist across
`tests/unit/test_composer.py` and `tests/acceptance/test_judgment_discipline.py`.
Not broken; the contract just lives in five places.

## Next act

The `marketing/CLAUDE.md` amendment (🟢, write and show the diff), then the first
integration test as the 🟡 gate. **Open question the operator has not answered:
`NmcDemosClient` first (zero coverage + the silent-drift path) or `PostHogFeed`
first (it feeds real nightly data).**

## ⚠️ Fable 5 is unavailable — it runs on usage credits, not plan usage

Diagnosed this session after the `/model` picker refused the switch at 100% plan
usage remaining: **Fable 5 bills against usage credits purchased separately from
the plan, and the balance is zero.** Plan quota and this are unrelated numbers.
A `claude --model claude-fable-5 -p "hi"` probe appeared to succeed and was
misread as proof of entitlement — it returned a generic greeting that proves
nothing about which model answered; the picker's own dialog is the authority.

**Consequence worth knowing before a phase boundary:** `marketing/PRD.md` §11
plans *"Fable 5 review at phase boundaries"*, and this repo defines two subagents
pinned to Fable 5 — `Doc Reviewer` and `Product`. Whether dispatching to them
errors or quietly falls back to another model is **unverified**. If it falls
back, that matters most for `Doc Reviewer`, whose entire value is being a
fresh-context reviewer on a *different* model than the one that wrote the doc.
Confirm before relying on it as a review gate.

## Still owed from 2026-08-06 (unchanged — nothing this session touched them)

1. **`make e2e` has NOT been run** since the partner-sourced back-out.
2. **Dev DB is degraded** — killed ingest ⇒ 6m52s vs ~48s baseline. Remedy is
   drop/recreate with **`template template0`** → `make migrate` → re-ingest.
   Truncate + `vacuum analyze` is not sufficient.
3. **Prod is at `0010`, dev at `0012`**; `0011`/`0012` cancel out so prod needs
   neither — confirm how yoyo handles that skip *before* the next release.

---

# Previous — 2026-08-06: partner-sourced numbers were BUILT and CUT the same day; a referral is now a territory signal, not a lead

**The feature shipped and was reverted within hours, and the reversal is the
result worth keeping.** `f3ce10c` built the collected-numbers arc to
`partner-sourced-leads.md` rev 5; `138ee8b` backed it out in full. Production
never received any of it, nothing was ever imported, and nothing was dialed
under it.

**Why it was cut.** The design bundled three separable things — *acquisition*
(new inventory), *permission* (a legal basis to call), and *custody* (90-day
exclusivity). Only permission was hard, and it did not survive:

- What the CSV collected was **oral, relayed permission**. Both
  16 CFR § 310.4(b)(1)(iii)(B)(1) and 47 CFR § 64.1200(c)(2)(ii) require a
  **signed writing** to exempt a registry-listed number, so a referral supplies
  no basis at all. Rev 5's oral-vs-written reasoning — "~3 months vs. until
  revoked, so 90 days is the shorter of the two" — confused permission with the
  **EBR-from-inquiry** window and is withdrawn in place.
- **The decisive argument was safe-harbor contagion**, not that one:
  § 310.4(b)(3) forgives an *isolated error despite procedures*, and a
  category-wide carve-out is not an isolated error. Waiving the scrub for
  referrals risked the posture for the **whole program**, including the scrubbed
  CSLB calls. Now **counsel Q8(e)**.

**What replaces it needs no code, and already worked.** A referral is a
*targeting* request that takes no shortcut through the DNC gates: the partner
sends a **name and town, never a number** → operator looks it up
(`search_contacts`, web `/contacts`) → assigns by id (`assignment_cli assign
--ids-file`). **The explicit-id path runs the identical `_gate`**, verified in
code — a hand-picked referral is refused exactly like any other candidate.
Clears ⇒ next sheet, dialed with the referrer named in the opener.
`dnc_registry` ⇒ **not callable** (~48%, measured 11,551/24,212);
`dnc_unsubscribed` ⇒ the area-code decision; `dnc_stale` ⇒ tonight's cycle.

**The real value of a referral is territory evidence.** A partner repeatedly
introduced to people in an unsubscribed code is telling us where their social
density is — already an approved expansion trigger (2026-08-01). At the measured
listing rate a mid-tier code (619 · 951 · 310 ≈ 2,100–2,300 core contractors)
yields ~1,100 dialable for $82, about 7¢ each, worked warm.

**What moved, by repo:**

- **mail-engine `main`** — `f3ce10c` (build) then `138ee8b` (revert +
  `decisions.md` reversal entry). Migration **`0012`** drops
  `sourced_by_partner_id` / `permission_at` rather than leaving readerless
  columns — a populated-by-nothing column a future reader might trust is **TD-2
  exactly**. Removed: `service/referrals.py`, two acceptance suites, console
  item 10, `PERSONAL_WINDOW_DAYS`, `contact.permission_recorded`,
  `move_contact`, `reclaim`'s `include_sourced`, the issued/sourced holdings
  splits. **The safety-critical revert is `service/assignment.py`:** the export
  is back to an unconditional `dnc_registry = false`, and the `if not personal:`
  branch that could skip it is gone, along with the LEFT JOIN that let batchless
  contacts onto a sheet. Won-termination returned to the batch-pointer predicate
  (`set_owner` nulls the pointer on return to house, so it never re-selects).
- **Kept from `f3ce10c`** (rode along, unrelated): the DNC file registry, the
  portal scripts, `jobs/console.py`, `batch_checkpoint`, the **`area_code`
  assignment-rule key** (which closes the multi-code partition gap), and
  `partners_cli status`.
- **nvermisscall `young`** — `8197319` counsel memo **Q8** (referred numbers,
  five sub-parts; catch-all renumbered to Q9) plus a §1 fact and a §2 bullet on
  the written-permission requirement; `dd49227` **rule 2** in
  `partner-dialing-procedure.md` ("Referrals: get the name, not the number"),
  rules 2–7 renumbered 3–8, acknowledgment now cites rules 1, 2, 3, 5. The rule
  sets the ~50% expectation *before* a partner discovers it and invites the
  area-code request explicitly.
- **`partner-sourced-leads.md`** now opens with a **DEFERRED** banner — what was
  cut, why, what partners do instead, and the shape to build if revived (the
  *inverse* of rev 5: scrub first, then 90 days on survivors, unsubscribed codes
  never reaching a sheet). The body is kept for the reasoning.

**Known gap, accepted:** `move_contact` went with the feature, so nothing
adjudicates `already_assigned` when two partners claim one contact. At two
partners over 100,444 contacts the answer is "leave it"; it is in history at
`f3ce10c`.

**⚠️ `marketing/CLAUDE.md` is NEW (uncommitted, lands in the PARENT repo).**
Rule Zero is a scope boundary: working under `marketing/` means mail-engine, and
NMC service code is never edited, tested, or run — with the narrow exception of
the partner-program docs that live in the parent repo. It exists because the only
CLAUDE.md that loaded here was the root's, which is entirely NMC context; asked
for "a full test" this session, that produced a run of `test---layer1/2/3.sh`
against NMC (Layer 3 spending real OpenAI money) before it was caught. The file
also records mail-engine's own test surface — **`make test` + `make e2e`, and
neither needs ngrok or the NMC services**.

**Gates:** **518 offline tests green**, ruff + pyright clean, after the back-out.
**`make e2e` has NOT been run this session** — that verification is still owed.
Dev DB verified canonical afterwards: **100,444 contacts · 102,431 intake · 0
duplicate phones**, migration head `0012`.

**⚠️ Dev-DB performance is degraded and the fix is pending an operator act.** An
ingest was killed mid-transaction (a 2-minute tool timeout), which is exactly the
documented bloat condition: the recovery re-ingest took **6m52s against a ~48s
baseline**. Data is correct; speed is not. The remedy is drop/recreate
`mailengine_dev` (**`template template0`** — this cluster's `template1` has the
collation mismatch) → `make migrate` → re-ingest. Verified safe: 0 active
connections, `me_user` owns it and has `CREATEDB`. Truncate + `vacuum analyze`
is **not** sufficient.

**One prod-release note:** `mailengine_prod` is at **`0010`**; dev is at `0012`.
`0011` and `0012` cancel out, so prod needs **neither** — confirm how yoyo
handles that skip *before* the next prod release rather than during it.

**Also this session:** `docs/main_contacts.csv` (681 rows) was diffed against the
spine — 663 already ours by phone, 1 in-file duplicate, leaving **17 new rows,
every one in an unsubscribed area code** (941 ×15 Sarasota/Venice FL, 201 NJ,
321 FL). Under the DNC gates that file yields **zero usable leads**; it is a
Florida block, not a CA one. Contact-data CSVs are now gitignored
(`*-leads.csv`, `docs/main_contacts*.csv`) — real rows live beside the repo, as
`ingestion-app-1/` and `dnc-lists/` already do.

---

# Previous — 2026-08-05: DNC subscription is LIVE and all five files are DOWNLOADED; the format question is settled by real bytes

**The FTC wait is over.** The subscription provisioned overnight (filed
2026-08-03, live by 2026-08-05 — the portal's "~1 day" was nearly honest).
`dnc-status.py` flipped to LIVE with five URLs; all five full files were
fetched the same morning and sit in `marketing/dnc-lists/2026-08-05/`
(zips unopened, CRC-clean):

| Area | Numbers | Area | Numbers |
|------|---------|------|---------|
| 714 | 1,591,200 | 818 | 1,469,394 |
| 760 | 1,464,756 | 916 | 1,536,340 |
| 805 | 1,272,857 | **Total** | **7,334,547** |

- **The five provisioned codes are 714 · 760 · 805 · 818 · 916** — the top-5
  by measured contractor density, NOT the Chatsworth derivation set
  (818·805·310·661·323). 310, 661, 323 are not subscribed; if partner #1's
  sheet needs them, that's a purchase decision, not a download.
- **Direct GET on the URLs 404s.** The file only comes through SOAP
  `GetDNCFileByUrl(fileUrl, strSessionToken, strCoID)` → base64 inside the
  envelope. **`scripts/dnc-download.py` (NEW, uncommitted)** does the whole
  cycle: login → GetURLS → fetch-what's-missing, raw-response-first so a
  decode bug can't lose the once-per-day fetch, skip-if-on-disk so re-runs
  are free, CRC via streaming `zipfile`. `--only 818` for one code.
- **The full-list format is SETTLED by real bytes: `AAA,NNNNNNN` LF-terminated**
  (comma-delimited area code + 7-digit local; e.g. `818,0000818`). Verified
  across all 7.33M lines: 0 malformed, 0 wrong-area, no CRLF, no header row.
  The `8185551234` 10-digit guess is DEAD. `tests/fixtures/dnc/` (full-list
  half) can now be pinned to this; the CHANGE-list format remains unverified.
- **The real registry client is BUILT (2026-08-05, test-first, 🟡 gate
  approved):** `seams/dnc_registry.FileDncRegistry` over a snapshot dir;
  Protocol verb changed `numbers(area)` → **`listed(area, candidates)`** (the
  decided streaming inversion). Every anomaly is a loud `DncRegistryError`
  (absent/ambiguous zip, malformed or wrong-area line, CRC failure).
  `dnc_refresh` gained `--snapshot DIR` (one `listed()` call per area code,
  aborts before stamping on registry error); the `--fake`-only era is over.
  9 new unit tests incl. a skip-if-absent pin over the real 818 zip; suite
  490 green, ruff + pyright clean. Fixtures README: full-list format now
  VERIFIED; change-list half still unverified.
- **The FIRST REAL SCRUB ran on dev (2026-08-05), post re-ingest to canonical
  100,444:** `dnc_refresh --snapshot ../dnc-lists/2026-08-05` →
  **checked=24,212 hits=11,551 cleared=0** in 4m18s, all events
  version-stamped `2026-08-05`. **~48% of contractor phones are on the
  consumer DNC registry** (714: 47.9% · 760: 46.4% · 805: 52.6% ·
  818: 43.6% · 916: 49.6%) — sole props registering personal cells, the
  exact Chennette population the Q6 memo covers; the scrub takes them out
  conservatively. **818 dialable pool = 3,395 of 6,023** → partner #1's
  real arithmetic is ~17 batches of 200, not ~30. Dev-only: the prod scrub
  stays a C3/cutover-day act. `dnc_subscriptions` (dev) now records all
  five codes.
- Calendar note: 12-month renewal runs from purchase (2026-08-03).

---

# Previous — 2026-08-04: DNC download is FILED and blocked on the FTC; the C3 rehearsal is now the only thing moving

**Where the week stands.** The DNC arc got as far as it can without the
government: the subscription for **5 area codes was filed 2026-08-03** (portal
promised ~1 day, said chase at 3 — call it a week). Everything downstream of it
— the real scrub, partner #1's first legal dial — waits on that queue. **C3 is
therefore the only live critical path, and it is blocked on nothing but the
operator running `scripts/partner-rehearsal.sh all`.** Nothing has ever sent a
real mail-engine email yet.

**The DNC registry design is now DECIDED and recorded** (`decisions.md`, three
entries — read those, not this summary, for the reasoning):

- **Files, never a database table.** The registry is an *input, not a record*:
  we already persist the only part that matters (`contacts.dnc_registry` /
  `dnc_checked_at` + the version-stamped `contact.dnc_checked` event). The
  inversion that settles it — we never ask "what is on the registry?" but
  "which of MY 6,023 numbers in 818 are on it?", so the set in memory is OURS
  (~1 MB) and their file streams past it. Deciding factors were **backup
  propagation** (a table of 10M consumer numbers copied into every DB backup
  forever) and moving parts, NOT performance. Flips only if change lists ever
  become worth having.
- **Layout: `marketing/dnc-lists/<YYYY-MM-DD>/`** — sibling to both checkouts
  (`../dnc-lists/`), gitignored, same pattern as `ingestion-app-1/`. The
  directory name IS the registry version stamped on check events. **Keep the
  portal's `.zip` unopened** — parser streams via `zipfile`, and the CRC is a
  free completeness check (a truncated flat file looks valid and would silently
  under-block, putting registered consumers into a partner's sheet).

**The portal has a documented API, and it was exercised LIVE (2026-08-04):**
`DownloadSvc.asmx` — target namespace and SOAPAction prefix are the same string.
`Login(coID, pwd, userType=Downloader, enumCertify=Agree)` → **`LoginOK`**, so
**certifying programmatically is legitimate — no web click needed**; the whole
monthly cycle can automate. Side effect: **the Downloader password question is
RESOLVED** — the change DID go through despite the portal's system-failure
message (vault updated; the portal-issued original is dead). But
`CanGetFullFile` and `GetURLS` both return `InvalidRequest` with a fresh token
in either format — **the account has no area-code subscription provisioned yet**,
which the filing timeline explains. `GetDNCFileByUrl` was never called, so the
once-per-day allowance is untouched.

- **`scripts/dnc-status.py`** (NEW, uncommitted) turns the wait into one
  command: logs in, calls `GetURLS`, prints LIVE/PENDING with the chase date
  baked in. Exit codes are cron-shaped (0 live / 1 pending / 2 error) and it
  does NOT consume the daily download. Currently prints PENDING.

**⚠️ The DNC sample fixtures are NOT format-authoritative.**
`tests/fixtures/dnc/` was built from a search-engine synthesis and is now marked
UNVERIFIED in its README — public sources **contradict each other** (full list:
`8185551234` vs `818,5551234`; change list: comma-delimited vs **fixed-width**).
Our fixtures assumed plausibly the worst mix of the two. **Pin the parser to the
portal's Data Demo sample or the first real download — never to our guess**
(the repo's verify-external-facts rule; the seam docstring says the same).

**Secrets were swept out of all tracked documentation (2026-08-03).** New vault
at **`~/.config/nvermisscall/keys.md`** (chmod 600, outside every repo,
extending the `~/.config/render/api-key` precedent); repo docs and memory now
only POINT at it. Two findings worth acting on: a block labeled *"Fake
credentials (safe for testing)"* in `docs/backlog/TWILIO-A2P-10DLC-ISV-REFERENCE.md`
held the **REAL prod Twilio SID + auth token** (byte-identical to
`booking-system/.env`), and `test-services/docs/PRD.md` carried an
`api-service-key` whose shape suggests it may be the **prod `NMC_API_KEY`**.
Both are rotation candidates — and scrubbing the working tree does NOT scrub git
history. The **SAN Organization ID `10337886-60999`** is recorded (identifier,
not a secret); portal passwords live only in the vault.

**Contractor density, measured (for area-code choice).** Core trades only
(plumber + HVAC + electrician), phones present: **818 = 4,367** (1,501 / 871 /
1,995) — a 50% lead over #2, and it strengthens when the painter/landscaper/
roofer filler is excluded. Then 714 (2,914), 916 (2,627), 760 (2,540), 805
(2,358), 619 (2,283), 951 (2,198), 310 (2,103 — plumber-rich), 909, 707. The
org's 5 free codes cover ~14,800 core companies ≈ 74 batches of 200 pre-scrub.
**There is no locksmith data** — the six loaded trades are electrician, plumber,
painter, HVAC, landscaper, roofer; locksmiths are generally not CSLB-licensed,
so they would need a different source entirely.

**Also today:** `jobs/subscribe_area_codes --help` now carries the full
"how to get the DNC list for an area code" procedure (SAN login → add code →
download full list → record + scrub → calendar the 12-month renewal), since
that CLI is the front door where the claim gets made.

**Uncommitted here:** `scripts/partner-rehearsal.sh`, `scripts/dnc-status.py`,
`tests/fixtures/dnc/`, the three `decisions.md` DNC entries, the
`subscribe_area_codes` help text. In the PARENT repo: `marketing/.gitignore`
(dnc-lists), the PRD/doc secret scrubs, and the ceremony doc's queued-follow-up
section.

---

# Previous — 2026-08-02 (later session): C3 IS RUNNING — Stages A/B/C done, D staged for LOCAL testing; the dress rehearsal script is the next act

**The ceremony has a doc and a ledger** (parent repo,
`docs/active/to-do-partner-report-c3-ceremony.md` — placement rule: parent-repo
work executes in PARENT sessions, mail-engine work here). Progress today:

- **Stage A ✅** — the partner-lifecycle e2e journey committed (`16576c5`) and the
  FULL 22-commit partner arc pushed to origin. The journey (`tests/e2e/
  test_partner_journey.py`) walks intake → partners_cli → subscribe 818 →
  fake scrub → assign (every gate named) → export → nightly (close, won-
  termination, report via the real Sender/captured socket) → replays → reclaim;
  green beside the mail funnel under `make e2e` (10.6s); fakes ONLY where
  local-real is impossible.
- **Stage B ✅ (parent session)** — B2 was discovered NOT deployed (impressions
  came from Toolkit Phase 5); now merged `ec7fac6`, live on Render, smoke
  401-unkeyed / 200-keyed with real rep-3 aggregates.
- **Stage C ✅** — prod released: fresh dump `~/db-backups/
  mailengine_prod-2026-08-02.dump` (16 MB), prod checkout `a027210` → `16576c5`,
  migrations **0009+0010 applied to `mailengine_prod`**, partners seeded,
  contacts 100,445 unchanged, `suppression_report` ALL ZEROS — and the zeros are
  a **trusted instrument reading**: a six-case known-answer validation on dev hit
  the prediction on all seven fields, and a real `recompute_state()` landed every
  case exactly where the simulation said. Dev restored to canonical after.
- **Stage D ⏳ staged for LOCAL testing** — prod `.env` gained `SMTP_*` (login
  verified live), `MEDUSA_READONLY_URL` (verified), and — operator decision —
  `NMC_BOOKING_URL=http://localhost:3002` + the LOCAL booking-system
  `NMC_API_KEY` for the local test era (prod URL commented beside it; flip both
  at go-live). **`LOB_API_KEY` is commented out**: the prod checkout held a LIVE
  Lob key; darked during testing per the guard's live-key principle (restore at
  mail un-park; TD-9 rotation now urgent — the key appeared in session output).
  Partner row `Young-partner` (rep 3, operator email) created in prod. Findings:
  **`nmc_partner_code` is EMPTY on prod** → close crediting runs the `sold_by`
  leg (operator sets `sold_by=3` on the attribution row, the S98 manual path);
  prod `NMC_API_KEY` exists ONLY in Render env (nowhere on disk).
- **Stage E NOT run.** The permission classifier blocks this session from
  running the prod nightly (and local psql writes) — the operator runs those by
  hand. Nothing has ever sent a real mail-engine email yet.

**The next act: `scripts/partner-rehearsal.sh` (UNCOMMITTED) — the operator-run
local dress rehearsal.** Full story on disposable data: partner signs up → 818
subscribed + fake-scrubbed → **200 contacts assigned (gates make them all-818)**
→ export → an assigned contact "buys" (rows in local `medusa_nmc`) → operator
credits `sold_by=3` → nightly via the REAL `nightly_cli` (first-ever execution:
env feed-building, real PostHog pull, real close-feed SQL, real SMTP send) with
the predicted email printed before the run. Prereq `check` passes; local
booking-system demo rows moved to rep 3 (7 calls / 2 unique / 0 blocked / 1
text); local mirror holds 82 customers in the 45-day window (they ingest
uncredited — only the buyer shows in the report). Then Stage E proper: prod
nightly, operator test-signup + credit, cron, ledger.

**Design clarifications pinned today:** "assign an area code to a partner" =
the onboarding sequence (derive → purchase at SAN portal → `subscribe_area_codes
add` → scrub → batch), per the superseding one-code-to-start decision — NOT a
schema binding; **gap queued (🟡 when partner #2 onboards in a different code):
no `area_code` assignment-rule key exists**, so multi-code batches can't be
partitioned per partner yet; **queued follow-up (approved 2026-08-03): a
partner-ops umbrella CLI** — `jobs/partner_onboard.py` (one interactive command
walking derive → SAN-purchase pause → subscribe → scrub → assign → export;
`scripts/partner-rehearsal.sh` is the prototype) + a `partners status` view,
🟡 AFTER the rehearsal runs, spec'd in the C3 ceremony doc § Queued follow-up.
**TEXAS is the first expansion state after C3**
(shared typed intake table + `source` column direction; TX telemarketing law on
the Q6 agenda). Holdings verification stays deferred past C3 — never fake-scrub
prod.

---

# Earlier — 2026-08-02: SALES-PARTNER SYSTEM IS PRIMARY; build complete, waiting on two operator clocks

**The priority pivot (operator, 2026-08-01, `decisions.md`):** the sales-partner
system is the primary product; **direct mail PARKS** — wave 1, the audience-scoped
AV mode, the ghost wave, the live Lob key, creative all wait. Parked machinery
consumes nothing. mail-engine itself does NOT park: the partner spine (contacts,
custody, DNC, exports, report) IS mail-engine. Named consequence: partners dial
COLD lists until mail resumes — set partner expectations accordingly.

**Scope: NATIONWIDE, no area restriction in principle.** DNC subscription policy,
FINAL after three same-day refinements (`decisions.md` has the evolution):
**every partner starts with ONE area code** (their densest, from
`jobs/derive_area_codes.py` on their base ZIP) · **more on request when doing
good, NO cap for performers** (the request is the qualifying event, like the
refill; observables: batch worked down / closes / demo-line activity) · operator
approves each $82 purchase (org's first five free, FY2026 verified) · seed 2 at
onboarding only when #1 is thin (rural/overlay metros). **Partner-held SANs
REJECTED on 16 CFR §310.8** — the fee binds the SELLER (NMC); NMC holds the one
SAN, partners receive pre-scrubbed exports.

**The area-code derivation is BUILT and the old dispute is settled**
(`jobs/derive_area_codes.py` + pinned Census 2023 ZCTA centroids in `config/`):
Chatsworth 20 mi → **818 · 805 · 310 · 661 · 323** = 89.2% of 6,971 in-radius;
**747 ranks #6 (143) — 661 wins at every radius**, as revisions 4–5 predicted.
Re-run per partner at onboarding; record via `subscribe_area_codes`.

**Paper is drafted, counsel-ready** (root repo `docs/`):
`partner-dialing-procedure.md` (the safe-harbor written-procedures prong + five
agreement clauses) and `counsel-memo-dnc-b2b.md` (the Q6 memo: the operator's
B2B/held-out-publicly theory for stress-testing, **Chennette v. Porch.com (9th
Cir. 2022)** as the on-point adverse authority, postures A/B/C). Send both AHEAD
of the counsel hour.

**Nationwide build consequences, queued (not started):** per-contact timezone +
calling-window enforcement on exports (§6's CA-only waiver dies with CA-only);
per-state intake sources when list acquisition starts (timing undecided); state
registries/registration on the counsel agenda.

**What blocks the first legal dial: two operator clocks + one ceremony.**
1. **SAN registration** (telemarketing.donotcall.gov, NMC EIN) — **STARTED
   2026-08-03: Organization ID `10337886-60999`** — then
   `subscribe_area_codes add 818` (John's #1) and the real FTC client gets built
   against the first downloaded file.
2. **Q6 counsel hour** — memo + procedure ready to send.
3. **C3 prod ceremony** 🔴 (below) + B2 deploy + repo pushes — on request.

---

# Previous — 2026-08-01: Stages A, B, AND C1/C2 complete — the partner report exists end to end; C3 (live verification) is the remaining prod-day ceremony

**Stage C1+C2, DONE 2026-08-01 (operator gate; guard-keep decision):**

- **C1** — `seams/email_sender.py` is the real Sender (TD-10's fix): SMTP via
  `SMTP_*` env (house Gmail pattern), recipient from the partner row, first line
  of the message = subject, LOUD failure on null/`sms`/unknown channel. Dark until
  the env is set (deliberately unset — C3's act). **S-7 flip landed**
  (quiet_reengage + lost_aging → YOUNG). **The sender-None recording guard is
  KEPT permanently** (operator decision at the gate, design S-7 note amended) —
  a senderless nightly can never burn a partner nudge.
- **C2** — `judgment/partner_report.py`: cadence (heartbeat 7d / batch / removal
  triggers), the three design sections (holdings + re-pull, closes with
  orphaned-close "details pending", demo line via `seams/nmc_demos.py` → B2,
  omitted when unreachable), house excluded, stamp-only-after-successful-send,
  per-partner failure isolation, runs LAST in the nightly after expiry.
  `MEDUSA_READONLY_URL` is SET in dev `.env` (local mirror) — the close feed is
  live locally.
- **C3 remains** — the prod-day ceremony: mail-engine prod release (migrations
  0009+0010 + `suppression_report` review) · set SMTP_* + NMC_BOOKING_URL/KEY +
  prod `MEDUSA_READONLY_URL` (PRD credential) in the prod checkout's `.env` ·
  operator-as-partner receives the first real report · verify holdings/closes/
  demo-line against real data (test identity yk@nevermisscall.com, demo number
  818-418-0546) · only then does a real partner enter the send list.
- Suite: **477 offline tests**, ruff + pyright clean.

---

# Previous — 2026-08-01: Stages A AND B complete — the queue is Stage C (Sender + composer)

**Stage B, DONE 2026-08-01 (operator-approved gate + B-GATE decision):**

- **B1 reconciled** — mailer-code classification against our own `pieces` (noise →
  null), the 45-day-floor test (already correct), same-run orphan re-resolution on
  phone backfill. The backfill tests caught and fixed a live Batch C defect
  (`payload || json` missing its `::jsonb` cast — the path had never been
  exercised). The `_build_feeds` contradiction was escalated and the PROJECT PLAN
  amended (operator-ratified): the close feed keeps its pinned dedicated slot.
- **B2 shipped dark** (core repo, booking-system): `GET
  /api/partner-demo-calls/summary?from&to` — per-partner_number aggregates,
  anonymous-sentinel rules, latest-non-null salesRepId, BigInt-as-string. 792
  booking-system tests green. Nothing calls it until C2. Normal core-repo deploy
  gates apply when it ships to prod.
- **B-GATE decided: (2) sequenced + (3) regardless** (`decisions.md` 2026-08-01) —
  retire PostHog's `signup.completed` only after the close feed is proven on real
  closes; all readouts count DISTINCT CONTACTS reaching `won`, never event rows
  (binds on the readout/accrual code when it gets built).
- **Turn-on remains a deliberate act:** set `MEDUSA_READONLY_URL` in `.env`
  (local mirror for dev, the PRD credential for prod). Unset everywhere today.

---

# Previous — 2026-08-01: partner build CODE-COMPLETE in dev — Stage A (Phases 1, 2, 4) all landed

**Partner lead assignment** (`partner-lead-assignment.md` rev 7 + implementation plan,
batched per ground rule 5) is the active build:

- **Batch A — Phase 1 DONE** (`dd88a4b`): migration `0009` (partners incl. R1 report
  columns, assignment_batches, feed_watermarks, `owner_id`), `set_owner` single emitting
  writer, `current_owner` derivation, partners CLI with the registration runbook.
- **Batch B — Phase 2 DONE, 🔴-approved 2026-08-01** (committed on top of `a027210`):
  the suppression split + DNC scrub. Migration `0010` (`do_not_call`, `dnc_registry`,
  `dnc_checked_at`, `address_undeliverable`, `dnc_subscriptions`,
  `suppression_tombstones`); per-channel `suppress(contact_id, channel, reason)` +
  `clear_suppression` (dnc_registry only); derivation **v3** (`is_suppressed` = opt_out
  reading `payload.reason`; returned≥2 → `address_undeliverable`, written by recompute);
  `_audience_where` gains the undeliverable clause and keeps the stage backstop;
  `record_note` restricted to `note.*`; tombstone consult in `load_list`;
  `seams/dnc_registry` + `FakeDncRegistry`; `jobs/dnc_refresh` (21-day cycle,
  version-keyed idempotency, delisting clears), `jobs/subscribe_area_codes`,
  `jobs/suppression_report` (the before/after deliverable — **run it against PROD and
  review before the first post-deploy nightly**; all-zeros on fresh dev, as expected);
  `dnc_version_alert` judgment rule. **422 offline tests**, ruff + pyright clean.
  ⚠️ The real FTC registry client is deliberately unwritten — the portal file format is
  unverifiable until the SAN exists (Phase 0); `--fake` unblocks dev, the nightly scrub
  stays unconfigured (`nightly_cli` passes `dnc_registry=None`).
- **Batch C — Phase 4 DONE, nodded + built 2026-08-01** (assignment verbs + jobs;
  Phase 3 deferred to Stage C1, Phase 5 unscheduled): `service/assignment.py`
  (assign_batch with §5 derived counts / explicit override / id-list cutover form,
  idempotent retry receipts, every S-1 gate as a named shortfall cause, for-update
  locking against `suppress()`; export_batch stamping `last_export_at`; reclaim;
  expiry + won-termination nightly steps slotted after recompute / before digest),
  the **sender-None recording guard** in `digest.run` (partner hits skipped
  entirely until Stage C1 — remove it there), and the **Q10 close correlation**
  (`seams/nmc_closes.py` per the ratified contract §2, `jobs/close_correlation.py`
  with the 45-day watermark rule + consumer-side double-count guard, nightly slot
  after resolve_orphans / before recompute; real feed gated on the select-only
  Medusa role — `nightly_cli` activates it only when `MEDUSA_DATABASE_URL` is set).
  `jobs/assignment_cli.py` is the operator front door and the cutover tool.
  **444 offline tests**, ruff + pyright clean. **Not deployed to the production
  checkout** — migrations 0009+0010 and the first `suppression_report` review are
  the deploy-day steps.
- **The cutover runbook (the day John's first real batch is issued):** roster row on
  the main site → `partners_cli set` with `--sales-rep-id`/`--partner-code` →
  `subscribe_area_codes add <codes>` → a `dnc_refresh` pass (real registry — needs
  the SAN) → `assignment_cli assign John --key john-cutover --ids-file <surviving
  sheet rows>` → `assignment_cli export John`. Sheet void from that date.
- **Phase 0 operational items still open:** SAN registration (start now — lead time
  unknown), Q6 counsel hour, area-code re-derivation script, paper prongs, the PRD/
  partnership-program amendments.
- **The AV gate is LANDED (2026-08-01)** — verification is armed ONLY by the dedicated
  `LOB_AV_API_KEY` (unset everywhere, so the gate shipped closed); the print key never
  arms it. The armed-nightly hazard is closed. Turning AV on later = set the var to the
  LIVE key (never test — canned `undeliverable`, permanent) + build the audience-scoped
  verify mode (still the one missing enabler for verify-what-you-mail).
- **A0 + A2 are DONE (2026-08-01) — Stage A of the project plan is COMPLETE.**
  `medusa_nmc_ro` exists on prod Medusa (SELECT on exactly customer /
  nmc_sales_attribution / nmc_partner_code; credential in root PRD § Production
  connection strings, committed `f6c04ff`) and mirrors locally. `db/medusa.py` is the
  third-connection helper (`MEDUSA_READONLY_URL`; unset = feed off, no throw); the
  close feed + nightly CLI read through it, and `tests/guard.py` refuses to run the
  suite in a folder holding a remote Medusa credential. **The referral/sales tables
  ARE live on prod Medusa** (verified during A0 — 25 customers, 3 attributions), so
  Stage B1 turn-on is now purely: set `MEDUSA_READONLY_URL` in `.env` after the
  B-GATE §7 look.
- ⚠️ **Post-kill ingest slowness recurred 2026-08-01**: a re-ingest after a killed run
  took **12m9s** despite truncate + `vacuum analyze` — truncate is NOT a sufficient
  remedy; only drop/recreate restores ~48s (blocked that day by pgAdmin's superuser
  sessions holding the DB). Counts were still exact (100,444 / 102,431).

---

# Previous state — 2026-07-29: **the grain migration is COMPLETE and LIVE IN PRODUCTION**

All four phases are done. Batches A–C shipped the code; **Phase 4 executed against
`mailengine_prod` on 2026-07-29** and committed. Production is now business-grain and
phone-unique: **100,445 contacts** (100,444 list + 1 seed), down from 102,432.

The full-list `verify_addresses` backfill (design §7 step 9) is **deferred indefinitely**
(decided 2026-07-30, `decisions.md`): verification now runs **pay-as-you-go over what is
about to be mailed** (Lob Developer, $0.05/lookup, no plan — ~$50 for a 1K wave), gated
only on the live Lob key. TD-11's plan questions reopen only if a full-list pass ever
becomes worth doing. The grain work is otherwise finished; the queue moves to
`partner-lead-assignment.md` revision 7.

## Where we are

Gates green: **375 offline tests** (was 349 after Batch B, 315 before it), ruff +
pyright clean, e2e journey green against the real Lob test environment. Migrations **0001–0008** applied, plus
`migrate_grain`'s in-script swap. Dev DB holds **100,444 contacts / 102,431 intake rows**.

### Batch A — Phase 1, DONE (`6a99ac0`, pushed)

Additive only; no live-path behaviour changed, nothing dropped, `migrate_grain` wired
nowhere.

- **Migration `0008.intake-split.sql`** — `intake_cslb_ca` + `intake_fbn_ca` at full
  §2.1 shape, `contact_merge_map`, `contacts.seed_key`, plain index on
  `pieces (contact_id, wave_id)`, and the `unique (contact_id) where is_primary`
  partial index.
- **Adapters emit `trades`** — sorted distinct union, so `C20|C36` → `hvac|plumber`.
  `trade` keeps first-match priority, unchanged, because it feeds segment. FBN emits empty.
- **`AddressVerifier` seam** — Protocol, `VerificationResult`, the verbatim verdict enum,
  and `AddressVerificationError` as a **distinct type**. §5 pins a verdict as a result
  (stamp, never re-call, *including* undeliverable) against a vendor error (stamp nothing,
  next run retries). `FakeVerifier` reaches all four cases from its constructor. The Lob
  implementation is Phase 3's job.

### Batch B — Phase 2, DONE (`4142c52`)

One commit, because the phase has no green intermediate and the swap and its surviving
code cross one boundary together.

- **`load_list` is resolve-then-insert** — `SOURCE_REGISTRY` raises before a row is read;
  resolution runs in memory per file (CSLB by phone, FBN per filing); a group whose phone
  already has a contact ATTACHES without re-picking, with `do_not_mail` OR-merged as the
  single contact field an attach writes.
- **§3's pick rule now lives in `resolution/pick.py`** — one definition, imported by both
  `load_list` and `migrate_grain`. §4's equivalence claim is only true while there is one;
  ground rule 2 bars `service` from importing `jobs`, so neither caller could own it.
  `migrate_grain` re-exports the names, so its unit tests import unchanged.
- **`resolve_audience` returns `ResolvedAudience`** — undeliverable exclusion runs BEFORE
  delivery-point dedupe, which is what stops an undeliverable contact winning a keeper
  pick and taking a deliverable duplicate with it.
- **Also:** trade filter is an intake `exists` over the `trades` array (unioned per intake
  table); `execute_wave` re-keyed on `mailer_code`; `search_contacts` reads trade/list_key
  through a lateral, pipe-delimited; `ensure_seed_contacts` on `seed_key`; `retire_seed`
  and `update_contact_address` verbs + routes; `ensure_swapped` wired into `make migrate`
  and the test-DB setup.
- **34 new frozen acceptance tests** (§10 tests 1–6, 8, 10 + the re-run guard's three
  branches, which use a real scratch database).

**The evidence that matters.** The dev DB was rebuilt through the **new** `load_list` and
landed on **100,444 contacts** — the design predicted ≈100,444 from the canonical CSV in
July, the dry run derived it from the populated database, and this is a third, independent
arrival at the same number. Invariants checked rather than assumed: exactly one primary
per contact (0 violations), 0 duplicate phones, 0 FBN contacts carrying a phone, 4,723
multi-trade intake rows, 1,987 rows merged away.

**Two judgement calls worth knowing.** The frozen tests were **not** written test-first —
the circular dependency (phone-uniqueness needs the swap; the swap needs `execution.py`
converted) makes a runnable RED suite impossible — so they were mutation-tested instead:
inverting the tie-break broke exactly the two tests pinning it, disabling the exclusion
broke exactly the two pinning the ordering. And **one assertion was deliberately
inverted**: `test_pre_swap_columns_untouched` pinned the near side of a boundary Phase 2
exists to cross.

### Batch C — Phase 3, DONE

`verify_addresses` implemented against the `AddressVerifier` Protocol fixed in Batch A —
it pins nothing new, which is why it was never its own cut.

- **`jobs/verify_addresses.py`** — the two phases. STAMP sweeps intake rows where
  `std_verified_at is null` and stores the result; a verdict (including undeliverable and
  no-delivery-point) is stamped and never re-requested, a vendor error stamps nothing and
  the next run retries. Each row stamps in its own transaction, so one bad row cannot roll
  back the rows already done or hold up everything behind it. INHERIT copies a usable
  standardized address from a contact's PRIMARY row when `addr_validated_at` is still
  null — the guard that makes re-runs no-ops and stops the job overwriting an operator's
  `update_contact_address` edit.
- **`seams/lob_address.py`** — the real client. Stdlib HTTP, mirroring `seams/lob.py`.
  An unrecognized `deliverability` is deliberately an ERROR, not a verbatim store: §6's
  exclusion reads that column, so a value we don't understand must surface as an
  unverified row rather than silently failing to exclude a bad address.
- **Nightly wiring** — `run_nightly(..., verifier=...)`, skipped when unconfigured. Unlike
  zero feeds, a missing key is not a hard failure: it delays standardization, and
  unverified rows are never excluded from an audience.
- **18 frozen acceptance tests + 8 offline unit tests** over the response mapping. These
  WERE written test-first and watched fail for the right reason
  (`NameError: verify_addresses is not defined`).

**Operator decision recorded (2026-07-29):** the three `deliverable_*_unit` variants are
deliverable-family and **do inherit**. §5 named the blocked outcomes without placing them;
§6 already keeps them mailable. Pinned by `test_the_deliverable_unit_variants_still_inherit`.

Full acceptance record — including what Lob's test environment can and cannot simulate —
is in `ingest-contact-migration-implementation.md` § Acceptance record — Phase 3.

**Exercised against real dev data, bounded and reversed (2026-07-29).** `--limit` makes
this safe to do, and it was worth doing:

- `--limit 5` through the real Lob HTTP client → `stamped=5 errored=0 inherited=0`; five
  real rows stamped with the test key's canned `undeliverable`, and inherit correctly
  declined (contacts untouched).
- A second `--limit 5` stamped five DIFFERENT rows; the first five kept their original
  timestamps to the millisecond — verify-once proven on real data, not just in a fixture.
- `--fake --limit 3` → `inherited=3`, exercising the inherit path the undeliverable
  verdicts could not reach; a follow-up run returned `inherited=0`, so the null guard
  holds.
- Dev was then rebuilt from source, back to 0 verified / 0 validated.

⚠️ **Do not sweep the WHOLE dev database.** With the Lob *test* key every row comes back
`undeliverable` (canned), silently emptying every audience; with `--fake` every row gets
the SAME delivery point, collapsing the entire list to one contact under §6's dedupe.
Bounded `--limit` runs are fine and reversible; an unbounded one is not. The first real
sweep belongs to a live key.

### Phase 4 — production release + data migration, DONE 2026-07-29

Not a coding batch: an operator ceremony, executed in this order. **Nothing was merged** —
mail-engine has one branch (`main`) and two checkouts, so "prod merge" (the name until
2026-07-29) described a git operation this repo does not perform.

**How production works here:** `marketing/mail-engine/` on `mailengine_dev` is where work
happens; `marketing/mail-engine-production/` on `mailengine_prod` is production. Same
Postgres instance, same branch, different checkout.

**What was run:**

1. `pg_dump` of `mailengine_prod` → 27 MB (kept in the session scratchpad; **not durable —
   re-take one before any future migration**).
2. Migration `0008` applied. Additive; contacts unchanged at 102,432.
3. **Dry run** — full report over all rows, then rolled back. Verified untouched afterwards.
4. Operator read the report and approved.
5. Release: production checkout `c99033d` → `3b989c3` (29 commits, all three grain batches).
   `.env` is untracked and survived.
6. `migrate_grain --execute` — committed.
7. `recompute_state()` — 100,445 contacts updated (step 7).

**Result, verified against the database:**

```
contacts        102,432 -> 100,445   (-1,987)
intake rows               102,431    (84,072 CSLB + 18,359 FBN)
merge audit                 1,987    one row per merged loser
pieces / events                 0    unchanged (production has never mailed)
swap            list_key/trade/license_class dropped;
                contacts_phone_unique created;
                old pieces (contact_id, wave_id) constraint gone
integrity       0 duplicate phones · 0 orphaned intake FKs ·
                exactly one primary per NON-SEED contact · seed intact
                (seed_key set, no intake row — correct) ·
                stage_computed_at stamped on all 100,445
```

Execute figures matched the dry run exactly. **1,785 groups / 3,772 rows is now the fifth
independent arrival at the same numbers** — design prediction from the CSV, dev dry run,
dev fresh ingest through the new `load_list`, prod dry run, prod execute.

⚠️ **The seed legitimately has zero primary intake rows.** A naive "exactly one primary per
contact" check returns 1 violation in production and 0 in dev — the difference is that dev
has no seed row. The invariant applies to list contacts; seeds carry `seed_key` and no
intake row by design (§7 step 2). Exclude `is_seed` before believing that check.

**Gap found during the ceremony:** step 7 has **no runner**. `migrate_grain` prints
*"Next: recompute_state()"* and nothing performs it — no CLI, no route. It was run via a
one-off script. A required step should not depend on an operator reading a message; a small
`jobs/recompute_cli.py` would close it.

**The production checkout's `docs/current-state.md`** was locally rewritten to describe
production and never committed. It was preserved three ways before the release (git stash
in that checkout, `marketing/mail-engine-production-current-state.md`, and a scratchpad
copy); the checkout now carries the dev version. Restore or re-author it there as needed —
the nvermisscall history records losing this file once to a `reset --hard`.

## Next: the address backfill, then revision 7

1. **Pre-wave verification, pay-as-you-go** (decided 2026-07-30, `decisions.md`) — the
   full-list backfill is deferred indefinitely; instead, verify the audience of each wave
   before it drops (Lob Developer $0.05/lookup, no plan). Needs the **live Lob key** plus
   one small piece of work: an **audience-scoped mode on `verify_addresses`** (verify the
   contacts a wave rule resolves, not `--limit N` over arbitrary rows). **Do not run any
   sweep with the test key** — every row comes back canned `undeliverable`, permanently
   (verdicts are never re-asked), which would empty every audience.
2. **Revision 7** of `partner-lead-assignment.md` — twin-row stratum deletion (the grain
   merge just made it possible), plus the four columns the partner report needs
   (`partner_code`, `last_export_at`, `sales_rep_id`, `last_report_at`), the registration
   runbook, and the close feed's phase home.
3. Then partner Phases 1–4, with the partner report (RA/RB) riding along.

## Environment (local dev)

- Local Postgres `mailengine_dev` on **localhost:5432**, roles `me_user` / `me_user_ro`.
  No Docker. `make migrate` applies migrations **and then the swap** via
  `migrate_grain --ensure-swapped`. `make run` → **http://127.0.0.1:8001**; no dotenv
  loader — make targets source `.env`. Running a module directly needs
  `set -a; . ./.env; set +a` (and `PYTHONPATH=.`).
- ⚠️ **`make test` AND `make e2e` TRUNCATE `mailengine_dev`.** But `clean_db`
  truncates at test START, so the LAST test's fixtures survive the suite — **truncate
  again before re-ingesting** (2026-08-01: a straight re-ingest landed at 100,448,
  four leftover fixture contacts over the canonical 100,444). Re-ingest (~50s):
  `load_list('../ingestion-app-1/cslb-all.csv', source='cslb-ca')` then
  `load_list('../ingestion-app-1/fbn-ca-2026.csv', source='fbn-ca-2026')` → **100,444
  contacts**, not 102,431. Run the suite FIRST and re-ingest after, not the reverse.
- ⚠️ **`cslb-all.csv` was regenerated 2026-07-29** through the adapter, because the old
  file predated the `trades` column and ingesting it gave every row an empty `trades` —
  which silently matches no trade audience. The pre-`trades` file is kept beside it as
  `cslb-all.csv.pre-trades.bak`. Regenerate with
  `uv run python -m intake.cslb_ca ../ingestion-app-1/MasterLicenseData.csv -o <out>`
  (84,072 rows).
- ⚠️ **A killed ingest leaves the tables bloated, and the next ingest crawls.** Measured
  2026-07-29: a re-ingest that normally takes **~48s** took **>10 minutes** after an
  earlier run was killed mid-transaction. The rollback leaves no dead tuples (autovacuum
  clears them) but does NOT release the pages — `contacts`/`intake_cslb_ca` sat at
  30 MB/45 MB with zero live rows. The remedy is the documented one: drop/recreate
  `mailengine_dev` → `make migrate` → re-ingest (back to 48s, tables at 64 kB/56 kB). Do
  not just retry the ingest — it gets slower each time.
- ⚠️ `marketing/ingestion-app-1/` is **131 MB and versioned nowhere** — it holds
  `cslb-all.csv` and `MasterLicenseData.csv`, the only copies of the source data.
- This cluster's `template1` carries a **collation-version mismatch**, so anything that
  creates a database must use `template template0` (the swap-guard fixture does).

## Open / undecided (carryover)

- **Activation table has NO writer** (TD-2) — unchanged. The grain preflight checked it and
  **passed**: production had 0 activation rows, so none belonged to a merging contact.
- **Q10 close-visibility is the main-app ↔ marketing interface**, and it is the one
  direction that still needs building. **A contract now exists:**
  `nmc-close-feed-contract.md` (**RATIFIED** 2026-07-29) — **mail-engine reads the Medusa
  DB read-only** and consumes closes as a `ResponseFeed`; the main app writes no code, owing
  only a `select`-only role (**which does not exist yet**) and a promise not to rename the
  columns. Accepted cost is **TD-12**. One binding open question remains inside it (§7,
  double-counting against the PostHog inflow). Partner identity does NOT: partners are created
  manually in both systems (decided 2026-07-29, `decisions.md`), so no provisioning or
  sync is needed. But the spine still cannot see a partner-driven close, and until it can,
  a closed customer expires back into the assignable pool and partner #2 cold-calls a
  paying subscriber. Must be decided before the first partner close. A nullable
  `sales_rep_id` on mail-engine's `partners` row is free while migration `0009` is
  unwritten — an input to revision 7.
- **Partner reporting is decided: emailed report, no portal** (2026-07-29,
  `decisions.md`). Rides partner Phase 3's `Sender` (which is also TD-10's fix), so the
  net-new is a composer + schedule. The HOLDINGS half (batch, remaining, expiry) ships with Phase 3;
  earnings wait on Q10. Not a performance report — the spine cannot see effort.
- **Q6 counsel hour** — queued behind the grain work.
- **Live Lob key rotation (TD-9)** — still advised, still pending.
- **Lob AV plan purchase — RESOLVED as "don't buy" (2026-07-30, `decisions.md`):**
  pay-as-you-go verify-what-you-mail (Developer $0.05/lookup, no plan, no base fee).
  **TD-11** demoted from time-sensitive; its checkout questions reopen only if a
  full-list backfill ever becomes worth doing (multi-state scale). Vendor stays Lob —
  USPS-direct is batch-unusable since 2026 (60 req/hr + licensing), Google's caching
  terms conflict with §5 snapshot semantics, Smarty saves less than a swap costs today.
- **`partner-lead-assignment.md` rev 6 + its impl plan are APPROVED** (`21ca9c5`), still
  sequenced after this migration; revision 7 (twin-row stratum deletion) follows it, and
  migrations `0009`/`0010` follow `0008`.

## Watch-outs (carryover)

- Lob has **no `postcard.delivered`** event: `processed_for_delivery` is the proxy;
  tracking fires in the **live** env only.
- Proof PDFs render **asynchronously** — refresh the embed; the e2e polls for `%PDF`.
- `.env` address values must be quoted (spaces break `make run` sourcing).
- `config/seeds.json` holds a **real address** — gitignored, never commit it.
- FBN rows have **zero phones** — excluded from everything voice and from the
  phone-merge. The grain merge groups **CSLB rows only**.
- Both defects found while coding Phase 2 (a `GROUP BY` error, a test asserting a scenario
  it didn't construct) surfaced by **running** the thing, not by reading it — as did both
  stale-CSV bugs above. The suite is the check; reading is not.
