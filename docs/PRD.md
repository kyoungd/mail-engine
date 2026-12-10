# PRD — Direct Marketing chatbox

*An AI guide that takes a business owner through a direct mail campaign the disciplined
way, and does the work at each step.*

---

## 1. Problem

Direct mail works. Whether it works for one particular business is a different question,
and most small businesses never find out. They send a mailing with no question behind
it, get a handful of responses or none, and cannot say what that means. They were
shooting from the hip.

The people who do this well follow a discipline: a mailing is sent to answer a question,
one thing is changed at a time, and the result is read against what was expected. That
discipline lives in the heads of people with a direct marketing background. A business
owner without that background gets a dashboard instead: many screens, many numbers, and
no one to say what to do next or what the numbers mean.

Getting a mailing list is a large part of the work and, bought from a list vendor, a
large part of the cost. For most small businesses it should not be: much of the data is
public, and what made it costly was the work of finding and organizing it.

## 2. Product thesis

**Every mailing answers a question.** The product is a guide, not a dashboard. It talks
with the owner, brings the best practice with it, and does each step itself:

```
The owner says what they want to learn or sell
        │
        ▼
The guide turns it into a hypothesis, a list, a card, and a mailing
        │
        ▼
The guide reads the result against the hypothesis and says what was learned
```

The owner does not need to know direct marketing. They need to know their business. The
guide supplies the method, asks the questions an experienced marketer would ask, and
explains each step in plain words.

The guide drives the marketing effort, with the owner's permission at each step that
matters. An owner who knows marketing gets more out of it; most small businesses do not
need to, because what they are doing is not complicated. It needs to be done properly.

The promise is better odds, not a result. There are no guarantees in marketing; a
disciplined mailing is more likely to find paying customers than an undisciplined one,
and the guide says so in those words.

## 3. Who it is for

A person who owns a business and has no direct marketing background. They have little
time, will not learn a tool, and do not have a list of their own.

The first user is the operator, for their own business. Other owners come later (§10).

## 4. Goals

1. **No mailing without a hypothesis.** Before anything is designed, the guide and the
   owner agree, in one sentence, what this mailing is meant to find out and what result
   would count as yes or no.
2. **The owner is never left with a number they do not understand.** Every result comes
   with what it means and what to do next. "This mailing was too small to tell" is an
   allowed answer and is said plainly.
3. **The work is done for them.** Finding the list, cleaning it, designing the card,
   printing, mailing, and building the landing page are done by the guide. The owner
   decides and approves.
4. **Nothing is spent without the owner's yes.** The owner sees the exact audience,
   artwork, and cost, and approves that exact mailing.
5. **Each campaign teaches the next.** What was tried and what was learned is kept, so
   the next mailing builds on it and the same question is not paid for twice.
6. **Inexpensive to run.** No subscription to use the tools. Cost follows what is mailed.

## 5. Non-goals

- **Not a dashboard.** Pages exist to show the owner something the guide is talking
  about: a proof, a list sample, a report. They are not a place to go and work things
  out alone.
- **Not a strategy service.** The guide brings method and asks good questions. The
  owner's offer, price, and business judgment stay theirs.
- **Not a list vendor.** A list is built for an owner's own campaign, not sold as a
  product. It is the owner's, and they can take it with them (FR-10).
- **Not email, SMS, or calling.** Mail out; web and phone responses back.
- **Nothing fancy.** The basics, done properly, before anything else.

## 6. The discipline the guide enforces

These are the practices the guide carries so the owner does not have to.

| Practice | What the guide does |
|---|---|
| A fit check before any money | Works out whether mail can pay for this business and this offer, and says so before a card is designed. |
| A hypothesis first | Writes the question this mailing answers and the result expected, before any design. |
| One change at a time | When two cards are compared, they differ in one thing, and the guide names it. |
| Enough to tell | Says, before sending, whether the mailing is large enough to answer the question. |
| Decide in advance | Records what result would mean yes, no, or cannot tell, before the cards go out. |
| Honest evidence | Notes which choices rest on evidence and which are a bet. |
| See what arrived | Mails a card to the owner's own address, so they see what was delivered and when. |
| Read the result against the question | The report grades the mailing against its hypothesis, not against a pile of metrics. |
| Carry the lesson forward | Each campaign's record states what was learned and what to try next. |

### What a small mailing can and cannot tell

This is said to the owner at the start, the good and the bad. It is not hidden.

