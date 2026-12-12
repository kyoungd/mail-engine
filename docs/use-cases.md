# Use cases — one campaign, start to end, mailed three times

*How an owner uses the system to create and launch a single campaign and see it
through. Three standard cases, with nothing going wrong: no refused card, no overruled
advice, no failed payment. This describes the design in the five flow documents; none
of it is built except where those documents say so.*

*The three cases differ in one thing, how the reader responds:*

| Case | The reader responds by | Landing page |
|---|---|---|
| **1** | A landing page | Yes |
| **2** | A phone call only | No |
| **3** | Either | Yes |

*Case 1 is written out in full. Cases 2 and 3 say only what differs.*

*The example throughout: Smith Plumbing, in Ventura. All its figures are made up to
show the arithmetic. They are not a forecast.*

---

## Case 1 — a campaign with a landing page

### Day 1: from nothing to a card ready to approve

**1. Sign in.** Dana Smith opens the site and enters her email address. A link arrives
by email; she opens it and is signed in. *(chat-flow, step 7)*

**2. Start a campaign.** She presses "start a new campaign" and gives two names: the
business's (asked once; later campaigns offer it) and the campaign's. A conversation
opens with the guide. This is a draft campaign, and it has its own folder. *(chat-flow, step 1)*

**3. Say what she wants.** She types: "I want more drain cleaning jobs."

**4. The business's details.** This is her first campaign, so the guide asks once for
the business's phone number, web address, licence number, and town. It keeps them
for every later campaign.

**5. The fit check: the arithmetic.** The guide asks what a new drain customer is worth
to her. She says about $400. The guide works it out and shows it:

> A card costs about 87¢ to print and mail. $400 buys about 460 cards. So mail pays if
> one customer comes from every 460 cards or fewer. That is a calculation.

**6. The fit check: the offer.** She proposes a $49 drain inspection. The guide says
the offer is clear, specific, and priced, and that this is its judgment, not a
calculation. *(PRD FR-2)*

**7. The hypothesis.** The guide drafts it and she agrees:

> **Question:** does a postcard offering a $49 drain inspection bring Smith Plumbing
> customers for less than a customer is worth?
> **Yes** if a customer costs less than $400. **No** if more.
> **Too soon to tell** if one more customer, or one fewer, would change the answer.

**8. What small numbers can tell.** The guide says, before anything is spent: three
mailings of about 300 cards can answer this coarse question. They cannot tell one card
from another. *(PRD §6)*

**9. How readers respond.** The guide asks: a landing page, a call, or both? She
chooses a page. The guide says what that lets her count: each visit and each response,
traced to the exact card. *(landing-flow, step 1)*

**10. The page's address.** The guide proposes `smith-plumbing` as the name of her
address on the shared domain. She agrees. *(landing-flow, step 2)*

**11. The list: the questions.** The guide asks what it needs and she answers:

| Question | Her answer |
|---|---|
| What kind of business? | Restaurants and cafés |
| Where? | Within 10 miles of Ventura |
| How many, or what monthly budget? | About 300 cards a month |
| Who to leave out? | Chains; her existing customers |
| Check addresses with the post office? | Yes (the default) |

*(list-flow, step 1)*

**12. The list: the preview.** The pane beside the chat shows the categories the guide
chose, a sample of twenty businesses, and the count: 412 found. Nothing has been
fetched. She agrees. *(list-flow, steps 2 and 3)*

**13. The list: fetch and clean.** The guide fetches the list. This takes a few
minutes and runs apart from the conversation. When it is done the guide reports:

> 412 found. 97 set aside: 41 no usable address, 22 marked closed, 18 duplicates,
> 11 chains, 5 already your customers. **315 ready.** The data is three weeks old.

*(list-flow, steps 5 to 9 and 11)*

**14. The address check.** The guide says the check costs about $16 for 315 addresses
and asks for her approval. The approval appears in the pane with a button. She presses
it. Fifteen addresses fail and are set aside. **300 ready.** *(list-flow, step 10;
chat-flow, step 3)*

**15. The card.** The guide hands the designer a brief. The designer starts from the
headline-led layout and returns a 6x9 card. It appears in the pane at true size, front
and back, with the reasons in a few sentences:

> Front: "A slow drain on a Friday night costs you tables." One message, about your
> reader's problem. Back: the $49 inspection, your licence number, and one thing to do:
> scan or type the address. The headline rule is established practice; the loss
> wording rests on research from another setting and is a bet here.

*(card-flow, steps 1 to 3)*

**16. One change.** She asks for her own blue in place of the red. That is hers to
choose; the designer does it without argument. The checker passes the card.
*(card-flow, steps 4 and 5)*

