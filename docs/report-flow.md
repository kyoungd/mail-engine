# The report flow — from what was mailed to what was learned

*How a mailing is reported and read. This is a design to work out, not a description of
built code. It is kept basic on purpose: a small business needs to know what happened,
whether it paid, and what to do next. The PRD's FR-8 and FR-9 are the requirement; this
is how they are met.*

---

## The flow at a glance

```
1 Decide     before the mailing: the question, what counts as yes or no, the reading date
2 Collect    the printer, the page, and the owner each supply their counts
3 Report     what happened, at any time, marked "so far" until the reading date
4 Ask        on the reading date the guide asks the owner for their counts
5 Read       code sets the verdict by the rule decided at step 1
6 Explain    the guide says what it means and what to do next
7 Keep       the report and the readout are kept with the campaign
8 Add up     the next mailing's readout adds its cards to these
```

## Two reports, and only two

| Report | It answers | When |
|---|---|---|
| **What happened** (FR-8) | What was mailed, what came back, what it cost | Any time after the mailing; final on the reading date |
| **The readout** (FR-9) | The question the mailing was sent to answer | On the reading date |

## Three rules that hold throughout

- **Code counts; the guide explains.** Every number and every verdict comes from code.
  The guide writes the words around them. It never produces a number and never changes
  a verdict.
- **Nothing is compared with anyone else's figures.** Published response rates for mail
  did not survive our own checking (`research-postcard-design.md`). A mailing is compared
  with what was expected of it and with the owner's own earlier mailings.
- **A number the owner supplied is marked as the owner's.**

---

## 1. Decide

Before the cards go out, three things are written into the campaign record. The readout
later looks its answer up against them; it does not go looking for a story afterwards.

| Decided in advance | Example |
|---|---|
| The question | "Does a postcard bring my plumbing business customers at a cost I can live with?" |
| What counts as yes, and as no | Yes if a customer costs less than a customer is worth. Both figures come from the fit check. |
| The reading date | For the first two mailings, just before the next one, four weeks on. For the third, eight weeks after it is sent, when the cycle as a whole is read. |

Whether four weeks catches most of the response is not known. The first campaign will
show how responses arrive over time, and the default is set again from that.

## 2. Collect

| Count | Supplied by |
|---|---|
| Cards mailed, delivered, returned | The printer |
| Visits, taps to call, forms sent | The landing page, when the campaign has one |
| Callers who gave the offer code | The owner |
| Customers won, and what they were worth | The owner |
| What the mailing cost | The printer's price for each card, and the address check if it was used |

A returned card also goes back to the list (`list-flow.md`), so that address is not
mailed again.

## 3. Report: what happened

One page. It can be opened at any time and says "so far" until the reading date.

| Line | Note |
|---|---|
| Cards mailed, delivered, returned | |
| Visits | Shown as context. A visit alone is not counted as a response. |
| Responses: taps to call, forms sent, callers who gave the code | The owner's counts are marked |
| Customers won, and what they were worth | The owner's count, marked |
| Cost: in total, for each response, for each customer | "No customers yet" when there are none; never a division by nothing |

One chart: the funnel, from cards to delivered to responses to customers.

Not on the page: a breakdown by trade or town, a forecast, or anyone else's figures.

## 4. Ask

On the reading date the guide asks the owner two things: how many callers gave each
offer code, and how many responses became customers and what they were worth. It
records the answers with the date.

If the owner does not know yet, the readout waits or is made with what is known and
says what is missing.

## 5. Read

Code sets the verdict. There are three, and only three.

| Verdict | Meaning |
|---|---|
| **Yes** | The result meets what was decided in advance to count as yes |
| **No** | It does not |
| **Too soon to tell** | The result is too thin to lean on |

**The test for "too soon to tell":** would the answer change if one more customer, or
one fewer, had come? If it would, it is too soon to tell.

An example. 300 cards cost $260. A customer is worth $400. One customer came, so a
customer cost $260: on its face, yes. With one fewer there are none, and the answer is
no. The verdict is "too soon to tell".

The test is shown to the owner in those words. No statistics appear on the page.

### When the mailing cannot be measured

A campaign with no page and no offer code (PRD FR-6) has nothing that links a response
to a card. Its readout does not give yes, no, or too soon. It says, in these words:
"this mailing cannot be measured; the only figure is your own count of new customers."
The owner's count is shown and marked as theirs.

### When two cards are compared

