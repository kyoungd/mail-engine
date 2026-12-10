# The implementation plan — from an empty system to one real campaign

*The order in which the chatbox is built. The design is in the five flow documents and
`use-cases.md`; the database changes are in `database-plan.md`. Where this plan and a
design document disagree, stop and ask; do not settle it silently.*

**Status: the stage order was approved by the operator on 2026-12-10,** along with the
rule below and its reach: the list, the landing page, and signing in are all built
before the first mailing. Each stage's tests, and each database change, live key, and
real mailing, are still approved on their own.

---

## The rule the operator set

> "Assume that I have nothing. I need to go through all the system. And that is how it
> should be for testing."

The first campaign is the operator's own, and it starts from an empty system. Nothing
already held is used as a shortcut:

| Not used | What is used instead |
|---|---|
| The contractors already in the other database | A list built from the open directory, through the whole list flow |
| The existing landing site and its analytics | A landing page built and served by this system |
| Working on the operator's own machine without signing in | The emailed sign-in link |

So the first campaign is `use-cases.md` from step 1 to step 32, and the first mailing
cannot go out until every part of the first day exists. This is the test of the system:
the operator meets it as a new owner would.

It follows that `mailengine_chatbox_dev` stays empty of the held contacts. No list is
loaded into it by hand.

## How every stage is built

- **The service functions first, tested without the AI.** The guide can only call
  service functions (SR-2), so each is proven offline before the guide is given it.
- **One approval of the tests for each stage,** then code until they pass. A database
  change, a live key, real contact data, and a real mailing are each approved on their
  own, every time. (`CLAUDE.md`, the risk tiers.)
- **A migration is written with the code that fills it,** and gets the next free number
  on this branch when it is written. The numbers in `database-plan.md` were given in a
  different order and are placeholders.
- **The loop is tested with a fake model that follows a script.** No test in the
  ordinary suite calls a real model.
- **Conversations with the real model are a separate tier, not run by default,**
  because each run costs money. The operator runs them, as with the integration tier.
- **`use-cases.md` is the end-to-end test.** Each of its three cases becomes one
  journey, run with the fake model and a fake printer.

## The stages

### 0. Before any code (the operator's)

| Needed | For | Blocks |
|---|---|---|
| A credential for Anthropic's models, kept with the other secrets | The guide | Stage 3 |
| Where the public pages are served from, and the shared domain | The landing page | Stage 6 |
| A printer key for real mail, rotated (`technical-debt.md`, TD-9) | The first mailing | Stage 9 |
| How this branch's settings name its own database, when one checkout and one `.env` serve every branch | Running the site | Stage 3 |
| The virtual environment repaired after the folder moved | `make test` | Convenience; the tests can be run another way meanwhile |

### 1. The campaign 🟡

Create a business and a campaign; the campaign's folder and its current-state file; the
business's own file; attaching a card and a mailing to a campaign. Migration 0014 is
already applied.

### 2. The card, without the AI 🟡

The starting layouts. Loading a card's folder into the database through the checker.
The checker's change for a call-only card (an offer code in place of a web address);
this changes a test that was approved and is shown again. A QR code on the card; how it
is made is not yet known.

### 3. The model and a thin chat 🟡 + one migration + one new dependency

The interface for a model, with a fake for tests. The Anthropic adapter. The loop. The
three kinds of function, fixed in code. The conversation kept in the database. A chat
page that can do one thing: design a card with the designer.

This comes early on purpose. The largest unknowns are whether the guide and the
designer advise well and what a conversation costs, and this is the first point at
which either can be seen.

### 4. The list 🟡 + one migration

The whole list flow from an empty database: the questions, the criteria, the preview
and count, the record of fetches, the fetch, the new source's adapter and intake table,
the load, the set-aside reasons, the list as a selection, and the address check behind
its own approval.

Before the intake table is designed, the directory is measured against the California
licence list, as `list-flow.md` requires. That measurement reads the licence file kept
beside the repository; it does not load it.

### 5. The cycle and the approval 🟡

A mailing made inside a campaign from a list and a card. The calendar of three
mailings. Who is left out of the second and third. The approval in the pane, with its
check that what is sent is what was shown. The owner's own card on each mailing.

### 6. The landing page 🔴 in two places

Public pages on their own hostname. The standard page. A visit, a tap, and a form
recorded against the card. The lead, and the email to the owner. "Don't mail me again."
The page frozen with the card. The page builder.

Two parts are in the most controlled tier: the migration (the lead, and our own page as
a source of events), and a new way, from a public page, to write the do-not-contact
mark.

### 7. Signing in + one migration

The emailed link, the addresses allowed in, staying signed in, signing out. Every page
of the site behind it; the public landing pages outside it.

### 8. The guide's whole first day 🟡

The guide's instructions, the designer's, and the page builder's. Every function from
stages 1 to 7 offered to the guide in its kind. The fit check and the hypothesis. The
strip above the conversation and the pane beside it. Long jobs run apart from the
conversation.

Done when use case 1, steps 1 to 22, runs end to end with the fake model and the fake
printer.

### 9. The first real mailing 🔴

1. **A rehearsal of all three use cases** on the printer's test key, with the real
   model. Nothing prints and nothing is mailed.
2. **The operator runs their own campaign,** from signing in to pressing the button.
   This is the first time real money is spent.

### 10. The reports 🟡 + one migration

The owner's counts. What happened. The verdict and the one-more-or-one-fewer test. The
running total across mailings. The two pages and their charts.

This is built while the first mailing is in the post. It has a deadline: the first
readout is due before the second mailing, four weeks after the first.

### 11. The end of a campaign 🟡

The ended-offer page. The line in the business's file. The list's rest. Export of
everything that is the owner's.

Also built during the wait. Needed by the sixteenth week.

## What the wait is for

A campaign takes about sixteen weeks from the first mailing to the final readout.
Stages 10 and 11 are built in that time. Nothing else can be: the operator's rule puts
everything a new owner meets on the first day ahead of the first mailing.

## What is not in this plan

| Not planned | Why |
|---|---|
| Dates | No basis for an estimate |
| A second AI provider | Later (PRD SR-6); the interface in stage 3 is what makes it possible |
| A second source of lists | One at a time (PRD FR-3) |
| Accounts for other owners, payment, keeping owners apart | The third phase (PRD §10) |
| Comparing two cards | The first campaign asks the coarse question only. The design allows it; the test that tells two cards apart is still to be chosen (`report-flow.md`). |
| Letters | Postcards only until a campaign needs one |
| Production | Which database the chatbox runs on in production is not decided |

## Open, and blocking a stage

1. **Stage 2: how a QR code gets onto a card.** Whether the printer adds it or it is
   drawn here, which would need a new dependency.
2. **Stage 4: how good the open directory is.** If the measurement is poor for the
   kind of business the operator wants to mail, the first source is in question.
3. **Stage 6: hosting and the shared domain.**
4. **Stage 9: which of the three use cases the real campaign is.** All three are
   rehearsed; one is run for real.
5. **Starting from nothing means no earlier do-not-mail marks.** A business that asked
   not to be mailed in the past is not known to the new database. Whether any exist,
   and whether they should be carried over, is the operator's call before stage 9.
