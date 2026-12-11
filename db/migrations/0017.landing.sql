-- The landing page's records (implementation-plan.md 5.2; landing-flow.md steps 7, 8;
-- corrections C4 and C18). Additive: nothing existing is changed.

-- Our own page becomes a source of events, beside the printer and the analytics
-- service. The value is not used in this migration.
alter type event_source add value 'landing';

-- Where a sent form is emailed. Set by the owner in a form, never by the guide (C4).
-- Writer: set_lead_email. Readers: submit_lead, load_card.
alter table businesses add column lead_email text;

-- A sent form. What it keeps: the name, the phone, the message if there is one, the
-- time, and the card it came from. Nothing else is asked for (landing-flow.md step 7).
-- Writer: submit_lead. Readers: the report, which lists them and marks any not
-- emailed; the export.
create table leads (
  id            uuid primary key default gen_random_uuid(),
  piece_id      uuid not null references pieces(id),
  contact_id    uuid not null references contacts(id),
  campaign_id   uuid not null references campaigns(id),
  business_id   uuid not null references businesses(id),
  name          text not null,
  phone         text not null,
  message       text,
  submitted_at  timestamptz not null default now(),
  emailed_at    timestamptz
);
create index leads_campaign_idx on leads (campaign_id, submitted_at);
create index leads_piece_idx    on leads (piece_id);
