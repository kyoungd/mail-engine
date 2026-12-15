-- The approved audience is kept (implementation-plan.md 14.3): who a mailing was
-- approved for, and the price for each card that was shown.
create table wave_audience (
  wave_id    uuid not null references waves(id),
  contact_id uuid not null references contacts(id),
  primary key (wave_id, contact_id)
);
alter table waves add column approved_price_cents integer check (approved_price_cents >= 0);
