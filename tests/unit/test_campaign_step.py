"""The strip's step for a campaign's state (implementation-plan.md 8.1). Pure."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from derivation.campaign_step import LABELS, STEPS, campaign_step, steps_for
from domain.types import Campaign, Mailing


def _campaign(**changed) -> Campaign:
    fields = {
        "id": uuid4(), "business_id": uuid4(), "name": "Spring Push", "folder": "acme/spring",
        "status": "draft", "question": "Does it pay?", "response_mode": "page",
        "customer_worth_cents": 40000, "fit_warning": None, "created_at": datetime.now(UTC),
    }
    fields.update(changed)
    return Campaign(**fields)


def _mailings(*statuses: str) -> list[Mailing]:
    return [
        Mailing(id=uuid4(), number=n, scheduled_for=None, read_on=None, status=status,
                approved_at=None, approved_by=None)
        for n, status in enumerate(statuses, start=1)
    ]


@pytest.mark.parametrize("campaign, has_list, has_card, has_page, statuses, step", [
    ({"question": None, "response_mode": None}, False, False, False, (), "question"),
    ({"response_mode": None}, False, False, False, (), "question"),
    ({"question": None}, True, True, True, (), "question"),
    ({}, False, False, False, (), "list"),
    ({}, False, True, True, (), "list"),
    ({}, True, False, False, (), "card"),
    ({}, True, True, False, (), "page"),
    ({"response_mode": "both"}, True, True, False, (), "page"),
    ({}, True, True, True, (), "plan"),
    ({}, True, True, True, ("draft", "draft", "draft"), "approve"),
    ({"status": "active"}, True, True, True, ("approved", "draft", "draft"), "approve"),
    ({"status": "active"}, True, True, True, ("sent", "draft", "draft"), "mailed"),
    ({"status": "active"}, True, True, True, ("sent", "sent", "approved"), "mailed"),
    ({"status": "active"}, True, True, True, ("sent", "sent", "sent"), "read"),
    ({"status": "ended"}, False, False, False, (), "read"),
    ({}, True, True, False, ("draft", "draft", "draft"), "approve"),
    ({}, False, False, False, ("draft",), "approve"),
    ({"question": None}, True, True, True, ("approved", "draft"), "approve"),
    ({"status": "active"}, True, True, True, ("executing", "draft", "draft"), "mailed"),
    ({"status": "active"}, True, False, False, ("sent", "executing"), "mailed"),
    ({"status": "active"}, False, False, False, ("sent", "sent"), "read"),
])
def test_a_state_is_on_its_step(campaign, has_list, has_card, has_page, statuses, step):
    assert campaign_step(
        _campaign(**campaign), has_list, has_card, has_page, _mailings(*statuses)
    ) == step


def test_a_call_only_campaign_skips_the_page():
    call = _campaign(response_mode="call")
    assert campaign_step(call, True, True, False, []) == "plan"
    assert "page" not in steps_for(call)
    assert len(steps_for(call)) == 7


def test_there_are_eight_steps_each_with_a_label():
    assert len(STEPS) == 8 and set(LABELS) == set(STEPS)
    assert steps_for(_campaign()) == STEPS
