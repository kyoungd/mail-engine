# The list flow — from a request to a list ready to mail

*How a mailing list is built from public data, start to end. This is a design to work
out, not a description of built code. It covers the first source only: the Overture open
directory of businesses. Further sources are added one at a time and follow the same
flow. The PRD's FR-3 and FR-4 are the requirement; this is how it is met.*

---

## The flow at a glance

```
1 Ask        the guide gets the questions answered
2 Translate  the answers become search criteria
3 Preview    categories, a sample, and the count; the owner agrees
4 Recall     has this already been fetched?
5 Fetch      a filtered slice is pulled from the remote files
6 Convert    the slice becomes the standard intake file
7 Load       one business, one contact
8 Clean      records are set aside, each with its reason
9 Select     the owner's list is a selection of contacts
10 Check     addresses are checked with the post office, if asked
11 Report    what was found, what was set aside, what is ready
12 Cycle     three mailings, then the list rests
13 Export    the owner can take the list with them
```

Steps 1 to 3 cost nothing and fetch nothing. The owner's yes at step 3 is what starts
the download.

## The queue

What is downloaded does not go straight into a campaign. It goes into a queue and moves
through it one stage at a time. A campaign only ever receives records that reached the
end.

```
downloaded ─► queued ─► deduplicated ─► cleaned ─► filtered ─► ready ─► pushed into the campaign
                              │             │           │
                              └─────────────┴───────────┴──► set aside, with the reason
```

| Stage | What is done | Steps below |
|---|---|---|
| Queued | The fetched records are held, untouched, as they arrived | 5–6 |
| Deduplicated | One business, one contact; a business already held is matched, not added again | 7 |
| Cleaned | Malformed, closed, and doubtful records are set aside | 8 |
| Filtered | Do-not-contact, the owner's exclusions, and the post office's address check unless the owner declined it | 8, 10 |
| Ready | What is left is the list; the owner is shown the counts | 9, 11 |
| Pushed into the campaign | The ready list becomes the campaign's audience, for the owner to approve | 12 |

Three rules hold at every stage:

- **A record moves forward or is set aside; it is never dropped silently.** Each
  set-aside record keeps the stage it stopped at and the reason. A record set aside
  before it is loaded (no address, no phone, malformed, closed, doubtful, a chain, a
  duplicate) is kept in a file beside the fetched file, and the counts by reason are
  kept on the list. A record set aside after loading is a contact, and is counted from
  the database.
- **Nothing skips a stage.** A record cannot be pushed into a campaign without passing
  every stage before it.
- **The queue can be looked at.** At any moment the guide can say how many records are
  at each stage and how many were set aside, and why.

---

## 1. Ask

People forget details when they ask for a list. The guide does not fetch until each of
these is answered, and it asks for whichever is missing.

| Question | Why it is asked |
|---|---|
| What kind of business? | In the owner's words. Turned into categories at step 2. |
| Where? | A city, a radius around a point, or postcodes. |
| How many, or what monthly budget? | Decides how far the list has to stretch. |
| Who to leave out? | Chains, existing customers, anyone who asked not to be contacted. |
| Check addresses with the post office? | Recommended, and the default. Costs money per address; saves wasted postage. The owner can decline. |

## 2. Translate

The guide turns the answers into criteria the source understands.

- **Kind of business → categories.** The directory has about 280 simple categories and
  about 2,300 detailed ones, and one trade can sit under several. The guide proposes the
  categories; it does not pick silently.
- **Where → a rectangle on the map.** The source is searched by map coordinates. A
  rectangle around a state or city catches some neighbours, so the result is trimmed
  afterwards by the state and postcode in each address.
- **Which fields.** Only what a mailing needs: name, address, phones, website, category,
  the confidence score, and the operating status.

## 3. Preview

Before anything is downloaded, the guide shows the owner:

- the categories it chose, in plain words
- the count of matching businesses
- a sample of about ten
- what that count means against the budget, allowing for the cycle (step 12): a list is
  mailed three times, so 300 cards a month carries a list of about 300 through one
  cycle in three months, and 1,400 businesses is more than a year of mailings

The owner agrees, or changes the criteria and sees a new preview. Counting is cheap, so
this can be repeated freely.

## 4. Recall

What has been fetched before for this customer is remembered, so the same data is not
fetched twice for them. **Nothing is recalled across customers** (PRD SR-1, decided
2026-12-12): a fetch made for one customer is never reused for another, even though
the source is public.

- Every fetch is recorded: the customer, the source, its release, the criteria, the
  date, the row count, and the file it produced.
- If an earlier fetch of the same release for the same customer already covers the
  area and categories asked for, it is reused.
- The directory publishes a new release regularly. A remembered fetch carries its
  release, and the guide says how old it is. When to refresh is an open question (below).

## 5. Fetch

The slice is pulled with DuckDB, used as a standalone tool. It is not part of the
project's code and not one of its dependencies.