- **It takes large numbers to read a result.** A few hundred cards bring a handful of
  responses. That is not enough to tell one card from another: telling a card that
  draws 1 response in 100 from one that draws 2 in 100 takes roughly 2,300 cards for
  each version.
- **A small mailing can answer the coarse question:** does mail bring this business
  customers at a cost it can live with?
- **Numbers add up over time.** 300 cards a month is 3,600 in a year. The guide keeps
  one question open across mailings and reads it again as the count grows, and the
  owner adjusts along the way. A comparison is run inside each month's mailing, both
  versions going out together, so the season does not decide the answer.
- **Slow is also a reason to spend carefully.** Because an answer takes months, the
  owner sets a steady amount per month and the guide keeps to it: a list larger than
  that amount is trimmed once, so every mailing of a cycle goes to the same businesses.
  Nothing is gained by spending fast.
- **The guide says where the owner stands:** how many cards so far, how many more
  before the question can be answered, and what can be said in the meantime.

## 7. Functional requirements

**FR-1 The conversation.** A chat page is the way in. The guide leads: it asks what the
owner wants, proposes the next step, does it, and shows the result. Everything the guide
makes is visible on a page beside the conversation.

**FR-2 The hypothesis.** A campaign cannot move to design until it has a hypothesis: the
question, the expected result, and what each outcome would mean. The guide drafts it
from what the owner says; the owner agrees or changes it.

Before the hypothesis comes the fit check, in two parts that the guide keeps apart:

- *The arithmetic.* From what a customer is worth to the business and what a card
  costs, the guide works out how many cards may be spent to win one customer, and
  whether that is a response a mailing can plausibly reach. This is a calculation, and
  the guide states it as one.
- *The offer.* The guide says whether the offer is clear, specific, and worth acting
  on, and where it looks weak. This is a judgment, and the guide states it as one.

If the arithmetic does not work, the guide says so and recommends against mailing. The
owner may still go ahead; the warning is kept in the campaign record.

**FR-3 The list.** The guide builds the audience from public data, so the owner does
not buy a list or bring one. Before anything is fetched, the guide makes sure the
questions an owner tends to forget are answered: what kind of business, where, how many
or what monthly budget, who to leave out, and whether addresses are to be checked. It
shows which categories it chose, a sample, and the count, and fetches only when the
owner agrees.

Sources are added one at a time. The first is the open nationwide directory of
businesses, fetched as a filtered slice, not as a whole. Public records such as state
licence lists follow, each added when it is wanted. What has been fetched is remembered
with its date, so the same data is not fetched twice. The guide can also search the web
for public sources; search results are kept for 7 days. It reports each source's terms
of use, and the owner decides whether to use it.

These sources list businesses. An owner who mails households needs other sources, which
are not in the first version.

**FR-4 Cleaning the list.** One business, one contact. Duplicates are removed. Anyone
marked do not contact is never mailed, and that mark survives deletion of the contact.
A record that is malformed, marked closed, or a duplicate is set aside with its reason,
so the owner sees why the count fell. Addresses are checked with the post office before
mailing. That is the guide's recommendation and the default: check, then send. The
guide says what the check costs and what skipping it is likely to waste; an owner who
still prefers to just mail can decline it.

**FR-5 The card.** The guide writes the offer and designs the card as a template: a
front, a back, and a record of the hypothesis and what each choice rests on. The owner
sees a proof at true size and asks for changes in words.

Design is led by the guide, not left to the owner. Marketing design is a known
discipline, and the owner is not expected to know it. The guide proposes the card and
says why it looks the way it does. When the owner asks for a change that would hurt the
card, the guide says so plainly, gives the reason, and offers what it would do instead.
The owner may still have it: it is their money, and the advice and their choice are
kept in the campaign record. Only what cannot be printed or traced back to the card is
refused. The steps are in `card-flow.md`; the rules are in `card-design-rules.md`.

**FR-6 The response.** The owner chooses how people respond: a landing page, a phone
call, or both. A page is optional; some campaigns only ask the reader to call.

With a page, the guide builds one that matches the card and publishes it when the
mailing is approved. Each business has one address of its own on a shared domain, and
every card carries its own code, in a QR code and a printed address, so a response
points back to the exact card. The page asks for one thing: a call, or a short form
that reaches the owner. It is a standard page that the guide fills, not one written
from nothing, so the form and the record of each response work the same way on every
page. Every page lets the reader ask not to be mailed again.

