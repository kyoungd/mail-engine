-- The conversation (implementation-plan.md 3.4; chat-flow.md; correction C9).
--
-- A SITTING is one model conversation. Inside a sitting the provider's own blocks are
-- kept and replayed unchanged, because the provider's reasoning blocks are only valid
-- in the conversation that produced them. A new sitting starts from the campaign's
-- state file, not from these rows. The rows of earlier sittings are kept for the
-- owner to read.
--
-- `text` is what the owner saw. `blocks` is what the model needs to continue: for a
-- guide message, the provider's content, opaque to everything but its adapter; for a
-- tool message, our own list of results. Additive; nothing existing changes.

create table campaign_messages (
  id           bigint generated always as identity primary key,
  campaign_id  uuid not null references campaigns(id),
  sitting      integer not null check (sitting > 0),
  role         text not null check (role in ('owner', 'guide', 'tool')),
  text         text not null default '',
  blocks       jsonb,
  -- What the pane was told to show with this message, or NULL.
  pane         jsonb,
  created_at   timestamptz not null default now()
);

create index campaign_messages_sitting_idx on campaign_messages (campaign_id, sitting, id);

-- A warning from the fit check that the owner chose to go past (3.6). The readout
-- names it (10.4). Kept on the row, not in the state file, so a rewrite of the file
-- cannot lose it.
alter table campaigns add column fit_warning text;

-- Sittings numbered up to and including this one are closed: their state file is
-- written, and the next message opens a new sitting. A sitting also closes by going
-- idle; this column is how "Done for today" and the idle close are remembered.
alter table campaigns add column sittings_closed integer not null default 0;