- DuckDB reads the directory's files where they sit, in public cloud storage. No account
  is needed and nothing is charged.
- The criteria from step 2 go into one query. Only the matching rows and the wanted
  fields are transferred.
- The result is written to a file beside the repository, never in it, in a folder named
  for the release. This is the same arrangement the DNC files already use, where the
  folder name is the version. Under it, each customer's fetches are kept in the
  customer's own folder (plan 12.6).
- The fetched file is kept permanently. It is the record of exactly what a mailing was
  built from.

## 6. Convert

Each source has an adapter that turns its file into the one standard intake file the
loader accepts. Two exist today, for the California licence list and the California
business-name filings. The directory gets a third.

The adapter maps the directory's fields to the standard ones and does nothing else. In
particular:

- the directory gives an address as one line of free text, which is split and carried as
  given; it is not corrected here
- a record can have several phones; the first identifies the business (settled,
  question 2 below)
- the directory's category is mapped to the trade the rest of the system uses

## 7. Load

The existing loader takes the standard file. It already does what is needed:

- phones are normalized to one format
- a business already held **by this customer**, matched by phone, is attached to, not
  duplicated
- a business this customer has marked do not mail stays marked; loading never clears it

A contact is one phone number within one customer's data. A business that is in two of
a customer's sources becomes one contact with two sources behind it. The same business
fetched for two customers is two unrelated contacts (PRD SR-1).

**To change (decided 2026-12-12):** today the contact table holds one row for each
phone number across the whole database (`contacts_phone_unique`), and the do-not-mail
mark and its tombstone carry no customer. Contacts, marks, and tombstones become the
customer's own, unique within the customer. This is a change to the contact and
suppression tables, the most carefully controlled kind in this repository, and it is
built before the first real mailing so that the first list lands in the right shape.

## 8. Clean

A record that should not be mailed is set aside, not deleted, and its reason is kept.

| Reason | How it is known |
|---|---|
| No usable address | Missing street, city, or postcode |
| No phone | Nothing to identify the business by |
| Malformed | A phone or postcode that does not parse |
| Marked closed | The directory's operating status |
| Doubtful | The directory's confidence score below a threshold |
| Duplicate | Same phone as a record already held |
| Do not contact | The existing suppression marks |
| Left out by the owner | The exclusions from step 1 |

## 9. Select

A list is a selection from the customer's own contacts. Within one customer the data is
held once: two campaigns of the same customer that want the same businesses do not
cause two downloads or two copies.

**Across customers nothing is held once** (PRD SR-1, decided 2026-12-12, replacing the
earlier "the data is held once"). Each customer has their own contacts, their own
fetched files, their own address-check results, and their own do-not-contact marks.
A customer's list is never visible to, or reused for, another customer.

## 10. Check

Addresses are checked with the post office before mailing. This is the guide's
recommendation and the default: check, then send. An owner who would sooner just mail
can skip it, and the guide says plainly that it thinks that is a mistake and why.

- The check runs last in the filtered stage, after the free filters have removed
  everything they can, so only records that would otherwise be mailed are paid for.
- If it is skipped, that choice is kept in the campaign record, and the readout counts
  the returned cards against it.

- The check is run on the selected list only, never on the whole database.
- The guide states the cost before running it and what skipping it is likely to waste.
- An address that fails is set aside with that reason.

## 11. Report

The guide tells the owner, in plain words:

- how many were found
- how many were set aside, by reason
- how many are ready to mail
- how old the data is

Then the campaign moves on to its card. The fit check and the question came before
the list (`chat-flow.md`, the strip).

## 12. Cycle

A list is not mailed once and dropped, and it is not mailed forever.

- **Three mailings** to the same list, **four weeks apart.**
- **Then a rest of six months**, during which that list is not mailed.

These are defaults the owner can change. The spacing is taken from common practice:
published guidance clusters at three to four weeks between mailings, with three
mailings over six to eight weeks as the usual sequence, and four weeks keeps a monthly
budget even. The rest period has no agreed figure in published guidance; six months is
the operator's own practice, and it stays inside the one published ceiling found, of
four to six mailings a year to the same cold list. Responses to a mailing to businesses
can keep arriving for six to eight weeks, so a cycle is read after the rest has begun,
not on the day of the third mailing: the first two mailings are read just before the
next one, and the cycle eight weeks after the third.
- **Then it can be mailed again**, after being refreshed against the source and cleaned
  again, since businesses close and move during the rest.

The guide keeps the calendar: which mailing of the cycle a list is on, when the next is
due, and when a resting list becomes available again. A resting list is kept out of new
audiences. Anyone who responded or asked not to be contacted leaves the cycle at once.

Each mailing in the cycle is proposed by the guide and approved by the owner. Nothing
is mailed on a standing schedule.

### Contacts are kept and come round again  *(decided 2026-12-12)*

