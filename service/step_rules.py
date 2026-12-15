"""What must be on record before an approval is asked for (PRD section 6, rules 3 to 5;
implementation-plan.md 15.1). Answered from the database and the campaign's record,
never from the conversation: code checks what was shown and recorded, and the guide's
instructions hold that it asks and waits."""

from uuid import UUID

from db.readonly import readonly_connection
from domain.errors import ValidationError
from service.cards import side_checksum
from service.lists import unchecked_members


def require_approval_can_be_asked(campaign_id: UUID, wave_id: UUID) -> None:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "select c.response_mode, w.audience_rule, w.variant_split from waves w "
                "join campaigns c on c.id = w.campaign_id where w.id = %s and c.id = %s",
                (wave_id, campaign_id),
            )
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_mailing", f"the campaign has no mailing {wave_id}")
            response_mode, rule, split = row
            if response_mode is None:
                raise ValidationError(
                    "no_response_mode",
                    "it is not yet recorded how readers respond: page, call or both",
                )
            list_id = rule.get("list")
            declined = None
            if list_id is not None:
                cur.execute("select check_declined_at from lists where id = %s", (list_id,))
                found = cur.fetchone()
                declined = found[0] if found else None
            cur.execute(
                "select 1 from campaign_jobs where campaign_id = %s "
                "and kind = 'address_check' and status = 'done' limit 1",
                (campaign_id,),
            )
            ran = cur.fetchone() is not None
            cur.execute(
                "select name, creative from variants where id::text = any(%s)", (list(split),)
            )
            cards = cur.fetchall()
            cur.execute(
                "select detail->>'side', detail->>'checksum' from campaign_log "
                "where campaign_id = %s and action = 'card_shown'",
                (campaign_id,),
            )
            shown = set(cur.fetchall())
    if (
        list_id is not None and declined is None and not ran
        and unchecked_members(UUID(list_id))
    ):
        raise ValidationError(
            "check_not_decided",
            "the owner has neither run the address check nor declined it",
        )
    for name, creative in cards:
        for side in ("front", "back"):
            if (side, side_checksum(creative.get(side, ""))) not in shown:
                raise ValidationError(
                    "proof_not_shown",
                    f"the {side} of the card as it is loaded now ({name}) has not been "
                    f"shown to the owner; show the card first",
                )
