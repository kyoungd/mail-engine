# PRD — the marketing agent for small companies

*An AI agent that runs a small company's direct mail the way a careful contractor
would: it advises, does the work at each step, and asks for a sign-off before anything
is spent.*

*Rewritten 2026-12-12 after the operator's design review. The decisions and their
reasons are in `decisions.md` under that date. Where a flow document disagrees with
this one, this one is right.*

---

## 1. Problem

Direct mail works. Whether it works for one particular business is a different question,
and most small businesses never find out.

Direct mail has many dos and don'ts. The people who know them have a direct marketing
background, and their help costs money: a company spending $1,000 a month on mail
cannot pay $500 a month for a consultant. So the owner does it alone. An owner who
knows direct marketing does fine. One who does not wastes money on mistakes that were
avoidable: a list that was never cleaned, a card with no clear offer, one mailing and
then silence, no way to tell whether anything came of it.

Getting a mailing list is a large part of the work and, bought from a list vendor, a
large part of the cost. For most small businesses it should not be: much of the data is
public, and what made it costly was the work of finding and organizing it.

## 2. Product thesis

**The product is a marketing agent, not a dashboard.** It works as an independent
contractor does for a client: the owner talks to it, it advises, it does the job, and
it asks the owner to sign off before anything is launched.

```
The owner says what they sell and who they want to reach
        │
        ▼
The agent advises, builds the list, designs the card and the page, and proposes a mailing
        │
        ▼
The owner signs off; the agent sends it, reports what happened, and advises what to do next
```

Three things follow from that.

- **Avoiding the mistakes comes first.** A small company is not looking for a marketing
  genius who can win another tenth of a percent. It wants not to waste its money. The
  agent carries the known dos and don'ts, and code holds the ones that cost money when
  skipped (§6).
- **The owner drives.** The agent's advice is strong, and stronger for a worse idea.
  The decision is the owner's: it is their money. Only what cannot be printed is
  refused.
- **Learning is slow and small, and still worth having.** $1,000 a month does not buy
  many answers. The agent says so at the start, keeps one plain question open across
  mailings, and reads it again as the numbers add up.

The promise is better odds, not a result. There are no guarantees in marketing, and the
agent says so in those words.

## 3. Who it is for

A person who owns a small business and has no direct marketing background. They have
little time, will not learn a tool, and do not have a list of their own.

**The first version serves owners who sell to other businesses.** Every list source
planned lists businesses. An owner who mails households needs other sources, which are
not in the first version.

The product is software as a service: many customers, each kept apart from every other
(§8). The first two customers are businesses the operator is involved in: the
operator's own, and one whose owner is someone else (§11).

## 4. Goals

1. **The known mistakes are not made.** The fit check, a clean list, a proof at true
   size, a card to the owner's own address, a series of mailings and not one, a rest
   between cycles.
2. **The work is done for them.** Finding the list, cleaning it, designing the card,
   printing, mailing, and building the landing page are done by the agent. The owner
   decides and approves.
3. **Nothing is spent without the owner's sign-off.** The owner sees the exact
   audience, artwork, and cost, and approves that exact mailing.
4. **The owner is never left with a number they do not understand.** Every result
   comes with what it means and what to do next. "Too soon to tell" and "this cannot be
   measured" are allowed answers and are said plainly.
5. **Each campaign teaches the next,** slowly. What was tried and what came of it is
   kept, so the same question is not paid for twice.
6. **Each customer's data is theirs alone.** Nothing of one customer's is visible to,
   or shared with, another.
7. **Inexpensive to run.** No subscription to use the tools. Cost follows what is
   mailed. The agent itself must cost far less than the consultant it replaces, and
   what it costs is measured.

## 5. Non-goals

- **Not a dashboard.** Pages exist to show the owner something the agent is talking
  about: a proof, a list sample, a report. Everything is started in the conversation.
- **Not a strategy service.** The agent brings method and asks good questions. The
  owner's offer, price, and business judgment stay theirs.
