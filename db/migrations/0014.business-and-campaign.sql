-- The business and the campaign (docs/database-plan.md, 0014; chat-flow.md step 1).
-- A campaign is one question and everything that answers it. Nothing grouped a card
-- and its mailings before this.
--
-- "Business" is the PRD's owner. The word owner is avoided: contacts.owner_id
-- already means the sales partner who holds a contact.
--
-- DEV-ONLY until the verbs that write these land (TD-2's shape). The campaign link
-- on waves and variants is NULL for everything made before this, and stays NULL for
-- anything made outside a campaign: every reader must expect that.

create table businesses (
  id           uuid primary key default gen_random_uuid(),
  name         text not null,
  -- The part of the landing address before the shared domain. A DNS label:
  -- lowercase letters, digits, hyphens; no leading or trailing hyphen; 63 at most.
  page_name    text unique
               check (page_name ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'),
  phone_e164   text,
  web_address  text,
  licence      text,
  town         text,
  created_at   timestamptz not null default now()
);

create table campaigns (
  id                    uuid primary key default gen_random_uuid(),
  business_id           uuid not null references businesses(id),
  name                  text not null,
  status                text not null default 'draft'
                        check (status in ('draft', 'active', 'ended')),
  -- The hypothesis. NULL while a draft is still at the fit check.
  question              text,
  -- How the reader responds (landing-flow.md step 1). NULL until chosen.
  response_mode         text check (response_mode in ('page', 'call', 'both')),
  -- From the fit check; what the readout's verdict is measured against.
  customer_worth_cents  integer check (customer_worth_cents > 0),
  -- The campaign's folder (FR-10), relative to the campaigns root.
  folder                text not null unique,
  created_at            timestamptz not null default now(),
  unique (business_id, name)
);

create index campaigns_business_idx on campaigns (business_id);

alter table waves    add column campaign_id uuid references campaigns(id);
alter table variants add column campaign_id uuid references campaigns(id);

create index waves_campaign_idx    on waves (campaign_id)    where campaign_id is not null;
create index variants_campaign_idx on variants (campaign_id) where campaign_id is not null;
