# The chat flow — the page the owner works in

*How the conversation page works. This is a design to work out, not a description of
built code. The PRD's FR-1 is the requirement, with SR-1 to SR-4; this is how they are
met. The work the guide does inside the conversation is in the other flows:
`list-flow.md`, `card-flow.md`, `landing-flow.md`, and `report-flow.md`.*

**Status, 2026-12-10.** Decided by the operator: one conversation per campaign;
approval by a button; Anthropic's models first, with other AI providers added later;
sign-in by an emailed link.

**Revised 2026-12-12** after the operator's design review (`decisions.md`, that date).
"The guide" in this document is the marketing agent of the PRD: an independent
contractor the owner talks to, who advises, does the work, and asks for a sign-off.
What changed here: everything is started in the conversation and a message box appears
for exactly three things (§3); the guide's brief is assembled by code (§1); the stored
conversation is in a shape of our own (§6); a model failure is said in the
conversation (§5); the guide emails when something is waiting (§4). Parts marked
*to build* are decided and not yet in the code.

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

### How the strip is decided  *(decided 2026-12-12; plan 13.6 and 13.7)*

The marked step is the first thing not yet done, in the order of the day:

| Step | Done when |
|---|---|
| The question | The question and the way of answering are recorded |
| The list | The campaign has a list |
| The card | A card has been designed and is in the campaign's folder |
| The page | That card has its page. A campaign answered by phone has no such step |
| The plan | The mailings are planned (loading the card is part of this step) |
| Approval | A mailing is being sent or has been sent |
| Mailed | Every mailing has been sent |
| The answer | — |

Three things hold:

- **Once there is a mailing, the mailings decide.** The strip does not go back to a
  making step.
- **A mailing that is being sent counts as mailed,** including one whose sending
  stopped half way: cards are with the printer.
- **The strip moves with the conversation.** It is marked again after every reply of
  the guide and after every button in the pane, without reloading the page.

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
| Week 8 | The third mailing. |
| Week 16 | The readout of the cycle, eight weeks after the third mailing. |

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
  and costly. It is handed a short brief for the campaign (FR-10): the question, what
  was decided, what is approved, what is waiting, and the next step.
- **Code writes the facts in the brief; the guide writes only its notes.** *(decided
  2026-12-12; to build before the second mailing)* The facts are assembled from the
  campaign's log of actions and approvals and from the database, so they cannot be
  misremembered. The guide adds a short notes section at the end of a sitting, and
  every earlier version of the notes is kept. This also keeps the brief short. Today
  the model rewrites the whole file at the close of a sitting, unchecked, and earlier
  versions are lost (`guide/loop.py`, `close_sitting`).
- **A sitting is one model conversation.** Within a sitting the model's own record of
  its turns is kept and sent back unchanged, as the provider requires. A sitting ends
  when the owner says they are done, or after some hours idle; the notes are then
  written, at the latest when the owner next returns. A new sitting starts from the
  brief.

### The log of actions and approvals  *(decided 2026-12-12; to build before the first real mailing)*

One append-only record for each campaign, written by code and by nothing else. A row
is added each time the guide runs a function and each time the owner presses a button:
who, what, when, and for an approval the fingerprint of the exact mailing and its
price. An overrule of the guide's advice is a row. Neither the guide nor a page can
change a row. It is kept simple: one table, no second log, and no page to browse it
until one is wanted.

It sits beside the two records that already exist: the conversation as the owner saw
it, and the system's ordinary error and warning messages.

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
model's own record of it; the log of actions and approvals; the brief and the guide's
notes (which replace the model-written current-state file, plan 16.2); and everything
the guide made. For the business: its own file.

## 2. What the guide can do

Every action the guide can take is a service function, of one of three kinds.

| Kind | Examples | Rule |
|---|---|---|
| **Look** | Count a list; read a result; show a card | Free. No permission needed. |
| **Make** | Draft a card; build a page; prepare a list | Free. Nothing leaves the building and nothing is spent. |
| **Spend, or cannot be undone** | A paid address check; sending to the printer; changing a do-not-contact mark | The guide can only ask. The owner decides (step 3). |

Which kind a function is, is fixed in code. The guide cannot reclassify one.

**Everything is started in the conversation** *(decided 2026-12-12)*. The owner does
not go to a page to build a list, a card, or a landing page; they ask the guide. The
pages show what the guide made and carry the sign-off.

