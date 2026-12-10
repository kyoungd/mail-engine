# The chat flow — the page the owner works in

*How the conversation page works. This is a design to work out, not a description of
built code. The PRD's FR-1 is the requirement, with SR-1 to SR-4; this is how they are
met. The work the guide does inside the conversation is in the other flows:
`list-flow.md`, `card-flow.md`, `landing-flow.md`, and `report-flow.md`.*

**Status, 2026-12-10.** Decided by the operator: one conversation per campaign;
approval by a button; Anthropic's models first, with other AI providers added later;
sign-in by an emailed link.

---

## The page

```
┌──────────────────────────────────────────────────────────────────────┐
│ fit check ─ hypothesis ─ list ─ [card] ─ page ─ approval ─ mailed ─ readout │
├───────────────────────────────┬──────────────────────────────────────┤
│                               │                                      │
│  The conversation             │  What the guide is talking about     │
│                               │                                      │
│  The guide leads. Replies     │  One thing at a time: a list sample, │
│  appear as they are written.  │  the card at true size, the landing  │
│                               │  page, the approval, a report.       │
│                               │                                      │
│  [ the owner types here ]     │  [ earlier items can be reopened ]   │
└───────────────────────────────┴──────────────────────────────────────┘
```

| Part | What it is for |
|---|---|
| **The conversation** | The way in (FR-1). The guide asks, proposes the next step, does it, and shows the result. While it works, the owner sees what it is doing in a few words. |
| **The pane beside it** | Shows what the guide is talking about. The guide changes what is shown; the owner can reopen anything shown earlier. |
| **The strip above** | Where the campaign stands: the steps in order, with the present one marked. It shows position and no numbers, so that it does not become a dashboard. |

There is one other page: a list of the owner's campaigns, with a way to start a new
one.

## Three rules that hold throughout

- **The guide acts only through the service functions the pages use** (SR-2). The
  conversation and the pages cannot disagree, because there is one way to do each thing.
- **Anything that spends money or cannot be undone needs the owner's hand,** not the
  guide's judgment (SR-3).
- **The guide is one voice.** The designer and the page builder work behind it; the
  owner does not talk to them.

---

## 1. One conversation per campaign  *(decided)*

**A campaign is one question and everything that answers it:** the hypothesis, the
list, the card, the landing page if there is one, and all its mailings. With the
default cycle that is three mailings four weeks apart, so a campaign runs for months.

Each campaign has one conversation, and the owner returns to it.

| When | What happens in the same conversation |
|---|---|
| Day 1 | The owner starts a campaign. The fit check, the hypothesis, the list, and the card are worked out. |
| Day 3 | The owner comes back, sees everything said before, and approves the mailing. |
| Week 4 | The guide reports what happened and proposes the second mailing. |
| Week 12 | The readout. |

A second question, such as a different offer from the same business, is a second
campaign with its own conversation.

Why not the other two ways:

- **One endless conversation for everything** mixes two offers after a few months, and
  "make the headline bigger" no longer says which card.
- **A new conversation at every visit** makes the owner explain again where things
  stand, and ties nothing to the mailing it was about.

### What the owner sees and what the guide is given

These are different.

- **The owner always sees the whole conversation.**
- **The guide is not handed months of conversation at every visit.** That would be slow
  and costly. It keeps a short current-state file for the campaign (FR-10): the
  question, what was decided, what is waiting, and the next step. It reads that file
  first and updates it last.
- **A sitting is one model conversation.** Within a sitting the model's own record of
  its turns is kept and sent back unchanged, as the provider requires. A sitting ends
  when the owner says they are done, or after some hours idle; the current-state file
  is then written, at the latest when the owner next returns. A new sitting starts
  from that file.

### What carries from one campaign to the next

A second short file is kept for the business as a whole, and the guide reads it too:

- the business's details: name, phone, web address, licence number, town,
- what earlier campaigns taught, one or two lines each.

This is what lets each campaign teach the next (PRD goal 5) and keeps the same question
from being paid for twice.

### Before there is a campaign

Starting a conversation starts a draft campaign. If the fit check says mail will not
pay and the owner stops there, the draft is kept with that advice in it.

### What is kept

For each campaign: the conversation as the owner saw it and, beside each turn, the
model's own record of it; the current-state file; and everything the guide made. For the business: its own file.

## 2. What the guide can do

Every action the guide can take is a service function, of one of three kinds.

| Kind | Examples | Rule |
|---|---|---|
| **Look** | Count a list; read a result; show a card | Free. No permission needed. |
| **Make** | Draft a card; build a page; prepare a list | Free. Nothing leaves the building and nothing is spent. |
| **Spend, or cannot be undone** | A paid address check; sending to the printer; changing a do-not-contact mark | The guide can only ask. The owner decides (step 3). |

Which kind a function is, is fixed in code. The guide cannot reclassify one.

The designer and the page builder are called the same way as any other function. Each
has its own instructions (`card-design-rules.md`, `page-design-rules.md`) and returns
its work and its reasoning to the guide.

## 3. Approval is a button  *(decided)*

When the guide wants to do something of the third kind, the pane shows the approval:
the exact audience, the artwork, and the cost, with a button.

