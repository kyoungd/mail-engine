-- Each customer's data kept apart (implementation-plan.md 12.2; PRD SR-1).
-- Adds columns and narrows four uniqueness rules; removes no column and no row.
-- business_id is optional: empty means a row of the older engine, which has no
-- customer until stage 18 removes it.
-- Writers: load_list (contacts, intake_overture), ensure_seed_contacts (contacts),
-- record_fetch (list_fetches), suppress and carry_refusals (suppression_tombstones).
-- Readers: load_list, find_fetch, build_list, the audience, carry_refusals.
alter table contacts               add column business_id uuid references businesses(id);
alter table intake_overture        add column business_id uuid references businesses(id);
alter table list_fetches           add column business_id uuid references businesses(id);
alter table suppression_tombstones add column business_id uuid references businesses(id);

-- one row for each phone: across the older engine's rows, and within each business
drop index if exists contacts_phone_unique;
create unique index contacts_phone_unique on contacts (phone_e164)
  where phone_e164 is not null and is_seed = false and business_id is null;
create unique index contacts_business_phone_unique on contacts (business_id, phone_e164)
  where phone_e164 is not null and is_seed = false and business_id is not null;

-- a seed key within a business
alter table contacts drop constraint contacts_seed_key_key;
create unique index contacts_seed_key_key on contacts (seed_key)
  where business_id is null;
create unique index contacts_business_seed_key on contacts (business_id, seed_key)
  where business_id is not null;

-- a directory record within a business
alter table intake_overture drop constraint intake_overture_list_key_key;
create unique index intake_overture_list_key_key on intake_overture (list_key)
  where business_id is null;
create unique index intake_overture_business_list_key on intake_overture (business_id, list_key)
  where business_id is not null;

-- a card's name and a mailing's name within their campaign
alter table variants drop constraint variants_name_key;
create unique index variants_name_key on variants (name) where campaign_id is null;
create unique index variants_campaign_name_key on variants (campaign_id, name)
  where campaign_id is not null;
drop index waves_name_active_key;
create unique index waves_name_active_key on waves (name)
  where status <> 'cancelled' and campaign_id is null;
create unique index waves_campaign_name_active_key on waves (campaign_id, name)
  where status <> 'cancelled' and campaign_id is not null;

create index contacts_business_idx        on contacts (business_id) where business_id is not null;
create index intake_overture_business_idx on intake_overture (business_id);
create index list_fetches_business_idx    on list_fetches (business_id, source, release);
create index suppression_tombstones_business_phone_idx
  on suppression_tombstones (business_id, phone_e164) where phone_e164 is not null;
create index suppression_tombstones_business_list_key_idx
  on suppression_tombstones (business_id, list_key) where list_key is not null;
