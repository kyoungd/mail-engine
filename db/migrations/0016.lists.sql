-- The list (implementation-plan.md 4.3; list-flow.md; corrections C6 and C8).
-- Additive: nothing existing is changed.

-- Every fetch from a source is remembered, so the same data is not fetched twice
-- (list-flow.md step 4). Writer: record_fetch. Readers: find_fetch, the list report.
create table list_fetches (
  id          uuid primary key default gen_random_uuid(),
  source      text not null,
  release     text not null,
  criteria    jsonb not null,
  fetched_at  timestamptz not null default now(),
  rows        integer not null check (rows >= 0),
  path        text not null
);
create index list_fetches_lookup_idx on list_fetches (source, release);

-- The third intake table: the shape of the two that exist (0008), plus what the
-- directory says about the record. list_key is 'overture-<the directory's id>'.
-- Writers: load_list (the shared columns) and build_list (the directory's columns).
-- Readers: the audience, the list report.
create table intake_overture (
  id             uuid primary key default gen_random_uuid(),
  list_key       text not null unique,
  contact_id     uuid not null references contacts(id),
  business_name  text,
  contact_name   text,
  trade          text,
  trades         text[] not null default '{}',
  license_class  text,
  phone_e164     text,
  email          text,
  addr_line1     text,
  addr_line2     text,
  addr_city      text,
  addr_state     text,
  addr_zip       text,
  segment        text,
  do_not_mail    boolean not null default false,
  is_primary     boolean not null default false,
  std_addr_line1 text,
  std_addr_line2 text,
  std_addr_city  text,
  std_addr_state text,
  std_addr_zip   text,
  delivery_point text,
  deliverability text,
  std_verified_at timestamptz,
  ingested_at    timestamptz not null default now(),
  overture_id    text,
  category       text,
  confidence     double precision,
  source_licence text
);
create index intake_overture_contact_idx on intake_overture (contact_id);
create unique index intake_overture_primary_key on intake_overture (contact_id)
  where is_primary;
create index intake_overture_phone_idx on intake_overture (phone_e164);
create index intake_overture_dp_idx    on intake_overture (delivery_point);

-- A list is a selection of contacts for one campaign, not a copy of the data.
-- `counts` holds what was set aside BEFORE loading, by reason, plus the owner's
-- exclusions and any trim to size: those records never became contacts, so the
-- database cannot count them later (C6). Writers: build_list, decline_check.
-- Readers: the list report.
create table lists (
  id                 uuid primary key default gen_random_uuid(),
  business_id        uuid not null references businesses(id),
  campaign_id        uuid not null references campaigns(id),
  fetch_id           uuid not null references list_fetches(id),
  criteria           jsonb not null,
  counts             jsonb not null,
  check_declined_at  timestamptz,
  created_at         timestamptz not null default now()
);
create index lists_campaign_idx on lists (campaign_id, created_at);

create table list_members (
  list_id     uuid not null references lists(id),
  contact_id  uuid not null references contacts(id),
  primary key (list_id, contact_id)
);
create index list_members_contact_idx on list_members (contact_id);

-- A long job run for a campaign: a list fetch, an address check. An address check
-- is a paid act, so its row also records who approved it and what it cost (C8).
-- Writers: open_job, finish_job, fail_job, mark_delivered. Readers: the guide's loop
-- (results not yet told to the guide), job_status.
create table campaign_jobs (
  id            uuid primary key default gen_random_uuid(),
  campaign_id   uuid not null references campaigns(id),
  kind          text not null,
  status        text not null default 'running'
                check (status in ('running', 'done', 'failed')),
  started_at    timestamptz not null default now(),
  finished_at   timestamptz,
  result        jsonb,
  error         text,
  approved_by   text,
  cost_cents    integer,
  delivered_at  timestamptz
);
-- One running job for a campaign and kind.
create unique index campaign_jobs_one_running on campaign_jobs (campaign_id, kind)
  where status = 'running';
create index campaign_jobs_campaign_idx on campaign_jobs (campaign_id, started_at);