- **The owner approves by pressing the button, not by typing "yes".** The guide has no
  way to press it.
- **Code checks that what is sent is what was shown.** If the audience or the artwork
  changed after the approval was shown, the approval is refused and shown again. The
  existing approval screen already works this way.
- **Why not a typed yes.** "Yes, but make the headline bigger first" must not send a
  mailing. And the guide reads things it did not write: a downloaded list, a web page
  it searched. Text inside those must never be able to approve anything.

## 4. Long jobs

Fetching a list or waiting for the printer's proof can take minutes. These run apart
from the conversation. The guide says the job has started; the owner can keep talking
or leave; the result is there when they come back, and the guide picks it up.

## 5. When something goes wrong

| What happens | What the owner sees |
|---|---|
| A function refuses (a card the checker refuses, a list that is resting) | The guide says what was refused and why, in plain words |
| The model cannot be reached | The conversation says so. Everything already made is still there; nothing is lost and nothing was sent. |
| The guide is unsure what the owner meant | It asks. It does not guess at anything of the third kind. |

## 6. The model behind the guide  *(decided)*

**Anthropic's models first. Other AI providers are added later.**

- **The model sits behind one interface of our own.** The conversation loop, the
  functions, and the approval do not know which provider is answering. Adding a
  provider means writing one more adapter, not changing the loop.
- **The loop runs on our server.** The guide needs the shared database, the shared
  files (SR-1), and an approval that code controls. A provider's hosted agent service
  would run the loop elsewhere and charge for the time on top of use; it is not used.
- **The interface is kept small:** send the conversation and the list of functions; get
  back words as they are written, and requests to call a function. What only one
  provider offers stays inside that provider's adapter.
- **The same interface serves all three roles:** the guide, the designer, and the page
  builder.
- **The first adapter** uses Anthropic's own library, with one model for all three
  roles to begin with. Using a cheaper model for some roles is a later choice, made
  after the first campaign shows what a conversation costs.

Providers do not behave alike. A second provider is checked against the same
conversations before it is trusted with an owner: the rules files were written and
tried against the first.

## 7. Login  *(decided)*

The site has no login today, and SR-4 requires one. **The owner signs in with their
email address and a link sent to it. There is no password.**

1. The owner enters their email address.
2. If the address is one that is allowed in, a link is emailed to it. The page says
   the same thing whether or not it was, so it cannot be used to find out who has
   access.
3. The link works once and for a short time. Opening it signs that browser in.
4. The browser stays signed in for a set period, and the owner can sign out.

In the first phase the only addresses allowed in are the operator's. Nobody can sign
themselves up. Accounts for other owners, and keeping one owner's campaigns apart from
another's, belong to the third phase (PRD §10).

The link is sent by the email sender the system already has. If email cannot be sent,
nobody can sign in; a browser already signed in keeps working.

The public landing pages are not behind the login and answer on a different domain
(`landing-flow.md`, step 6).

---

## What exists and what is new

| Part | Exists today | New |
|---|---|---|
| The page | Separate pages for lists, cards, mailings, approvals | The conversation; the pane beside it; the strip |
| One conversation per campaign | — | The campaign; its folder; its current-state file; the kept conversation; the business's file; drafts |
| What the guide can do | The service functions, each already the only way to do its job | The three kinds, fixed in code; the functions offered to the guide |
| Approval | The approval screen and its check that nothing changed since it was shown | The approval inside the pane; the guide's request for one |
| Long jobs | Jobs run by hand or on a schedule | Jobs started from the conversation, and their results picked up |
| The model | An empty interface for one-off text (`ai/client.py`) | The interface for a conversation with functions; the Anthropic adapter; the loop |
| Login | A password on one action (sending); an email sender | The emailed link; the list of addresses allowed in; staying signed in |

## What this changes elsewhere

- **A new dependency:** Anthropic's library. The repository's rule is that a dependency
  is not added without the operator's agreement.
- **A campaign does not exist in the database.** Mailings and cards do; nothing groups
  them into a campaign with a question, a folder, and a conversation. That is a
  database change, planned and approved on its own.
- **The conversation must be kept somewhere.** Also a database change, or files in the
  campaign folder.
- **Sign-in links and signed-in browsers must be kept somewhere,** so that a link works
  only once and a sign-out is honoured. Also a database change.

## Open questions

1. **What a conversation costs.** Unmeasured. The first campaign is the measurement.
2. **How much of an old conversation the guide is given** beyond the current-state
   file: none, the last sitting, or a summary.
3. **What the owner can do without the guide.** If the model cannot be reached, can an
   approval that is already showing still be pressed? Probably yes; undecided.
4. **Two sittings at once** on one campaign, in two browser tabs.
5. **Searching the web** for list sources (FR-3): through the provider's own search or
   our own. It decides how much of that feature moves when a provider is added.
6. **What the guide says about itself** when asked which AI it is.
7. **How long a sign-in link works, and how long a browser stays signed in.** Not
   chosen.
8. **Where the secret for the provider is kept.** With the other secrets, outside every
   repository; the name of the setting is to be chosen.