With a call only, each card version carries an offer code the caller is asked for, and
the owner tells the guide how many callers gave it. That can say whether the mailing
brought customers and can compare two cards; it cannot say who called, and the guide
says so when the owner chooses it.

A card that carries neither a code nor an offer code is not mailed. The steps are in
`landing-flow.md`.

**FR-7 Approval and sending.** The owner approves the exact audience, artwork, and cost.
Only then is the job sent to the printer, which prints and mails. The guide cannot send
without that approval.

A list is mailed in a cycle, as direct marketers do: by default three mailings to the
same list four weeks apart, then a rest of six months before that list is mailed again.
The owner can change these. The
guide plans the cycle, proposes each mailing when it is due, and keeps a resting list
out of the next audience. Each mailing still needs the owner's approval.

**FR-8 What happened.** The guide reports what was mailed, delivered, and returned, who
responded, and what it cost per response. Returned cards feed back into the list.

**FR-9 The readout.** When enough time has passed, the guide reads the result against
the hypothesis and says, in plain words: what was learned, how sure that is, and what to
do next. Reports are pages with charts, kept with the campaign.

A question stays open across mailings: each readout adds the new
cards to the ones before and says whether the answer has changed.

The reports are kept basic. There are two: what happened, and the readout. The readout
gives one of three answers, decided by a rule written down before the mailing: yes, no,
or too soon to tell. It is too soon to tell when one more customer, or one fewer, would
change the answer. Every number and every answer comes from code; the guide explains
them and does not produce them. Customers won and what they were worth are the owner's
own count and are marked as such. The steps are in `report-flow.md`.

**FR-10 The campaign record.** Each campaign has a folder with its designs, its landing
page, its reports, and a current-state file. The guide reads that file first and updates
it last, so any later conversation picks up where the last one ended.

Everything is the owner's and can be exported: the list, the designs, the landing page,
the reports, and the record of what was mailed and what came back. An exported list
carries its do-not-contact marks and, for each record, the source it came from and that
source's terms.

## 8. System requirements

- **SR-1** One shared database and one shared file system, both open to the guide.
- **SR-2** The guide acts through the same service functions the pages use, so the
  pages and the conversation never disagree.
- **SR-3** Sending to the printer and changing do-not-contact marks are checked by
  code, not left to the guide's judgment.
- **SR-4** The site requires a login.
- **SR-5** Built on what exists: the contact database, the list adapters, the design
  templates, the approval screen, and the print connection.
- **SR-6** The guide's model sits behind one interface. Anthropic's models are the
  first; other providers are added later without changing the conversation, the
  service functions, or the approval.

## 9. Done means

The first phase is done when the operator has run one real campaign through the
conversation, from hypothesis to readout, and the readout says what was learned.

## 10. Phases

1. **For the operator.** Build it and run one real campaign for the operator's own
   business.
2. **Two or three pilot owners.** The operator runs it for them by hand, to learn what
   they ask for and what they will pay.
3. **Many owners.** Only then: accounts, payment before printing, and keeping each
   owner's lists and do-not-contact marks apart.

### An idea for later: a shared pool

Not planned and not designed. Once there are many owners, those willing could pool
their results, identity stripped and statistics only, to reach answers sooner; an owner
who does not contribute would not see the pool. Kept here as an idea only.

## 11. Risks

- **A mailing too small to answer its question.** Mitigation: the owner is told at the
  start what small numbers can and cannot tell (§6); questions stay open and are read
  again as mailings add up.
- **An owner loses patience before the numbers add up.** Mitigation: each readout says
  what can be said now and how far there is to go.
- **A public source whose terms forbid the use.** Mitigation: the guide reports the
  terms; the owner decides; each source is checked once before it is relied on.
- **The guide spending money or mailing someone it should not.** Mitigation: SR-3.
- **A design that looks plausible and is wrong for print.** Mitigation: a true-size
  proof and a card mailed to the owner.
- **The fit check is believed too much.** The guide cannot predict a response; it can
  be wrong in both directions. Mitigation: the arithmetic and the judgment are stated
  separately, and the first mailing is still the test.
- **Building tools before knowing the mail pays.** Mitigation: phase 1 ends with a real
  campaign, not with features.

## 12. Open questions

- How good is the open business directory for the trades that matter? To be measured
  against the California licence list before it is relied on.
- Are phone responses tracked today, and do results reach as far as the sale?
- What does an owner pay, beyond print and postage?
