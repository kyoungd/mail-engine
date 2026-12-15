-- What the guide costs (implementation-plan.md 14.2): tokens and the model, on each
-- guide message. Empty on owner and tool rows and on rows written before this.
alter table campaign_messages
  add column input_tokens       integer,
  add column output_tokens      integer,
  add column cache_read_tokens  integer,
  add column cache_write_tokens integer,
  add column model              text;