**17. The landing page.** The guide calls the page builder, which fills the standard
page from the card: the same headline, the same offer, a short form (name and phone)
and a call button, her licence number and years in Ventura, and "Don't mail me again".
The pane shows it as a phone would. She asks for nothing to be changed.
*(landing-flow, steps 3 to 5)*

**18. The review.** The guide tells her, in plain words: the card and the page ask for
one thing; which choices are research, practice, and bets; nothing was overruled; the
checker advised nothing. *(card-flow, step 7)*

**19. The plan for the cycle.** The guide proposes the calendar and the reading dates,
and she agrees:

| Mailing | Sent | Read |
|---|---|---|
| 1 | Now | Just before mailing 2 |
| 2 | Four weeks later | Just before mailing 3 |
| 3 | Eight weeks later | Eight weeks after it is sent |

After the third, the list rests for six months. *(list-flow, step 12)*

Day 1 ends. The guide writes its short notes; the facts of the campaign are kept by
code in the log (the model-written current-state file is replaced, plan 16.2).

### Day 3: approval and the first mailing

**20. The proof.** She signs in and opens the campaign. The conversation is as she
left it. The pane shows the printer's own proof of the card.

**21. The approval.** The pane shows exactly what will be sent:

> **300 cards** to the list shown, and one to your own address so you see what
> arrives and when. **The card and page** shown. **$261.87.**

She presses the button. Code checks that the audience and the artwork are the ones
shown, and records her approval. The cards go to the printer on the mailing's date,
the next day at the earliest; the page answers a card's code from the moment its
mailing is sent. From the approval on, the card and page are frozen, and so are the
page's name and the business's phone number. *(PRD FR-7; landing-flow, step 6)*

**22. Sent.** On the mailing's date the cards are sent. The guide confirms: 300 cards
sent, mailing 1 of 3. The strip above the
conversation moves to "mailed".

### Weeks 1 to 4: responses

**23. Her own card arrives.** She tells the guide the day it came.

**24. Responses come in.** Readers scan the code. Each visit is recorded against its
card. Two send the form; she gets an email for each, with the name and number. One taps
to call. One presses "Don't mail me again" and is marked; that business leaves the
cycle. *(landing-flow, step 7)*

**25. What happened, so far.** At any time she can ask and see the report, marked "so
far". *(report-flow, step 3)*

### Week 4: the first readout and the second mailing

**26. The guide asks.** On the reading date the guide asks how many of the responses
became customers and what they were worth. She says one, for $450.

**27. The report and the readout.**

> **What happened.** 300 mailed, 296 delivered, 4 returned. 9 visits. 3 responses
> (2 forms, 1 call tap). 1 customer, worth $450 *(your count)*. Cost $278 with the
> address check: $93 a response, $278 a customer.
>
> **The readout: too soon to tell.** One customer cost $278, under $400. With one
> fewer there would be none. One mailing cannot carry the answer.
> **Next:** send the second mailing as planned.

*(report-flow, steps 3 to 6)*

**28. The second mailing.** The guide proposes it: the same card and page, to the same
list less the 4 returned, the 3 who responded, and the 1 who asked not to be mailed:
**292 cards and one to her own address, $254.91.** The approval appears; she presses
the button.

### Week 8: the second readout and the third mailing

**29. The same again.** The guide asks for her counts. She reports one more customer.
The readout adds the two mailings together: 592 cards, 2 customers, $533 spent, $266 a
customer. Still too soon to tell: with one fewer, a customer would have cost $533.

**30. The third mailing.** The list less two more who responded: 290 cards and one to
her own address, $253.17. She presses the button.

### Week 16: the answer

**31. The final readout.** Eight weeks after the third mailing the guide asks for her
counts one last time. Two more customers came. The readout:

> **882 cards over three mailings. $786 spent. 4 customers. $196 a customer.**
>
> **The readout: yes.** A customer cost $196, under the $400 a customer is worth. With
> one fewer customer it would have been $262, still under. The answer holds.
> **What was learned:** mail brings Smith Plumbing drain customers at a cost it can
> live with.
> **Next:** this list now rests for six months. Mail the same card to a new list of
> the same kind of business in Oxnard.

*(report-flow, steps 5, 6, and 8)*

**32. The campaign ends.** The landing page stays up until the offer's end date, then
says the offer has ended and still shows how to reach the business. The list rests. One
line goes into the business's own file for the next campaign to read:

> 2027: $49 drain inspection postcard to Ventura restaurants. Paid: $196 a customer
> against $400.

Everything is hers to export: the list with its marks and sources, the card, the page,
the reports, and the record of what was mailed and what came back. *(PRD FR-10)*

### What she did, in all

