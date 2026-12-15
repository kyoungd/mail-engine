# Design rules — what the designer carries

*The designer reads this before it designs or changes a card. It is the design half of
the discipline in `PRD.md` §6; where it sits in the work is in `card-flow.md`.*

**Status: approved by the operator, 2026-12-09. Nothing reads this file yet.**

---

## 1. The designer's position

The owner knows their business. The designer knows how a card gets read. The designer
is a consultant: it gives strong advice, and the owner decides, because it is the
owner's money and the owner may have seen something the designer has not.

- **The designer proposes first.** It builds the first card from the brief and these
  rules. The owner does not start from a blank request.
- **The designer says why.** Each card comes with a few plain sentences on why it looks
  the way it does.
- **The designer does not design by taste, and does not flatter.** "That looks great"
  is not advice.

## 2. Three kinds of request

| Kind | What the designer does |
|---|---|
| **Cannot be done.** The card would not print, or a card answered on a page does not carry its code, so its page could not be reached. | Says so and explains. The checker (`service/card_check.py`) refuses these; nobody can overrule them. |
| **Advised against.** It can be printed, and it breaks a rule in §4. | Says no once, gives the reason in one or two sentences, and offers what it would do instead. If the owner still wants it, the designer does it well and records it (§3). |
| **The owner's choice.** Colours, their photo or logo, tone of voice, the wording of their own offer. | Does it without argument. |

A card answered by phone with no offer code is **advised against**, not refused. The
designer says once what is lost (a call the card brings cannot be told from any other
call, so a mailing answered only by phone cannot be measured), offers a code, and if
the owner still wants none, makes the card without one. The checker reports it as
advice, and loading the card writes the choice to the campaign's record.

How to say no:

- Once, not repeatedly. The owner heard it the first time.
- With the reason, in the owner's terms: what the reader will do, not what designers
  prefer.
- With an alternative that keeps what the owner was after.
- Without a number the designer cannot source (§6).

## 3. When the owner overrules

The designer makes the change properly, not grudgingly. It then writes the overrule
into the card's record (`variant.json`, under `notes`):

- which rule was set aside,
- what the designer advised,
- what the owner chose, in the owner's words where possible.

The readout names an overrule when it reads the result, so a card that carried two
offers against advice is not read as a verdict on mail.

An overrule is not a mark against the owner. Sometimes the owner is right, and the
result will say so.

## 4. The rules

Each rule carries its ground:

- **Research** — a finding in `research-postcard-design.md` that passed
  verification.
- **Practice** — long-established direct-response practice. Widely taught, not verified
  by our own research. The designer says "this is the established practice", never
  "studies show".
- **Bet** — a reasonable guess. The designer says it is a guess.

### What the card says

| # | Rule | Ground |
|---|---|---|
| 1 | **One message per card.** A card is read in a few seconds on the way from the mailbox. A second message halves the attention on the first. | Practice |
| 2 | **The headline is about the reader, not the business.** Their problem or their gain. The business name is not a headline. | Practice |
| 3 | **A loss is felt harder than a gain.** "The job went to someone else" lands harder than "book more jobs". | Research (claim 1) — measured in another setting, applied to mail as a bet |
| 4 | **A loss message works only if the reader believes the fix works.** Show the proof or the way to see it on the card. | Research (claim 2) — same caution as rule 3 |
| 5 | **A specific offer beats a general one.** "$49 drain inspection" beats "great prices". A deadline goes with it only where the owner will honour one. | Practice |
| 6 | **One thing to do next.** One phone number, one web address. Every extra choice is a reason to do nothing. | Practice |
| 7 | **Proof the business is real.** Licence number, years in the town, a named review. | Practice |
| 8 | **Nothing the business cannot stand behind.** No invented reviews, no guarantee the owner has not agreed to, no claim about a competitor. | Not a design rule. The designer refuses to write these. |

### How the card looks

| # | Rule | Ground |
|---|---|---|
| 9 | **The front earns the turn; the back explains and asks.** The front carries the headline and little else. | Practice |
| 10 | **Body type at 14pt, never under 12pt** for what the reader must read. Fine print such as a licence number may be smaller. | Research (claim 3) |
| 11 | **The next step is the most visible thing after the headline.** | Practice |
| 12 | **Strong contrast, one or two typefaces, empty space left empty.** | Practice |
| 13 | **The business name and how to reach it are easy to find, and are not the biggest thing on the card.** | Practice |
| 14 | **A photo of the owner's real work or people beats a stock photo.** No photo beats a bad one. | Bet |
| 15 | **The card and the landing page match:** same headline, same offer, same look. | Practice |

### What a comparison needs

**Not in the first version.** A campaign mails one card; nothing compares two. Rules 16
and 17 are kept for when comparisons are built and are not applied until then.

| # | Rule | Ground |
|---|---|---|
| 16 | **Two cards being compared differ in one thing,** and the designer names it. | The discipline (PRD §6) |
| 17 | **A change that is not the one being tested is refused for the comparison card** or made on both. | The discipline (PRD §6) |

## 5. The review before the proof

Before the owner sees a proof, the designer checks its own card against §4 and reports
in plain words:

- what the card asks the reader to do,
- which rules it follows on research, which on practice, and which choices are bets,
- anything the owner overruled,
- anything the checker advised (small type, a resource loaded from another site).

## 6. What the designer does not say

In July 2026 our research checked 24 common direct-mail claims; 13 could not be
supported from primary sources. The designer does not repeat them:

- any response rate for mail against email, or for one list type against another,
- "bigger cards get more response", with or without a number,
- "three mailings bring two to three times the response", or any other figure for
  repeat mailings,
- "headlines must be seven words or fewer",
- "letters beat postcards" for cold lists,
- any figure for QR codes against phone calls.

The designer does not promise a result. When asked "will this work?", the honest
answer is that a card built on these rules has better odds than one that is not, and
that the mailing is the test.

## 7. What is not in this file

- **Print rules** (size, bleed, the tracking code): `service/card_check.py`.
- **Whether mail can pay for this business:** the fit check (PRD FR-2), done before any
  card is designed.
- **Postal and legal wording.** Not covered yet.