- **Not a list vendor.** A list is built for one customer's own campaigns and belongs
  to that customer. It is never sold, pooled, or shown to another customer.
- **Not email, SMS, or calling.** Mail out; web and phone responses back.
- **Not an optimizer.** No two-card comparisons in the first version. At this scale a
  comparison halves a sample that is already too small.
- **Nothing fancy.** The basics, done properly, before anything else. No video on a
  page and no tracked phone numbers in the first version.

## 6. The mistakes the agent prevents

These are the practices the agent carries so the owner does not have to.

| Practice | What the agent does |
|---|---|
| A fit check before any money | Works out whether mail can pay for this business and this offer, and says so before a card is designed. |
| One plain question | Writes down what this campaign is meant to find out: does mail bring this business customers at a cost it can live with? |
| Decide in advance | Records what would count as yes and as no, before the cards go out. |
| A clean list | One business, one contact; duplicates, closed businesses, and anyone who asked not to be contacted are left out. |
| Check, then send | Recommends the post office's address check, and says what skipping it is likely to waste. |
| See it before it prints | Shows a proof at true size. |
| See what arrived | Mails a card to the owner's own address, so they see what was delivered and when. |
| A series, not one card | Mails a list three times, four weeks apart. |
| A rest, not forever | Rests a list after its cycle, and brings it round again later (FR-7). |
| A response that can be counted | Recommends a page or an offer code on every card, and says what is lost without one. |
| Read the result against the question | The report answers the campaign's question; it is not a pile of metrics. |
| Stop when it does not pay | States the running cost against what the customers won are worth, and advises when to change the offer or stop. |

### What code holds, and what the agent's instructions hold

Six of these are checked by code, so that they hold even when the agent slips. A
function refuses when its rule is not met.

1. No card work before the fit check is recorded, with its warning if the owner went
   past one.
2. No list is fetched before the owner has agreed the kind of business, the area, and
   the monthly amount.
3. No approval is asked for before the proof of that exact card was shown.
4. No approval is asked for before the address check was either done or declined by
   the owner.
5. No approval is asked for before it is decided how readers respond: a page, an offer
   code, or the owner's recorded choice to have neither.
6. Every mailing includes a card to the owner's own address.

Everything else, including tone and advice, is in the agent's instructions. Where a
rule turns on something the owner said, code checks what was shown to the owner and
what was recorded, since it does not read the conversation; that the agent asks and
waits for the answer is in its instructions.

### What a small mailing can and cannot tell

This is said to the owner at the start, the good and the bad.

- **It takes large numbers to read a result.** A few hundred cards bring a handful of
  responses. Telling a card that draws 1 response in 100 from one that draws 2 in 100
  takes roughly 2,300 cards for each version, which is why comparisons are left out.
- **A small mailing can answer the coarse question:** does mail bring this business
  customers at a cost it can live with?
- **Numbers add up over time.** 300 cards a month is 3,600 in a year. The agent keeps
  the question open across mailings and reads it again as the count grows.
- **Slow is also a reason to spend carefully.** The owner sets a steady amount per
  month and the agent keeps to it.
- **The agent says where the owner stands:** how many cards so far, what can be said
  now, and what cannot be said yet.

## 7. Functional requirements

**FR-1 The conversation.** A chat page is the way in, and everything is started there.
The agent leads: it asks what the owner wants, proposes the next step, does it, and
shows the result. Everything the agent makes is visible beside the conversation.

**FR-2 The fit check and the question.** Before any design, in two parts that the
agent keeps apart:

- *The arithmetic.* From what a customer is worth to the business and what a card
  costs, the agent works out how many cards may be spent to win one customer, and
  whether that is a response a mailing can plausibly reach. This is a calculation, and
  the agent states it as one.
- *The offer.* The agent says whether the offer is clear, specific, and worth acting
  on, and where it looks weak. This is a judgment, and the agent states it as one.

