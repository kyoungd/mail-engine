"""Judgment parameters (judgment job §4). Start values from the design; injectable so
tests can move a threshold without touching a rule. The runtime-tunable config table
(parameter history as events) is a later enhancement — these defaults are the source
today."""

import os
from dataclasses import dataclass
from uuid import UUID

# The house account's partner row (partner-lead-assignment.md §7, S-11): a fixed,
# migration-seeded uuid — what every return-to-house set_owner call targets, what
# S-8's genesis rule resolves to, and what _resolve_recipient's YOUNG branch returns.
# Must equal the id seeded by db/migrations/0009.partner-custody.sql. Nobody invents
# this value; everybody imports it.
HOUSE_PARTNER_ID = UUID("00000000-0000-4000-8000-000000000001")

# DNC scrub cadence (partner-lead-assignment.md §6/S-9): re-check a contact when its
# stamp is older than this. 21 days keeps every dialable contact inside the federal
# 31-day safe-harbor window with margin for missed runs.
DNC_RECHECK_DAYS = 21

# A partner-supplied snapshot must reach us within this many days of the FTC's own
# file date: the portal serves only the CURRENT file, so a genuine fresh download is
# always fresh-dated. A wide gap means the upload is a stale download, not today's.
SNAPSHOT_MAX_AGE_DAYS = 2
# Refuse a file dramatically smaller than the newest accepted snapshot for the same
# area code — the silent under-block the registry seam is written against. Applies
# only once a prior exists; the first file for a code establishes the baseline.
SNAPSHOT_MIN_LINE_RATIO = 0.5

# The assignment gate's freshness bound (§6): a contact whose check — or the list
# behind its verdict, counted on the UTC date — is older than the federal
# safe-harbor window is unassignable until the scrub catches up.
DNC_FRESHNESS_DAYS = 31

# Batch sizing (§5): ~1.5 contacts worked per dial-hour × 8 weeks of capacity,
# rounded to the nearest 50. Floor and cap apply to DERIVED batches only — an
# explicit founder count (the Step 11 trial batch) bypasses both. Expiry — not a
# holdings ceiling — carries the anti-hoarding load (S-3), one global constant.
BATCH_HOURS_MULTIPLIER = 12
BATCH_FLOOR = 100
BATCH_CAP = 500
BATCH_ROUND = 50
ASSIGNMENT_EXPIRY_DAYS = 90


def derived_batch_size(weekly_hours: int) -> int:
    """§5's table: batch ≈ 12 × weekly hours, rounded to the nearest 50,
    floor 100, cap 500."""
    raw = BATCH_HOURS_MULTIPLIER * weekly_hours
    rounded = round(raw / BATCH_ROUND) * BATCH_ROUND
    return max(BATCH_FLOOR, min(BATCH_CAP, rounded))


@dataclass(frozen=True)
class Params:
    quiet_days: int = 4
    stall_days: int = 14
    partial_days: int = 4
    fail_pct: float = 0.08
    resp_check_days: int = 10
    lead_days: int = 3
    age_out_days: int = 30
    nudge_budget: int = 5
    cooldown_days: int = 3
    expire_days: int = 5
    orphan_max: int = 20
    # Nudge YOUNG when the newest registry version ages past this — a week before
    # the 31-day safe-harbor wall (Phase 2).
    dnc_version_alert_days: int = 24
    # The day-30 activity checkpoint on a live batch (§5 amendment 2026-08-05):
    # visibility to the operator, never auto-reclaim.
    batch_checkpoint_days: int = 30


DEFAULT_PARAMS = Params()


# A directory record whose confidence is below this is set aside as `doubtful`
# (list-flow.md step 8). Set from the measurement of 2026-12-10 (docs/list-flow.md,
# open question 1): against the licence list, the directory's confidence does not
# predict whether its address agrees, except in the lowest band. So only that band is
# set aside, and the address check, not this number, is what protects a mailing.
DIRECTORY_DOUBTFUL_BELOW = 0.1

# A public form attracts junk. More sent forms than this from one card's code are
# dropped (landing-flow.md step 7).
LEADS_PER_CODE = 5

# A cycle is this many mailings of one card to one list, this many weeks apart, and
# the last is read this many weeks after it goes (use-cases.md; correction C11).
CYCLE_MAILINGS = 3
CYCLE_GAP_WEEKS = 4
CYCLE_FINAL_READ_WEEKS = 8


def piece_cost_cents() -> int:
    """What one card costs to print and post, in cents: LOB_COST_CENTS, the one source
    (correction C12). The preview's estimate, the fit check and the printer's clients
    all read it here. Unset is an error, not a default: a guessed price would be shown
    to an owner as a fact."""
    raw = os.environ.get("LOB_COST_CENTS")
    if not raw:
        raise RuntimeError("LOB_COST_CENTS is not set")
    return int(raw)

# Signing in (implementation-plan.md 7.2): how long an emailed link works, how long a
# session lasts, and how soon the same address may ask for another link.
LOGIN_LINK_MINUTES = 15
SESSION_DAYS = 30
LOGIN_THROTTLE_SECONDS = 60