**Not in the first version** (decided 2026-12-12). At a few hundred cards a comparison
halves a sample that is already too small. What follows is kept as the design for when
it is wanted.

This is the one place a real calculation is needed. Code runs one standard test and
shows one of three phrases:

| Phrase | Meaning |
|---|---|
| **Card A is ahead** | The difference is larger than chance would be expected to produce |
| **Leaning towards card A** | There is a difference; it could still be chance |
| **Cannot tell yet** | The cards cannot be told apart on these numbers |

The owner does not see the test. With a few hundred cards the answer will nearly always
be "cannot tell yet", and the owner was told so at the start (PRD §6).

## 6. Explain

The guide writes the readout around the verdict, in plain words:

- **What was learned,** in one or two sentences.
- **How sure that is:** the verdict, and for "too soon to tell", why.
- **What to do next:** one recommendation, not a list of options.
- **Anything the owner overruled** on the card or the page, named, so that a poor result
  is not read as a verdict on mail.
- **What is missing,** if the owner's counts were not all in.

## 7. Keep

Both reports are pages kept in the campaign's folder (FR-10), and the verdict and the
recommendation are written to the campaign's log, from which the guide's brief is
assembled. The guide tells the owner in the conversation when a report is ready, and
emails a short note with a link (PRD FR-11, decided 2026-12-12). The same note asks
for the owner's counts. The email is built before the second mailing is due; the first
mailing's report is announced in the conversation only.

A readout is not rewritten later. If a late customer changes the picture, the next
readout says so.

## 8. Add up

A question stays open across mailings. Each readout adds the new cards and responses to
the earlier ones for the same question, runs the same test on the total, and says:

- whether the answer has changed,
- how many cards the question now rests on,
- what can be said in the meantime.

One chart: the running total across mailings.

### After each cycle: the running break-even

Contacts come round again for years (`list-flow.md`, step 12), so the advice to stop
rests on the running total and not on one cycle. After each cycle code states two
figures for the list: what it has cost so far, and what the customers won from it are
worth, by the owner's count. The guide then advises, in this order:

1. While the total is at or above break-even: mail the list again when its turn comes.
2. The first time a full cycle leaves the total below break-even: change the offer or
   the card before blaming the list.
3. When the total has stayed below break-even for two full cycles: stop mailing this
   list.

The two-cycle figure is a judgment, not a published number, and the guide says so. The
owner decides. Code sets no cap and refuses nothing here. Decided 2026-12-12.

---

## What exists and what is new

| Step | Exists today | New |
|---|---|---|
| 1 Decide | A hypothesis is required on every card | What counts as yes or no; the reading date |
| 2 Collect | The printer's delivery and return events; cost for each card; visit and action events | The owner's counts; the offer code |
| 3 Report | A page for one mailing with its counts by card | The plain page; the funnel chart; cost for each customer |
| 4 Ask | A notes field on a contact | The guide's two questions; the answers kept with the date |
| 5 Read | — | The verdict; the one-more-or-one-fewer test; the comparison test |
| 6 Explain | Questions answered by hand, on request | The written readout |
| 7 Keep | — | The campaign folder; the verdict and the recommendation in the campaign's log |
| 8 Add up | — | The running total across mailings |

## Open questions

1. **Which test compares two cards,** and where the lines fall between "ahead",
   "leaning", and "cannot tell yet". To be chosen and written down before it is built,
   so the lines are not drawn after seeing a result.
2. **"How many more cards before the question can be answered."** The PRD no longer
   promises the owner this (2026-12-12); it promises how many cards so far and what
   can and cannot be said. A simple, honest way to work out the rest is not decided.
3. **Is four weeks the right reading date?** Unmeasured (step 1). The last mailing of a
   cycle is read at eight weeks, since `list-flow.md` has responses arriving for six to
   eight (settled in `use-cases.md`, 2026-12-10).
4. **A customer who arrives after the readout.** They are counted in the next readout;
   whether an old readout should show a note is undecided.
5. **What a customer is worth.** The fit check asks for one figure. A business whose
   customers return for years may want a larger one, and the answer changes the verdict.
6. **The owner who never reports their counts.** A call-only campaign then has no
   result at all. Settled 2026-12-12: the guide asks once in the note for each report
   and again at the next reading date. With no answer the report says the owner's
   counts are missing; with no offer code it says the mailing cannot be measured.
7. **Where the charts are drawn.** On the page by the browser, or as an image kept with
   the report.