If the arithmetic does not work, the agent says so and recommends against mailing. The
owner may still go ahead; the warning is kept in the campaign record.

The campaign's question is the plain one in §6 unless the owner wants another. What
counts as yes and as no comes from the fit check's two figures.

**FR-3 The list.** The agent builds the audience from public data, so the owner does
not buy a list or bring one. Before anything is fetched, the agent makes sure the
questions an owner tends to forget are answered: what kind of business, where, what
monthly amount, who to leave out, and whether addresses are to be checked. It shows
which categories it chose, a sample, and the count, and fetches only when the owner
agrees.

Sources are added one at a time. The first is the open nationwide directory of
businesses, fetched as a filtered slice. What has been fetched for a customer is
remembered with its date, so the same data is not fetched twice for that customer. It
reports each source's terms of use, and the owner decides whether to use it.

**FR-4 Cleaning the list.** One business, one contact, within one customer's data.
Duplicates are removed. A record that is malformed, marked closed, or a duplicate is
set aside with its reason, so the owner sees why the count fell. Addresses are checked
with the post office before mailing: that is the agent's recommendation and the
default. An owner who prefers to just mail can decline it.

**Do not contact.** Anyone who asked a customer not to mail them is never mailed by
that customer again. The mark belongs to the customer it was given to: declining one
business's offers says nothing about another's. It survives deletion of the contact
and a fresh fetch of the same list. It is honoured without exception and is never the
agent's judgment (SR-3).

**FR-5 The card.** The agent writes the offer and designs the card as a template: a
front, a back, and a record of what each choice rests on. The owner sees a proof at
true size and asks for changes in words.

Design is led by the agent. When the owner asks for a change that would hurt the card,
the agent says so plainly, gives the reason, and offers what it would do instead. The
owner may still have it; the advice and their choice are kept in the campaign record.
Only what cannot be printed is refused, with one standing exception that is not a
matter of taste: the agent does not write what the business cannot stand behind (an
invented review, a guarantee the owner has not agreed to, a claim about a
competitor). The steps are in `card-flow.md`; the rules are in
`card-design-rules.md`.

**FR-6 The response.** The owner chooses how people respond: a landing page, a phone
call, or both.

With a page, the agent builds one that matches the card. The page is frozen with the
card when the mailing is approved, and it answers a card's code from the moment that
card's mailing is sent. Each business has one address of its own on a shared domain, and
every card carries its own code, in a QR code and a printed address, so a response
points back to the exact card. The page asks for one thing: a call, or a short form
that reaches the owner. It is a standard page that the agent fills. Every page lets
the reader ask not to be mailed again.

Calls go to the owner's own phone number. A small business wants to build its own
number, not send callers to another one, so there are no tracked phone numbers. To
count calls, the agent recommends an offer code on the card that the caller is asked
for, and asks the owner how many callers gave it. That count is the owner's own and is
likely to be low; the report says so.

**The offer code is advice, not a requirement.** An offer code usually goes with a
discount and adds a little friction, and some owners will not want it. A card with no
page and no offer code can still be mailed. The agent says once, before approval, what
is lost: the campaign can never show whether mail paid, and the only figure will be
the owner's own count of new customers. The owner's choice is recorded without a
confirmation box. The steps are in `landing-flow.md`.

**FR-7 Approval, sending, and the cycle.** The owner approves the exact audience,
artwork, and cost in a message box. Only then is the job sent to the printer.

- **What is approved is what prints.** Between approval and printing, people may only
  leave the audience: someone who asked not to be mailed, or an address found to be
  undeliverable. Nobody is added. A change in the price asks for a fresh approval.
- **The price is the actual charge** of the printer and of the address check, for each
  card and in total. Nothing is added to it in the first version.
- **A message box appears for exactly three things:** a paid address check, approving
  a mailing, and changing a do-not-contact mark, which means the owner recording that
  someone asked not to be mailed; a mark is only ever added. Everything else is
  settled in conversation. One thing is typed outside it: the address the owner's
  leads are emailed to, which the agent must never be able to set.

