# creative/ — postcard authoring workspace

These files are **sources for authoring, not runtime**. What actually prints is the
`creative` JSON stored on a variant row in the database — created once via the
Variants page (or `create_variant`) and immutable after that. Approval renders
exactly what the DB holds; nothing here is read by the app.

For the Direct Marketing chatbox, how a card is designed is in `docs/card-flow.md` and
the design rules are in `docs/card-design-rules.md`. `starting/` holds the two starting
layouts a new card is copied from (`headline-led`, `offer-led`): placeholder text, a
`qr` block, and an offer code, so one layout serves a campaign answered on a page, by
phone, or both. A copy goes to `cards/<card-name>/` in a campaign's folder and is
loaded with `python -m jobs.campaign_cli campaign card load`. The workflow below is
the manual one in use today.

## Workflow

1. Edit `front.html` / `back.html` in a variant folder (copy a folder for a new
   variant; git tracks the design history).
2. When ready, create the DB variant from these files — Variants page at
   `/variants`: name + hypothesis (required) + the creative JSON
   `{"front": "<file contents>", "back": "<file contents>", "size": "...",
   "mail_type": "..."}` per `variant.json`.
3. Submit a test drop on the Lob **test** key and judge the rendered PDF proof in
   the Lob dashboard (Test environment → Postcards). Redline here, repeat.
4. A DB variant is create-only. To revise a design, edit here and mint a NEW
   variant — the old one stays as the audit trail of what actually mailed.

## Rules every card must follow

- **`{{mailer_code}}` must appear in the tracking URL** — it is the entire
  attribution chain: `getnevermisscall.com/?r={{mailer_code}}` (note: the
  **getnevermisscall.com** domain — the main product site does not capture `?r=`).
- Public sales contact for new creative: **Call (805) 947-3256** (operator
  update, 2026-09-12). Existing variants with (888) 853-8575 need a NEW variant
  before reuse; preserve mailed/frozen variants. Do not promise SMS or AI
  handling on the 805 number without verifying its setup.
  History: the previous campaign number changed from (888) 866-9044 on 2026-07-14:
  that number is the main repo's reserved full-life TEST CALLER whose Twilio
  `sms_url` must stay EMPTY — wiring it live for the campaign broke the daily
  cycle test (the "set-then-recur" webhook mystery), and clearing it for the test
  left postcard responders texting into silence. Never print 866-9044.
- 4×6 full-bleed: body sized **6.25in × 4.25in** (0.125in bleed per edge); keep
  text inside ~0.4in padding. Lob reserves the address/IMb zone on the back —
  the proof render shows what survives.
- Recipient name/address and the return address are injected by the system
  (`seams/lob.py`) — never put addresses in the creative.
- Keep the variant's one-line hypothesis honest: the wave readout grades the
  copy against it.
