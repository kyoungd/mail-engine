# The card flow — from a hypothesis to a card ready to approve

*How a card is designed, start to end. Most of this is a design to work out; the
checker in step 5 is built, and the table at the end says what else exists. It covers
postcards only. A letter is a different print job and is left until a campaign needs
one. The PRD's FR-5 is the requirement; this is how it is met. The rules the designer
follows are in `card-design-rules.md`.*

---

## The flow at a glance

```
1 Brief      the guide hands the designer what the card is for
2 Start      the designer picks a starting layout
3 Draft      the designer writes the card and says why
4 Advise     the owner asks for changes; the designer advises, the owner decides
5 Check      code checks the print rules after every change
6 Look       the owner sees the card at true size beside the chat
7 Review     the designer checks its own card against the rules
8 Record     the card and what each choice rests on are kept
9 Load       the card becomes a variant, ready for a proof and approval
```

Steps 1 to 8 cost nothing and send nothing. The proof, the approval, and the sending
come after step 9 and are the existing approval flow (FR-7).

## Two roles

| Role | What it does |
|---|---|
| **The guide** | Talks with the owner. Holds the hypothesis. Hands the designer a brief and passes the owner's requests on. |
| **The designer** | Called by the guide. Writes the card. Gives the design advice. Never sends anything. |

A third role, the page builder, makes the landing page when the campaign has one
(`landing-flow.md`).

The owner talks to one guide. The designer is a second role behind it, with its own
instructions (`card-design-rules.md`), so that design advice is consistent and does
not depend on how a conversation happened to go.

## Three rules that hold throughout

- **The designer leads.** The owner supplies the facts about the business; the designer
  proposes the card. The owner does not start from a blank request.
- **Strong advice, then the owner decides.** It is the owner's money, and they may have
  seen something the designer has not. The designer is a consultant.
- **Only what cannot be printed is refused.** Everything else is advice the owner can
  overrule, and an overrule is kept in the card's record. That includes a card whose
  response cannot be traced: no page and no offer code. The designer advises strongly
  against it and says what is lost; the owner may still have it (PRD FR-6, decided
  2026-12-12).

---

## 1. Brief

The guide does not ask for a card until it can hand over all of this:

| In the brief | Where it comes from |
|---|---|
| The hypothesis | Agreed with the owner before any design (FR-2) |
| The offer | The owner, after the fit check |
| The business's details: name, phone, web address, licence number, town | The owner, once; kept for later cards |
| The size | 4x6 or 6x9; the designer recommends, the owner agrees |
| How the reader responds: a page, a call, or both | The owner (`landing-flow.md`, step 1) |
| For a comparison card: the card it is compared with, and the one thing that may differ | The hypothesis |

## 2. Start

The designer starts from a starting layout, not a blank page: two or three plain cards
kept as HTML, each already passing the checker.

| Starting layout | For |
|---|---|
| Headline-led | A problem or a loss stated plainly; the default |
| Offer-led | A priced or dated offer is the point of the card |
| Photo-led | The owner has a good photo of their own work or people |

The designer copies one and changes it freely. A starting layout is a place to begin,
not a form to fill in.

## 3. Draft

The designer writes the front and the back as HTML. This is the real card, not a
picture of one: the printer prints the HTML it is given.

With the draft the designer gives a few plain sentences on why the card looks the way
it does. It shows one card. A second is made only when the owner asks; choosing between
drafts invites choosing by taste, which works against the hypothesis.

Not used to make the card: image-generation models (they get text, sizes, and phone
numbers wrong), a drag-and-drop editor, or an outside design service.

## 4. Advise

The owner asks for changes in words. Each request is one of three kinds:

| Kind | Examples | What happens |
|---|---|---|
| Cannot be done | No tracking code; the wrong size | The checker refuses it. The designer explains. Nobody can overrule it. |
| Advised against | A second offer; the company history; the logo as the biggest thing on the card | The designer says no once, gives the reason, and offers what it would do instead. The owner may overrule. |
| The owner's choice | Colours, their photo, tone of voice, the wording of their own offer | Done without argument. |

When the owner overrules, the designer makes the change properly and records which rule
was set aside, what it advised, and what the owner chose. The readout names the
overrule when it reads the result.

Two things the designer refuses outright, beyond the print rules: writing what the
business cannot stand behind (an invented review, a guarantee the owner has not agreed
to, a claim about a competitor), and a second change on a card that is being compared
with another.

## 5. Check

After every change, code reads the card's HTML and returns a list of problems
(`service/card_check.py`). A problem either refuses the card or is advice.