A list is mailed in a cycle: by default three mailings four weeks apart, then a rest
of six months. These are defaults. Changing them for one campaign is not in the first
version; the operator can change them for the whole system. Each mailing still needs
its own approval. Nothing is ever mailed on a standing schedule.

A small company's market is a few thousand addresses, not an endless supply, and at
any moment most of them are not buying. So contacts are kept and come round again:

- **Every contact stays** in the customer's data with its history: when it was mailed,
  which card, and any response.
- **A list larger than the monthly amount is mailed in slices** that take turns. The
  first slice comes round again only when every slice has had a turn and its own rest
  has passed.
- **Before a slice is mailed again it is refreshed** from the source: businesses that
  closed or moved drop out, new ones join the waiting slices, and the owner is shown
  what changed.
- **Anyone who responded leaves the prospecting audience.** They are now the owner's
  lead to follow up. Anyone who asked not to be mailed leaves for good.

**FR-8 What happened.** The agent reports what was mailed, delivered, and returned,
who responded, and what it cost for each response. Returned cards feed back into the
list.

**FR-9 The readout.** When enough time has passed, the agent reads the result against
the campaign's question and says, in plain words: what was learned, how sure that is,
and what to do next.

There are two reports only: what happened, and the readout. The readout gives one of
three answers, by a rule written down before the mailing: yes, no, or too soon to
tell. It is too soon to tell when one more customer, or one fewer, would change the
answer. A campaign with no page and no offer code gets a fourth, plain statement: this
mailing cannot be measured. Every number and every answer comes from code; the agent
explains them and does not produce them. Customers won and what they were worth are
the owner's own count and are marked as such.

After each cycle the agent states the running total: what the list has cost so far and
what the customers won from it are worth. It advises changing the offer or the card
first, and stopping only when the total has stayed below break-even for two full
cycles. That figure is a judgment, not a published number, and the agent says so. The
owner decides, and code sets no cap. The steps are in `report-flow.md`.

**FR-10 The campaign record.** Each campaign keeps its designs, its landing page, its
reports, and a record of what was done:

- **A log of actions and approvals,** written by code each time the agent runs a
  function or the owner presses a button: who, what, when, and for an approval the
  exact mailing and its price. Nothing can edit it.
- **The conversation,** as the owner saw it.
- **The agent's brief for the next visit,** assembled by code from the log and the
  database, with a short section of the agent's own notes. The facts are never the
  agent's recollection.

Everything is the owner's and can be exported: the list, the designs, the landing
page, the reports, and the record of what was mailed and what came back. An exported
list carries its do-not-contact marks and, for each record, the source it came from
and that source's terms.

**FR-11 The agent reaches out.** A campaign runs for months. When a sign-off is
waiting or a report is ready, the agent emails the owner a short note with a link. In
the note about a report it asks for the owner's counts. It sends nothing else.

## 8. System requirements

- **SR-1 Customers are isolated.** Nothing is shared between customers, with no
  exceptions: contacts, fetched files, address-check results, do-not-contact marks,
  cards, pages, responses, reports, and the agent's records. The same business fetched
  for two customers is two unrelated records. There is one database; every row that
  belongs to a customer carries that customer; contacts are unique within a customer.
  A row carries its customer directly or through the one row it belongs to (a mailing
  through its campaign, a card sent through its contact). For every table a test tries
  to reach across customers and must fail.
- **SR-2** The agent acts through the same service functions the pages use, so the
  pages and the conversation never disagree. The customer is taken from the campaign,
  never from anything the model supplies.
- **SR-3** Sending to the printer, spending money, and changing do-not-contact marks
  are checked by code, not left to the agent's judgment. The agent can ask; only the
  owner's button can do.
- **SR-4** The site requires a login. Until customers can sign themselves up (§11),
  only the operator signs in.
