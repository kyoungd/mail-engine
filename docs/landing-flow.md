# The landing flow — from a card to a response that can be counted

*How a response gets back to the card that caused it. This is a design to work out, not
a description of built code. It covers two ways to respond: a landing page that we
host, and a phone call with no page at all. The PRD's FR-6 is the requirement; this is
how it is met. How the card itself is made is in `card-flow.md`.*

---

## The flow at a glance

```
1 Choose     the owner chooses how people respond: a page, a call, or both
2 Name       the business gets its address, once
3 Build      the page builder fills the standard page to match the card
4 Check      code checks the page
5 Look       the owner sees the page beside the chat
6 Publish    the page is frozen at approval and answers a code once its mailing is sent
7 Respond    a visit, a tap to call, a form, or a call that gives a code
8 Count      each response is recorded against its card
9 End        the offer ends; the page says so
```

Steps 2 to 6 happen only when the owner chose a page at step 1. A campaign whose only
response is a phone call has no page, and goes from step 1 to step 7.

## Two rules that hold throughout

- **The page is optional.** Some campaigns only ask the reader to call. Nothing in the
  flow requires a page.
- **A response should be countable, and the owner decides.** With a page, every card
  carries its own code. With no page, the guide recommends an offer code the caller is
  asked for. An offer code usually goes with a discount and adds a little friction, and
  some owners will not want one. A card with neither can still be mailed (decided
  2026-12-12, reversing the earlier rule). The guide says once, before approval, what
  is lost: the campaign can never show whether mail paid, and the only figure will be
  the owner's own count of new customers. The choice is recorded in the campaign's log.
  There is no confirmation box for it.
- **Calls go to the owner's own number.** A small business wants to build its own
  number. There is no separate tracked number, in this version or planned.

---

## 1. Choose

The guide asks how the owner wants people to respond, and says what each choice can and
cannot tell them.

| The reader responds by | What is printed on the card | What can be counted |
|---|---|---|
| **A page** | A web address and QR code carrying that card's own code | Each visit and each action, traced to the exact card and the business it was mailed to |
| **A call only, with an offer code** | The owner's own phone number and an offer code | How many callers gave the code, as the owner counts them. Not which business called. |
| **A call only, with no code** | The owner's own phone number | Nothing. Only the owner's own count of new customers. |
| **Both** | A page's address and code, and the phone number, with an offer code if the owner wants one | Both; a caller who gives the code is counted by the code |

The guide says this plainly when the owner chooses a call only: with an offer code it
can answer "does mail bring me customers?", the count depends on the owner asking
callers and is likely to be low, and it cannot say who called. With no code the
mailing cannot be measured at all. The guide recommends the code and the owner
decides.

## 2. Name

A business gets one address, and keeps it across campaigns:

```
smith-plumbing.<the shared domain>          the business's current page
smith-plumbing.<the shared domain>/K7X2Q    the same page, reached from one card
```

- **The name** is made from the business's name. The guide proposes it; the owner
  agrees. Two businesses cannot hold the same name.
- **The code is in the path,** not after a question mark. Most readers scan the QR
  code; some type the address, and a short path is easier to type.
- **One address per business, not per campaign.** The code identifies the card, and the
  card identifies the campaign, so a card from an old campaign opens that campaign's
  page.
- **The shared domain** is short, neutral, and not our own brand, because the reader
  sees it beside a business they may not know. An owner using their own domain can come
  later.
- **Nothing is set up per business.** One wildcard address record and one wildcard
  certificate cover every name.

## 3. Build

A dedicated role, the page builder, builds the page. The guide calls it once the card
is settled and hands it the card, the brief, and the business's details. Its rules are
in `page-design-rules.md`.

**The page is a standard page that the builder fills. It is not free HTML.** This is
where the page differs from the card. A printed card does nothing; a web page is public
and takes in data. So the sections are fixed, and the form, the tracking, and every
script are the same tested code on every page. A page cannot be built that loses a
response or sends a reader's details somewhere else.

| # | Section | Always shown |
|---|---|---|
| 1 | The headline, the same as the card's | Yes |
| 2 | The offer, with its end date if it has one | Yes |
| 3 | The one action: a call button, a short form, or both | Yes |
| 4 | Proof the business is real: licence number, years in the town, a review | When the owner has it |
| 5 | The business's name, town, and phone number | Yes |
| 6 | "Don't mail me again" | Yes |

The builder writes the words, chooses which optional sections appear, and carries over
the card's colours and photo. It does not write the form, the tracking, or any script.

The page is laid out for a phone first. Most readers arrive by scanning the code.

The action is the same thing the card asks for:

| Action | What happens |
|---|---|
| **Tap to call** | The phone opens with the business's number |
| **A short form** | Name and phone number, with an optional message, sent to the owner by email |

Nothing else in the first version: no booking calendar, no payment, no chat.

The builder's advice works as the card designer's does. A request that would hurt the
page is advised against, the owner may overrule, and the overrule is kept. A request
for something the standard page does not have (a second form, a script, a field beyond
the three) cannot be done.

## 4. Check

Because the page is filled and not written, most of what could go wrong cannot happen.
Code still checks what the builder supplied, before the owner sees it:

- every section that is always shown has its content,
- the headline, the offer, and the phone number are the ones on the card,
- the words carry nothing that would be read as code,
- a photo is one the owner supplied, held by us, and not loaded from another site.

## 5. Look

The owner sees the page beside the conversation, as a phone would show it, next to the
card it belongs to.

## 6. Publish

