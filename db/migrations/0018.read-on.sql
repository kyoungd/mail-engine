-- The day a mailing is read (implementation-plan.md 6.1; correction C11): the first
-- two mailings of a cycle are read just before the next one, the third eight weeks
-- after it. NULL for every mailing made outside a cycle.
-- Writers: plan_cycle, reschedule_mailing. Readers: the strip, the guide (when to
-- ask), the report (which marks figures "so far" before this date).
alter table waves add column read_on date;