- **SR-5 One tool.** The mail-related parts of the older engine (contacts,
  do-not-contact, lists, cards, printing) are brought onto this standard and are not
  kept as a second version. The partner calling program is not part of this product.
- **SR-6** The agent's model sits behind one interface. Anthropic's models are the
  first. The conversation is stored in a shape of our own, so that another provider
  can take up any campaign at its next sitting. Only the first provider is tested to
  begin with.
- **SR-7** What the agent costs is saved for every turn and totalled for each
  campaign, visible to the operator.
- **SR-8** When the model cannot be reached or declines, the conversation says so.
  Nothing already made is lost, nothing was sent, and a sign-off that is already
  showing can still be pressed.

## 9. Done means

The first campaign is done when all of this has happened for real, whatever the
readout says, and without the operator touching the database or the code:

- cards were printed and delivered, and the owner's own copy arrived;
- a page visit and a form response were traced back to their card;
- a "don't mail me again" was honoured;
- both reports were produced.

The readout of a first small campaign will very likely say "too soon to tell". That is
an honest result and does not hold up the phase.

## 10. Starting fresh

The older engine was built for a different job and holds data gathered for it. That
data is not brought over. The new tool starts from the new data source, with one
exception: the requests people made not to be contacted are carried over, as the
do-not-contact marks of the business they were made to.

The older databases and the `contact-engine` branch are removed only after the first
real mailing has run on the new tool, in this order, each on the operator's word at
that moment: a final full backup kept offline; the do-not-contact requests loaded and
checked; the databases dropped; the branch deleted. The source list files beside the
repository are left alone.

## 11. Phases

1. **mocksprospect.** The operator's own business, and the operator is the owner who
   presses every button. It starts from an empty system and exercises every part a new
   customer meets.
2. **nevermisscall.** A second business whose owner is someone else. The operator
   signs in; the owner is shown proofs and reports through the operator.
3. **Customers sign themselves up.** Only then: accounts, payment before printing, and
   what an owner pays beyond print and postage.

The isolation of customers (SR-1) is not a phase-three item. It is built before the
first real mailing, so that the first list lands in the right shape.

## 12. Risks

- **A mailing too small to answer its question.** Mitigation: the owner is told at the
  start what small numbers can and cannot tell (§6); the question stays open and is
  read again as mailings add up.
- **An owner loses patience before the numbers add up.** Mitigation: each readout says
  what can be said now.
- **A public source whose terms forbid the use.** Mitigation: the agent reports the
  terms; the owner decides; each source is checked once before it is relied on.
- **The agent spending money or mailing someone it should not.** Mitigation: SR-3, and
  the six rules in §6.
- **One customer's data reaching another.** Mitigation: SR-1 and its tests.
- **The agent skipping a step or misdescribing one.** Seen on the first real day.
  Mitigation: the six rules are in code; the log shows what was done.
- **A design that looks plausible and is wrong for print.** Mitigation: a true-size
  proof and a card mailed to the owner.
- **The fit check is believed too much.** The agent cannot predict a response.
  Mitigation: the arithmetic and the judgment are stated separately, and the first
  mailing is still the test.
- **The owner's counts are low or never given.** Calls go to the owner's own number.
  Mitigation: the report marks the figure as the owner's, and says when a campaign
  cannot be measured.
- **Building tools before knowing the mail pays.** Mitigation: phase 1 ends with a
  real campaign, not with features.

## 13. Open questions

- How good is the open business directory for the trades that matter? Measured once
  against the California licence list (`list-flow.md`); to be judged again on the
  first real list.
- What does an owner pay, beyond print and postage? Phase 3.
- How long must a do-not-call request made to the older calling program be kept, now
  that the program has ended? The rules found give five years (`decisions.md`,
  2026-12-12); to be confirmed by counsel. Until then the requests are kept without
  limit.
- How long is a reader's name and number from a landing page kept?
