# The database plan — what the chatbox adds, and in what order

*The database changes the five flows call for (`list-flow.md`, `card-flow.md`,
`landing-flow.md`, `report-flow.md`, `chat-flow.md`), gathered into one plan. This is a
plan, not a description of built code: no migration here has been written or applied.*

**Status: the plan and its order were approved by the operator on 2026-12-10. Each
migration is still approved on its own, as exact SQL, before it is written.**

**Superseded in part, 2026-12-12.** The operator's design review (`decisions.md`,
that date) decided that nothing is shared between customers. Three statements below
no longer hold: "additive only: `contacts`, the do-not-contact marks, the tombstones
are not touched" (they gain a business, implementation plan stage 12); "a list as a
selection of contacts" from data held once (each business has its own contacts); and
the row that leaves "keeping one business's do-not-contact marks apart from
another's" to the third phase (it is stage 12, before the first real mailing). The
migrations from 0020 on are in `implementation-plan.md` §10.

Also overtaken, and left below as the record of 2026-12-10: "a development database
only" (0020 on are also applied to `mailengine_campaign`); the risk "whether the
chatbox shares the production database with the partner system" (it does not: the old
data is not migrated and the calling program ends); "the third phase (PRD §10)" (the
phases are now PRD §11); the current-state file as a file the guide writes (replaced
by the brief and the log); and "where a do-not-contact change's approval is recorded:
not designed" (it is a row in the campaign's log, plan 14.1 and 15.3). How readers
respond is still one of three (a page, a call, or both); a call with no offer code is
the `call` mode with a card that carries none.

**The chatbox has its own development database: `mailengine_chatbox_dev`** (operator
decision, 2026-12-10). It was created that day from this branch's migrations.

Why: `mailengine_dev` turned out to hold migrations **0014 to 0022** of the
`contact-engine` branch (`0014.intake-rep` through `0022.vouches`). This branch and
`main` both stop at 0013, so "0014" looked free and was not, in the database this
branch's settings point at. A design still being worked out is kept away from a
database another branch relies on.

| Migration | State |
|---|---|
| 0014 — the business and the campaign | **Applied to `mailengine_chatbox_dev` on 2026-12-10.** Nothing writes to it yet. |
| 0015 to 0019 | Not written |

What follows from having two databases:

- **The numbers here are this branch's own.** `0014.business-and-campaign` and
  `contact-engine`'s `0014.intake-rep` share a number and nothing else. If the two
  branches ever meet in one database, one line of numbers has to move.
- **The settings file still points at `mailengine_dev`.** One checkout serves every
  branch, so its `.env` is shared with `contact-engine` and was left alone. Until that
  is settled, anything run for the chatbox names its database explicitly.
- **The new database holds no contacts.** Loading the lists into it is a separate
  step, approved on its own.
- **The test suite is unaffected.** It builds `mailengine_test` from this branch's
  migrations, as before.

---

## The rules for every migration here

- **Additive only.** No existing table changes its meaning. `contacts`, the
  do-not-contact marks, the tombstones, and the partner assignment tables are not
  touched.
- **One migration for each piece of work, written with the code that fills it.** A
  table nothing writes to is a table a later reader will trust (`technical-debt.md`,
  TD-2). If the work stalls, the honest state is to take the migration back out.
- **In the order the first real campaign needs them.** The first phase is done when one
  real campaign has run (PRD §9), so that is the order of building.
- **A development database only.** These are written on `dm-chatbox` and reach
  `mailengine_chatbox_dev`. What production is at
  was last recorded on `main` as 0013 (2026-09-13) and has not been checked since.
  Whether and when any of this reaches production is a separate decision each time.
- **The word "owner" is not used for new tables.** `contacts.owner_id` already means
  the sales partner who holds a contact. The PRD's owner is a **business** here.
- **Before each is written, `main` is checked** for a migration with the same number.

## What needs no database change

| Need | Where it lives | Why no change |
|---|---|---|
| The landing page's content | Inside the card's `creative` data, beside `front` and `back` | The printer's client reads only the fields it knows. The page is then frozen and fingerprinted with the card by the approval code that exists, which is the rule in `landing-flow.md`, step 6. |
| The offer code for a call-only campaign | The same place | It belongs to a card version, and is frozen with it |
| What each design choice rests on; an overrule | The card's `variant.json` | Already kept there |
| The campaign's current-state file; the business's file | Files in the campaign's folder | FR-10 |
| The two reports | Pages in the campaign's folder | `report-flow.md`, step 7 |
| The card's code in the address path, not after a question mark | — | The code itself does not change |
| A form sent from a page, as a kind of event | The event vocabulary in code (`domain/taxonomy.py`) | Event types are text in the database; the closed list is in code |
| "Don't mail me again" | The existing do-not-contact mark, written by the existing verb | Only the way in is new |

## The migrations, in order

### 0014 — the business and the campaign

Nothing groups a card and its mailings into a campaign today. Everything else hangs
from this.