**Six rules about the order of steps are checked by code** *(decided 2026-12-12; to
build before the first real mailing)*, so that they hold when the guide slips. On the
first real day the guide loaded a card without the spoken review. A function refuses
when its rule is not met:

1. No card work before the fit check is recorded, with its warning if the owner went
   past one.
2. No list is fetched before the owner has agreed the kind of business, the area, and
   the monthly amount.
3. No approval is asked for before the proof of that exact card was shown.
4. No approval is asked for before the address check was either done or declined.
5. No approval is asked for before it is decided how readers respond: a page, an offer
   code, or the owner's recorded choice to have neither.
6. Every mailing includes a card to the owner's own address.

Each is checked from the campaign's log and the database. Today code holds one such
rule: a campaign cannot be activated without a question, a response mode, and a
customer worth (`service/campaigns.py`, `_require_ready`). Everything else about the
order of steps, and all tone and advice, stays in the guide's instructions.

The designer and the page builder are called the same way as any other function. Each
has its own instructions (`card-design-rules.md`, `page-design-rules.md`) and returns
its work and its reasoning to the guide.

## 3. Approval is a button  *(decided)*

When the guide wants to do something of the third kind, the pane shows the approval:
the exact audience, the artwork, and the cost, with a button.

- **The owner approves by pressing the button, not by typing "yes".** The guide has no
  way to press it.
- **A message box appears for exactly three things** *(decided 2026-12-12)*: a paid
  address check, approving a mailing, and changing a do-not-contact mark. Anything
  that costs money gets one. Nothing else does: agreeing the list, the card, and the
  page is settled in conversation, and an overruled piece of advice (such as a card
  that cannot be traced) is recorded in the log with no box. Sending an approved
  mailing on its date is the operator's act, by the existing drop button (plan C1);
  the owner's sign-off is the approval.
- **Code checks that what is sent is what was shown.** If the audience or the artwork
  changed after the approval was shown, the approval is refused and shown again. The
  existing approval screen already works this way.
- **What is approved is what prints** *(decided 2026-12-12; to build before the first
  real mailing)*. Today the print step works the audience out again and accepts a
  difference of up to 10% from the approved count, in either direction
  (`service/execution.py`, `DRIFT_TOLERANCE`), and the price is not part of the
  fingerprint. The rule becomes: between approval and printing people may only leave
  the audience (a new do-not-contact mark, an address found undeliverable); nobody is
  added; and the price for each card is part of what is approved, so a changed price
  asks for a fresh approval. The price shown is the printer's and the address check's
  actual charge.
- **Recording a request not to be mailed** has no function offered to the guide
  today. It is to be built before the first real mailing (plan 15.3): the guide can
  ask, the pane shows the business and a button, and the owner presses it. A mark is
  only ever added; nothing removes one.
- **One thing is typed outside the conversation:** the address the owner's leads are
  emailed to, a form field on the campaign page. The guide reads text it did not
  write, so it must never be able to set where leads go.
- **Why not a typed yes.** "Yes, but make the headline bigger first" must not send a
  mailing. And the guide reads things it did not write: a downloaded list, a web page
  it searched. Text inside those must never be able to approve anything.

### What approval freezes  *(decided 2026-12-12; plan 13.4 and 13.5)*

A card in the post cannot be changed, so nothing it leads to may change under it.
Once any mailing is approved:

| Frozen | Belongs to | Why |
|---|---|---|
| The card and its page | The mailing | The approval's fingerprint covers them |
| The business's name | The business | The landing page is titled and signed with it |
| The phone number | The business | It is printed on the card and shown on the page |
| The page name | The business | It is the address printed on the card |
| The way of answering (page, phone, both) | The campaign | It decides what the card tells the reader to do |

The guide is refused in words and says so. A different way of answering is a new
campaign. Before any approval the name can be changed, but never to a blank and never
to a name another business holds.

## 4. Long jobs

Fetching a list or waiting for the printer's proof can take minutes. These run apart
from the conversation. The guide says the job has started; the owner can keep talking
or leave; the result is there when they come back, and the guide picks it up.

