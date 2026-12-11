"""Which step of the strip a campaign is on (chat-flow.md "the strip above";
implementation-plan.md 8.1). Position only, no numbers. Pure."""

from domain.types import Campaign, Mailing

STEPS = ("question", "list", "card", "page", "plan", "approve", "mailed", "read")
LABELS = {
    "question": "The question",
    "list": "The list",
    "card": "The card",
    "page": "The page",
    "plan": "The plan",
    "approve": "Approval",
    "mailed": "Mailed",
    "read": "The answer",
}


def steps_for(campaign: Campaign) -> tuple[str, ...]:
    """The steps this campaign has: one answered by phone alone has no page."""
    if campaign.response_mode == "call":
        return tuple(step for step in STEPS if step != "page")
    return STEPS


def campaign_step(
    campaign: Campaign, has_list: bool, has_card: bool, has_page: bool,
    mailings: list[Mailing],
) -> str:
    """The first step not yet done, in the order of the day. Once a mailing has been
    sent the campaign is "mailed" until all of them have, then it is being read."""
    if campaign.status == "ended":
        return "read"
    if campaign.question is None or campaign.response_mode is None:
        return "question"
    if not has_list:
        return "list"
    if not has_card:
        return "card"
    if campaign.response_mode != "call" and not has_page:
        return "page"
    if not mailings:
        return "plan"
    sent = [mailing for mailing in mailings if mailing.status == "sent"]
    if len(sent) == len(mailings):
        return "read"
    if sent:
        return "mailed"
    return "approve"
