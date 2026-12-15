-- The record of a campaign (implementation-plan.md 14.1). Rows are only ever added:
-- a trigger refuses any update or delete.
create table campaign_log (
  id          bigint generated always as identity primary key,
  campaign_id uuid not null references campaigns(id),
  at          timestamptz not null default now(),
  actor       text not null check (actor in ('guide', 'owner', 'system')),
  actor_email text,
  action      text not null,
  detail      jsonb not null default '{}'
);
create index campaign_log_campaign_idx on campaign_log (campaign_id, id);

create function campaign_log_is_append_only() returns trigger language plpgsql as $$
begin
  raise exception 'campaign_log is append-only';
end $$;
create trigger campaign_log_no_change before update or delete on campaign_log
  for each row execute function campaign_log_is_append_only();