- **`businesses`**: the name, the landing-page name (the part before the shared domain;
  no two alike), phone, web address, licence number, town.
- **`campaigns`**: the business, a name, a status (draft, active, ended), the question,
  how readers respond (a page, a call, or both), what a customer is worth, and the
  campaign's folder.
- **A campaign link on `waves` and on `variants`**, empty for everything that exists
  today.

Written with: creating a business and a campaign; a mailing and a card made inside a
campaign.

### 0015 — signing in

- **`users`**: the email addresses that are allowed in.
- **`login_links`**: a link's fingerprint, whose it is, when it stops working, when it
  was used.
- **`sessions`**: a signed-in browser's fingerprint, whose it is, when it ends, whether
  it was signed out.

Only fingerprints are kept, never the link or the browser's secret itself, as with the
partners' upload tokens. These three tables are closed to the read-only database role,
which can otherwise read every table.

Written with: the sign-in page, the emailed link, and the check on every page.

### 0016 — the conversation

- **`campaign_messages`**: each thing said in a campaign's conversation, in order, as
  the owner saw it.

Kept in the database and not as files: the order is certain, two browser tabs cannot
overwrite each other, and it is covered by the database backup.

Written with: the chat page.

### 0017 — the landing page's responses

- **A new source of events, `landing`**, beside the printer and the analytics service.
- **`leads`**: the name, the phone number, the message if there is one, the time, the
  card it came from, and the campaign.

Written with: serving a landing page, recording its visits and taps, the form, and the
email to the owner.

### 0018 — the owner's counts

- **`mailing_counts`**: for a mailing and a card version, what the owner reported and
  when: callers who gave the offer code, customers won, and what they were worth.
- **A reading date on `waves`**.

Written with: the two reports.

### 0019 — lists from the open directory

- **A record of fetches**: the source, its release, the criteria, the date, the count,
  the file.
- **An intake table for the new source.** A record set aside before loading has no row;
  it is kept in a file beside the fetched file, and the counts by reason are kept on
  the list.
- **`lists` and `list_members`**: a list as a selection of contacts, with the business
  it belongs to.

Written with: the list flow's fetch, convert, clean, and select steps.

**Why this was last, and no longer is.** This plan first assumed the operator's own
campaign could mail the contractors already held. The operator's rule of 2026-12-10
reversed that: the first campaign starts from an empty system, so the list tables are
built in stage 4. The shape of this intake table still depends on how good the
directory is, which `list-flow.md` says is to be measured before it is relied on.

## Left out on purpose

| Not planned | Why | When it comes back |
|---|---|---|
| A table of readouts | A readout is a page in the folder, and its numbers can be worked out again | If "a readout is never rewritten" turns out to need a stored record |
| ~~A table of background jobs~~ | Now planned: `campaign_jobs`, with the list tables | — |
| Where a do-not-contact change's approval is recorded | Not designed | Before one is offered to the guide. (A paid address check is now recorded on its `campaign_jobs` row: who approved, how many, the cost.) |
| Keeping one business's do-not-contact marks apart from another's | One business in the first phase | The third phase (PRD §10) |
| How long a lead is kept | No rule yet | Before 0017 reaches production |

## Risks

- **Three branches, two lines of numbers.** See the note at the top. Before each
  migration is written, the database it will be applied to is checked, not only the
  branches.
- **Whether the chatbox shares the production database with the partner system** is not
  decided. It decides how any of this is released.
- **Leads are personal data,** and so are the email addresses in `users`.
- **A campaign link that stays empty.** Mailings and cards made the old way have no
  campaign. Every reader of the link must expect that.

## To settle before a particular migration

1. **Before 0018: the reading date.** `report-flow.md` defaults it to four weeks, before
   the next mailing. `list-flow.md` says responses to a mailing to businesses can keep
   arriving for six to eight weeks, and that a cycle is read after the rest has begun.
   The two must agree.
2. **Before 0017:** how long a lead is kept.
3. **Before 0019:** the directory measured against the California licence list.
4. **Before any of them reaches production:** which database the chatbox runs on.

## Renumbered 2026-12-10

The numbers above were placeholders in the order the tables were designed. The
implementation plan (§4) gives the build order, which is the order they are applied:

| # | Adds | Above as |
|---|---|---|
| 0014 | The business and the campaign (applied) | 0014 |
| 0015 | The conversation: `campaign_messages`, holding both what the owner saw and the model's own record of each turn; `campaigns.fit_warning` | 0016 |
| 0016 | Lists from the open directory, and `campaign_jobs` | 0019 |
| 0017 | The landing page's responses; `businesses.lead_email` | 0017 |
| 0018 | `waves.read_on` | part of 0018 |
| 0019 | Signing in | 0015 |
| 0025 | The owner's counts: `mailing_counts` (0020 to 0024 were taken by the stages added on 2026-12-12; `implementation-plan.md` §4) | 0018 |