A small company's market is a few thousand addresses, not an endless supply. And
silence is mostly timing: research from the Ehrenberg-Bass Institute puts the share of
business buyers who are in the market in any one quarter at about 5%. A business that
ignored a card in March may need the service in November. So a contact is not used
once and thrown away.

- **Every contact stays** in the customer's data with its history: when it was mailed,
  which card, and any response. It becomes available again when its rest ends, this
  year, next year, and the year after.
- **Slices take turns.** A list larger than the monthly amount is divided into slices
  of that size, in a fixed order. Each cycle goes to the next slice. The first slice
  comes round again only when every slice has had a turn and its own rest has passed.
  With 3,000 businesses and 300 cards a month that is ten slices and about two and a
  half years for one round, at a steady spend.
- **A slice is refreshed before it is mailed again.** The source is fetched again for
  this customer. Businesses that closed or moved drop out; new ones join the waiting
  slices; every do-not-contact mark and every responder stays out. The owner is shown
  what changed. The address check, if the owner uses it, is offered for the changed
  addresses only.
- **Responders leave the prospecting audience** and stay in the owner's records. They
  are the owner's leads to follow up, not strangers to prospect.
- **When to stop** is advised from the running total, not from one cycle
  (`report-flow.md`, step 8).

No published figure was found for how long to rest a contact or for how many years to
keep mailing one that never answers. The six months and the two-cycle stopping advice
are judgments, and the guide says so.

**To change:** today a list larger than the size is trimmed once and the contacts
beyond it are removed from the list, with only their count kept
(`service/campaigns.py`, `plan_cycle`). They are kept as the waiting slices from
plan 15.4, before the first real mailing, so that the first real list is never
trimmed away. The rest and the turn-taking are plan 11.1 and stage 17.

## 13. Export

The list is the owner's. They can export it, along with everything else of theirs.

- An exported list carries each record's set-aside reason and do-not-contact mark, so
  the marks are not lost by leaving.
- Each record carries the source it came from. A source's terms of use travel with the
  data, and the guide says what they are at export.

---

## What exists and what is new

| Step | Exists today | New |
|---|---|---|
| 1–3 Ask, translate, preview | — | The guided questions, the category proposal, the count |
| 4 Recall | Dated folders for DNC files | A record of fetches |
| 5 Fetch | — | The DuckDB query |
| 6 Convert | Two adapters and the standard intake file | A third adapter |
| 7 Load | The loader, phone-unique contacts, suppression | Registering the new source |
| 8 Clean | Duplicates and suppression | Closed, doubtful, and kept reasons |
| 9 Select | Audience filters for a mailing | The owner on a list |
| 10 Check | The address checker | The cost stated first |
| 11 Report | Loader counts | The plain-words summary |
| 12 Cycle | A three-mailing sequence per contact in the old mail system | The rest period and the calendar |
| 13 Export | — | The export, with marks and sources |

## Open questions

1. **How good is the directory?** Measured 2026-12-10 with
   `scripts/measure-directory.py`, release 2026-11-18.0, California, matched on phone.
   - The directory holds 1,759,773 California places with a phone (1,457,086 distinct
     phones). The licence file holds 81,988 distinct phones.
   - **It holds 15,727 of them: 19%.** By trade: roofer 30%, hvac 25%, plumber 22%,
     landscaper 20%, electrician 16%, painter 13%. The directory is a list of
     businesses with a public presence; most licensed contractors are not in it.
   - **Where both hold a business, the postcodes agree for 68%.** Nearly a third
     differ, which is the case for the address check.
   - The directory's confidence does not separate good records from bad: postcode
     agreement is 55% to 71% in every band, and licensed and unlicensed phones have the
     same spread (median 0.92). Only the lowest band (below 0.1) is visibly worse (54%).
   - 3% of phones belong to a place marked permanently closed; 18% carry no operating
     status at all, which is not the same as closed.
   - 0.07% of places list more than one phone; 8% carry a brand (a chain).

   So: the directory is a workable source for "businesses of a kind in an area". It is
   a poor source for "licensed contractors", which the licence list already is.
2. **Which phone identifies a business** when a record lists several? Settled: the
   first. Seven places in ten thousand list more than one.
3. **What confidence score counts as doubtful?** Settled from the measurement: below
   0.1 (`DIRECTORY_DOUBTFUL_BELOW`). Confidence is a weak signal; the address check
   protects a mailing, not this number.
4. **When is a remembered fetch too old?** On every new release, or after a set time.
5. **Which trades does the first version cover,** and which directory categories map to
   each?
6. **The licence per record.** The directory's own documentation allows commercial use,
   with the licence depending on where each record came from; one catalog page labels it
   differently. To be settled at the source before the data is relied on.
7. **Export and a source's terms.** Some public records restrict commercial use or
   passing the data on. Whether such a source can be exported at all is decided when
   that source is added.
8. **Registering a new source needs a database change.** Each source has its own intake
   table today. That is the most carefully controlled kind of change in this repository
   and is planned and approved on its own.
