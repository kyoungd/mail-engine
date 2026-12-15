"""Which table is a business's own and how the business is reached (PRD SR-1;
implementation-plan.md 12.1). Every table is named exactly once. A table a later
migration adds and this map does not name fails `tests/unit/test_ownership.py`."""

# A business's own, by the column that names the business.
OWNED_BY_COLUMN: dict[str, str] = {
    "businesses": "id",
    "campaigns": "business_id",
    "contacts": "business_id",
    "intake_overture": "business_id",
    "list_fetches": "business_id",
    "lists": "business_id",
    "leads": "business_id",
    "suppression_tombstones": "business_id",
}

# A business's own, through the one row it belongs to: (the column, the parent table).
OWNED_THROUGH: dict[str, tuple[str, str]] = {
    "waves": ("campaign_id", "campaigns"),
    "variants": ("campaign_id", "campaigns"),
    "campaign_messages": ("campaign_id", "campaigns"),
    "campaign_log": ("campaign_id", "campaigns"),
    "wave_audience": ("wave_id", "waves"),
    "campaign_jobs": ("campaign_id", "campaigns"),
    "list_members": ("list_id", "lists"),
    "pieces": ("contact_id", "contacts"),
    "events": ("contact_id", "contacts"),
}

# The system's: signing in, the migration tool's own tables, and the older engine's
# tables until stage 18 removes them.
SYSTEM: frozenset[str] = frozenset({
    "users",
    "login_links",
    "sessions",
    "_yoyo_log",
    "_yoyo_migration",
    "_yoyo_version",
    "yoyo_lock",
    "activation",
    "assignment_batches",
    "contact_merge_map",
    "dnc_snapshots",
    "dnc_subscriptions",
    "feed_watermarks",
    "intake_cslb_ca",
    "intake_fbn_ca",
    "partners",
})