Approval covers the page with the card: the page is frozen at that moment, and a later
change is a new page for a later mailing. The page answers a card's code from the
moment that card's mailing is sent, because a code exists only once its card does.
Before that the owner sees the page in the pane.

The public pages and the site the owner logs in to are two applications in one
codebase, run as two processes, and answer on different domains; the private site's
host is not under the landing domain. A page built from an owner's content is never served
from the domain that holds a login.

## 7. Respond

| What the reader does | What is recorded |
|---|---|
| Opens the address with a code | A visit, against that card |
| Opens the address with no code | The business's current page, with no form. Not recorded: a visit with no card cannot be matched to anyone, and is never guessed onto a card. A link preview by a message app is not recorded either. |
| Taps to call | A tap, against that card. The call itself is not heard. |
| Sends the form | A response, against that card, and an email to the address the owner gave for leads |
| Asks not to be mailed again | A do-not-contact mark on that business, **for the customer whose page it is.** It is left out of every later mailing by that customer, and the mark survives deletion of the contact and a fresh fetch of the list. It says nothing about any other customer's mailings (decided 2026-12-12). |
| Calls and gives the offer code | Nothing, until the owner tells the guide (step 8) |

The page is served by us, so the request is the record. No outside analytics service is
involved.

What the form keeps: the name, the phone number, the message if there is one, the time,
and the card it came from. Nothing else is asked for. Every extra field costs
responses; that is established practice, not something we have measured.

A public form attracts junk. The first defence is a hidden field a person never fills
and a limit on how many times one code can send the form. The reader is not given a
puzzle to solve.

"Don't mail me again" works only from a page opened with a code, because the code is
what says which business is asking. A page opened with no code shows how to ask
instead.

A visit is weak evidence on its own. Phones and message apps open an address to show a
preview, and that is not a person reading. The tap and the form are the response; the
visit is context.

## 8. Count

- **Page responses** are counted as they happen.
- **Call responses** are counted by the owner. The guide asks how many callers gave
  the offer code, once, in the note it sends when a report is due (PRD FR-11), and
  records the owner's answer with the date. The report says this number is the owner's
  count and is likely to be low. With no offer code there is nothing to ask for but
  the owner's count of new customers.
- **The owner's own knowledge** is asked for too: how many of these became customers,
  and what they were worth. Without it the report stops at the response.

## 9. End

When an offer ends, its page says so in plain words and still shows how to reach the
business. An old card never opens a dead address or a different offer.

---

## What exists and what is new

| Step | Exists today | New |
|---|---|---|
| 1 Choose | — | The choice, and what each can tell |
| 2 Name | A code per card, made when the mailing is sent | The business's name; the code in the path |
| 3 Build | A landing page on a separate site, outside this repository | The standard page; the page builder; the page kept with the campaign |
| 4 Check | The card checker | A check of what the builder supplied |
| 5 Look | A preview page for a stored card | The page preview |
| 6 Publish | The approval that freezes a card | Serving public pages; two domains; freezing the page with the card |
| 7 Respond | Visit and action event types; matching a code to its card; the do-not-contact mark | Recording them directly, not through an outside service; the form and where a lead is kept; the "don't mail me again" link |
| 8 Count | Responses matched to a card; a notes field on a contact | The offer code; the owner's count; the outcome |
| 9 End | — | The ended-offer page |

## What this changes elsewhere

- **The card checker** refuses a card with no web address carrying the code only when
  the campaign has a page. For a call-only campaign it looks for the offer code. A
  missing offer code is a refusal today and becomes advice (plan 15.2): the owner may
  mail without one.
- **The database** needs a change: somewhere to keep a lead, a new kind of event for a
  sent form, and our own page as a recognised source of events beside the printer and
  the analytics service. A database change is the most carefully controlled kind of
  change in this repository and is planned and approved on its own.
- **The do-not-contact mark** gains a new way in, from a public page. Anything that
  writes that mark is in the same controlled tier.
- **The card flow** gains one item in the brief: how the reader responds.
- **The readout** reads a call-only campaign by card version, not by card.

## Open questions

1. **Where the pages are served from.** A public page needs a server the internet can
   reach. Whether the present site is public is not known to this document.
2. **The shared domain.** Not chosen.
3. **How much of a visit count is not people.** Unmeasured. Decides whether a bare
   visit is reported at all.
4. **The QR code.** Settled: the printer draws it for each card (plan C3, step 2.3).
5. **How long a reader's name and number are kept.** The form holds the owner's leads,
   not ours. What it collects is settled (step 7); how long it is kept is not.
6. **The offer code's shape:** how short, and whether it reads well aloud.
7. **A changed phone number.** Settled for now: once any mailing of a business is
   approved, its phone number and page name cannot be changed (plan 6.3). What an
   owner whose number really changes does is undecided.
8. **A call counted without the owner.** Settled 2026-12-12: not done. A separate phone
   number would count calls by itself, but the operator's view is that a small business
   wants callers on its own number. Calls are counted by the owner, with an offer code
   if they want one, or looked into by asking customers afterwards.
9. **Reserved page names.** A business can claim `app` or `www` as its page name today,
   which would clash with the private site's host, and the public site does not check
   that a request's host ends in the landing domain. Both are to be fixed before the
   first real mailing.

## Corrected 2026-12-10

Writing the implementation plan against the code changed four things above (plan §3,
C4, C5, C17 to C19): the lead email goes to an address the owner sets in a form, kept
on the business; the two sites are two applications; a visit with no code is not
recorded; and a page answers a code from the sending of its mailing. The ended page
depends on the offer's end date alone: ending a campaign does not take a page down
early.