**The guide reaches out** *(decided 2026-12-12; to build before the second mailing)*.
A campaign runs for months, and the second mailing is due four weeks after the first.
When a sign-off is waiting or a report is ready, the guide emails the owner a short
note with a link, using the email sender the system already has. The note about a
report asks for the owner's counts. Nothing else is sent.

## 5. When something goes wrong

| What happens | What the owner sees |
|---|---|
| A function refuses (a card the checker refuses, a list that is resting) | The guide says what was refused and why, in plain words |
| The model cannot be reached, declines, or is cut off | The conversation says so. Everything already made is still there; nothing is lost and nothing was sent. A sign-off that is already showing can still be pressed, because the buttons do not need the model. Built in step 13.1. This holds for a failure inside the designer or the page builder too, and "Done for today" pressed while the model is down returns to the page with the sitting left open. |
| The guide is unsure what the owner meant | It asks. It does not guess at anything of the third kind. |

## 6. The model behind the guide  *(decided)*

**Anthropic's models first. Other AI providers are added later.**

- **The model sits behind one interface of our own.** The conversation loop, the
  functions, and the approval do not know which provider is answering. Adding a
  provider means writing one more adapter, not changing the loop.
- **The loop runs on our server.** The guide needs the database, the campaign's
  files, and an approval that code controls. A provider's hosted agent service
  would run the loop elsewhere and charge for the time on top of use; it is not used.
- **The interface is kept small:** send the conversation and the list of functions; get
  back words as they are written, and requests to call a function. What only one
  provider offers stays inside that provider's adapter.
- **The stored conversation is in a shape of our own** *(decided 2026-12-12; to build
  before the second mailing)*. The operator's rule: no lock-in, and a neutral shape
  costs little to design now. Each turn is stored as words, a request to call a
  function, or a function's result. The provider's original is kept beside it only so
  that a sitting can continue with the same provider. Any provider can then take up
  any campaign at its next sitting. Today each guide turn is stored in the provider's
  own shape (`campaign_messages.blocks`), and one tool setting exists only for an
  Anthropic limit. Only the Anthropic adapter is tested to begin with.
- **What the guide costs is saved** *(decided 2026-12-12; to build before the first
  real mailing)*: the usage of every turn, totalled for each campaign, visible to the
  operator. Today it is counted and sent to the browser and not kept.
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

Through the first two phases the only addresses allowed in are the operator's. Nobody
can sign themselves up, and the owner of the second business is shown proofs and
reports through the operator. Accounts for other owners belong to the third phase (PRD
§11).

**Keeping one customer's data apart from another's is not a third-phase item**
*(decided 2026-12-12)*. The data is separated before the first real mailing (PRD
SR-1). What waits for the third phase is tying a signed-in person to their own
business: today a user has an id and an email and no link to a business, so any
signed-in user can open any campaign. That is safe only while the operator is the one
person who signs in.

The link is sent by the email sender the system already has. If email cannot be sent,
nobody can sign in; a browser already signed in keeps working.

The public landing pages are not behind the login and answer on a different domain
(`landing-flow.md`, step 6).

---

## What exists and what is new

| Part | Exists today | New |
|---|---|---|
| The page | Separate pages for lists, cards, mailings, approvals | The conversation; the pane beside it; the strip |
| One conversation per campaign | — | The campaign; its folder; its current-state file (to be replaced by the brief and the log); the kept conversation; the business's file; drafts |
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
2. **How much of an old conversation the guide is given.** Settled 2026-12-12: the
   brief assembled by code and the guide's short notes; no earlier sitting.
3. **What the owner can do without the guide.** Settled 2026-12-12: a sign-off that is
   already showing can still be pressed. Nothing else is done without the guide,
   because everything is started in the conversation.
4. **Two sittings at once** on one campaign, in two browser tabs. Handled: one turn at
   a time for each campaign, and a second is told the guide is busy. Still to fix: the
   "done for today" button closes a sitting without taking that lock, so it can race a
   turn in progress (to build before the first real mailing).
5. **Searching the web** for list sources. No longer planned: the PRD's FR-3 adds
   sources one at a time (2026-12-12).
6. **What the guide says about itself** when asked which AI it is.
7. **How long a sign-in link works, and how long a browser stays signed in.** Settled
   when sign-in was built (plan 7.2): 15 minutes, and 30 days.
8. **Where the secret for the provider is kept.** With the other secrets, outside every
   repository; the name of the setting is to be chosen.