| Problem | The card has | Result |
|---|---|---|
| `unknown_size` | A size other than 4x6 or 6x9 | Refused |
| `wrong_dimensions` | A front or back whose body is not the full-bleed size (6.25 x 4.25 in, or 9.25 x 6.25 in) | Refused |
| `missing_side` | An empty front or back | Refused |
| `no_mailer_code` | No web address on the back carrying the tracking code | Refused |
| `unknown_merge_variable` | A fill-in field that nothing supplies | Refused |
| `type_too_small` | Type under 12pt | Advice |
| `external_resource` | A script, stylesheet, font, or image loaded from another site | Advice |

A refused card goes back to the designer, not to the owner.

`no_mailer_code` is right only for a campaign with a landing page. A call-only campaign
has no web address on the card; the checker looks for the offer code instead and
reports `no_offer_code` (`service/card_check.py`).

**To change (decided 2026-12-12; plan 15.2):** `no_offer_code` is a refusal today. It
becomes advice, for a call-only card and for a card with both a page and a phone
number. The designer recommends the code and says once what is lost without it;
loading a card without one is recorded in the campaign's log as the owner's choice.
A card for a campaign with a page must still carry its code and QR block. Not built;
the checker's test changes with the operator's approval. `card-design-rules.md` still
lists an untraceable card as something nobody can overrule: the designer reads that
file on every call, so it is changed together with the checker and not before.

Two-card comparisons are not in the first version (PRD §5), so the brief's comparison
row and the refusal of a second change on a compared card do not apply yet.

The checker reads the HTML; it does not render it. It cannot tell whether text runs off
the card. Step 6 is what catches that.

## 6. Look

The owner sees the card at true size on a page beside the conversation, front and back,
with a sample code in place of the real one. It updates as the designer changes the
card. This is the canvas: the owner looks and talks; they do not drag things around.

The printer's own proof is still made before approval. It is the final check, not what
the owner waits on for each change of wording.

## 7. Review

Before a proof is asked for, the designer checks its own card against the rules and
tells the owner, in plain words:

- what the card asks the reader to do,
- which choices rest on research, which on established practice, and which are bets,
- anything the owner overruled,
- anything the checker advised.

## 8. Record

Each card is a folder: `front.html`, `back.html`, and `variant.json`. The record in
`variant.json` holds the hypothesis, the card this one came from, the one change
against it, what each choice rests on, what was rejected, and any overrule.

A card that has been approved for a mailing is frozen. A revision is a new card, and
the old one stays as the record of what was mailed. Until a mailing has approved it, a
card loaded again under the same name replaces the earlier load. A card's stored name
is the campaign's name and the card's, because card names are unique across the whole
system today; from plan 12.2 they are unique within a campaign.

## 9. Load

One step reads the card's folder, runs the checker, and creates the variant in the
database. It refuses a card the checker refuses. From here the existing flow takes
over: the printer's proof, the owner's approval of the exact audience, artwork, and
cost, and the sending.

---

## What exists and what is new

| Step | Exists today | New |
|---|---|---|
| 1 Brief | The hypothesis is required on every variant | The brief; the business's details kept as data |
| 2 Start | Eight finished cards in `creative/` | The starting layouts |
| 3 Draft | Cards as HTML, front and back | The designer role |
| 4 Advise | — | The three kinds of request; the overrule record |
| 5 Check | **The checker, built 2026-12-09** | A rendered image, to catch text that runs off the card |
| 6 Look | A preview page for a stored variant | The page beside the chat; preview before the card is stored |
| 7 Review | — | The designer's review |
| 8 Record | The folder and the `variant.json` notes; the freeze on approval | The overrule in the notes |
| 9 Load | Creating a variant by pasting JSON into a form | Loading from the folder, through the checker |

## Open questions

1. **Does the printer fetch an image or a font from another site?** *Answered
   2026-12-10:* yes, given an absolute public `https` address; images at 300 DPI at
   printed size, fonts as TTF or WOFF. Whether a script runs is not stated, so the
   checker refuses anything that can run or navigate and still only advises on a
   resource from another site. An owner's logo or photo is deferred from the first
   campaign (implementation plan, §3).
2. **A QR code on every card.** The PRD requires one (FR-6). *Answered 2026-12-10:*
   the printer draws it, from a `qr` block in the card's record, with a redirect address
   that differs for each card. Placement was confirmed on the test key the same day:
   the block's `x_in` and `y_in` are inches from the top-left corner of the side
   (implementation plan, step 2.3). Whether the live plan allows a per-card address
   is seen at the first real mailing.
3. **Where a card's folder lives.** *Settled 2026-12-10:* in the campaign's folder, at
   `cards/<card-name>/`. `creative/starting/` holds the starting layouts.
4. **How the card is rendered to an image** for step 5's missing half. A browser on the
   machine can do it; nothing is built.
5. **Postal and legal wording.** What a card must carry for a licensed trade is not
   known and is not in the rules.
6. **The owner's details beyond the first owner.** The existing cards have one
   business's phone and web address typed into the HTML.
7. **Which model is the designer,** and how the guide calls it.
