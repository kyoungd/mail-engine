-- The businesses beyond the size are kept (implementation-plan.md 15.4). A list's
-- ready members are numbered into slices when its cycle is planned; nobody is deleted.
-- Empty means not yet planned, or not ready when it was.
alter table list_members add column slice integer check (slice > 0);
create index list_members_slice_idx on list_members (list_id, slice);