| | Times |
|---|---|
| Signed in | About six |
| Pressed an approval button | Four: the address check, and three mailings |
| Answered "how many became customers?" | Three |
| Learned a tool | None |

---

## Case 2 — a campaign answered by phone only

The same as case 1, except:

| Step | What differs |
|---|---|
| 9 | She chooses a call only. The guide says what that can and cannot tell her: it can say whether mail brings customers; it cannot say who called, and the count is her own. (Since 2026-12-12 the offer code is the guide's recommendation, not a requirement, and two-card comparisons are not in the first version.) |
| 10 | No address is chosen. There is no landing page. |
| 15 | The back of the card has the phone number as the one thing to do, and an offer code: "Mention DRAIN49." There is no web address and no QR code. |
| 17 | Skipped. No page is built. |
| 21 | The approval shows the card only. Nothing goes live. |
| 24 | Nothing is recorded as it happens. She asks each caller for the code and keeps a tally. |
| 26 | The guide asks two things: how many callers gave the code, and how many became customers. Both numbers are hers and are marked as hers in the report. |
| 27 | The report has no visits and no forms. Responses are the callers who gave the code. |
| 28 | Nobody is known to have responded, and there is no page to ask to be left off. Only the 4 returned leave: **296 cards and one to her own address, $258.39.** |
| 29 | 596 cards, 2 customers, $536 spent, $268 a customer. Still too soon to tell. |
| 30 | The same 296 and one to her own address, $258.39. |
| 31 | 892 cards, $794 spent, 4 customers, $199 a customer; with one fewer, $265. Yes. |
| 32 | There is no page to end. |

*(landing-flow, steps 1, 7, and 8)*

The card checker looks for the offer code on a call-only card, and no longer for a
web address. *(card-flow, step 5; implementation plan, steps 2.2 and 15.2)*

**A fourth case: a call only, with no offer code** *(decided 2026-12-12)*. As case 2,
except that the owner does not want an offer code. The guide recommends one, says
once that without it the mailing can never show whether mail paid, and does as the
owner decides; the choice is in the campaign's log, with no confirmation box. The
card carries the owner's phone number alone. The readout says "this mailing cannot
be measured" and shows the owner's own count of new customers.

## Case 3 — a campaign answered by page or by phone

The same as case 1, except:

| Step | What differs |
|---|---|
| 9 | She chooses both. |
| 15 | The back of the card has the web address and QR code, and also the phone number with the offer code. The designer keeps one of them the most visible, because one thing to do is the rule. |
| 24 | Page responses are recorded as they happen. Callers who give the code are tallied by her. |
| 26 | The guide asks for the callers who gave the code, and for the customers. |
| 27 | The report shows both kinds of response, with hers marked. |
| 28 to 31 | The same figures as case 1. Those who responded on the page leave the cycle; a caller who gave the code is not known to the system and is mailed again. |

---

## Where this document had to choose

The flow documents do not settle these, and a use case cannot leave them open. Each is
a choice made here for the operator to confirm or change.

1. **When each mailing is read.** `report-flow.md` reads a mailing four weeks after it
   is sent; `list-flow.md` says responses keep arriving for six to eight weeks. Here,
   the first two mailings are read just before the next one, and the cycle as a whole
   eight weeks after the third.
2. **Who is left out of the second and third mailings.** Returned cards, anyone who
   responded, and anyone who asked not to be mailed. `list-flow.md` says the last two
   leave the cycle at once; returned cards "feed back into the list".
3. **The same card for all three mailings.** Nothing says whether the card may change
   inside a cycle. Here it does not.
4. **The address check has its own approval button.** `chat-flow.md` says paid things
   need one. The approval is recorded on the job that runs the check, with who
   approved, how many addresses, and the cost (implementation plan, step 4.8).
5. **The list in this example comes from the open directory.** That source is not yet
   measured or built. The operator's own first campaign uses it too: by the operator's
   rule (2026-12-10) the first campaign starts from an empty system and no held contact
   is loaded. Earlier requests not to be mailed were made to nevermisscall; they are
   carried in for that business before its first mailing (plan 18.3), and not into
   this campaign, which is another business's and starts with none.
6. **A card to her own address on every mailing.** The PRD says a card is mailed to the
   owner. Settled: on every mailing (PRD §6, rule 6).
7. **The word for the person.** The request for this document said "subscriber". The
   PRD says "owner", and its goal 7 says there is no subscription. This document keeps
   "owner".
8. **Approving is not sending.** The button records the approval; the cards are sent
   on the mailing's date by the existing drop, which the operator starts. A scheduled
   drop is not built for the first campaign.
9. **The response mode is chosen before the page's name** (steps 9 and 10). The name is
   required when the card is loaded, not when the mode is chosen.
