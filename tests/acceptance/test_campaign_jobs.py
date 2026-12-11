"""Stage 4 gate: a long job (implementation-plan.md 4.7)."""

import time
import warnings

import pytest
from fastapi.testclient import TestClient

from domain.errors import ValidationError
from guide.loop import say
from seams.fakes import FakeModel, FakeReply
from service.campaign_jobs import (
    campaign_jobs,
    fail_job,
    finish_job,
    get_job,
    mark_delivered,
    open_job,
    undelivered,
)
from service.campaigns import conversation, create_business, create_campaign, sitting_turns
from web.background import run_job, start_job, start_job_inline

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from web.api import app  # noqa: E402


@pytest.fixture()
def campaign(clean_db, campaigns_root):
    return create_campaign(create_business("Acme Plumbing"), "Spring Push")


def _sent(campaign_id, sitting: int = 1) -> list[str]:
    return [turn.blocks[0]["sent"] for turn in sitting_turns(campaign_id, sitting)
            if turn.role == "owner" and turn.blocks]


def test_a_finished_job_records_its_result(campaign):
    job_id = start_job_inline(campaign, "list_fetch", lambda: {"ready": 212})
    job = get_job(job_id)
    assert (job.status, job.result, job.error) == ("done", {"ready": 212}, None)
    assert job.finished_at is not None and job.finished_at >= job.started_at


def test_a_raising_job_records_its_error_and_the_conversation_is_unaffected(campaign):
    def work():
        raise RuntimeError("the directory did not answer")

    job_id = start_job_inline(campaign, "list_fetch", work)
    job = get_job(job_id)
    assert job.status == "failed"
    assert job.error == "RuntimeError: the directory did not answer"
    assert job.result is None

    model = FakeModel([FakeReply("The fetch failed. Shall I try again?")])
    list(say(campaign, "how did it go?", model))
    assert [m.text for m in conversation(campaign)] == [
        "how did it go?", "The fetch failed. Shall I try again?",
    ]
    assert '"status": "failed"' in _sent(campaign)[0]


def test_a_refusal_inside_a_job_is_recorded_the_same_way(campaign):
    def work():
        raise ValidationError("too_many", "9000 places match")

    assert get_job(start_job_inline(campaign, "list_fetch", work)).error == (
        "ValidationError: 9000 places match"
    )


def test_a_job_runs_on_its_own_thread(campaign):
    job_id = start_job(campaign, "list_fetch", lambda: {"ready": 1})
    for _ in range(100):
        if get_job(job_id).status != "running":
            break
        time.sleep(0.05)
    assert get_job(job_id).status == "done"


def test_a_job_left_running_is_marked_failed_at_start_up_and_only_there(campaign):
    job_id = open_job(campaign, "list_fetch")
    TestClient(app).get("/campaigns")
    assert get_job(job_id).status == "running"
    with TestClient(app):
        pass
    job = get_job(job_id)
    assert job.status == "failed"
    assert "restarted" in (job.error or "")


def test_a_finished_job_s_result_reaches_the_guide_once_and_not_twice(campaign):
    start_job_inline(campaign, "list_fetch", lambda: {"ready": 212})
    model = FakeModel([FakeReply("Your list has 212 ready."), FakeReply("Yes.")])
    list(say(campaign, "is it done?", model))
    list(say(campaign, "good", model))
    first, second = _sent(campaign)
    assert "<finished_work" in first and '"ready": 212' in first
    assert first.index("<finished_work") < first.index("<owner_message>")
    assert "<finished_work" not in second
    assert undelivered(campaign) == []


def test_a_job_still_running_is_not_told_as_finished(campaign):
    open_job(campaign, "list_fetch")
    model = FakeModel([FakeReply("Still working on it.")])
    list(say(campaign, "is it done?", model))
    assert "<finished_work" not in _sent(campaign)[0]


def test_a_second_job_of_the_same_kind_is_refused_while_one_runs(campaign):
    first = open_job(campaign, "list_fetch")
    with pytest.raises(ValidationError) as refused:
        open_job(campaign, "list_fetch")
    assert refused.value.code == "already_running"
    open_job(campaign, "address_check")
    other = create_campaign(create_business("Best Roofing"), "Summer Push")
    open_job(other, "list_fetch")
    finish_job(first, {})
    open_job(campaign, "list_fetch")


def test_a_job_ends_once(campaign):
    job_id = open_job(campaign, "list_fetch")
    finish_job(job_id, {"ready": 1})
    fail_job(job_id, "late")
    finish_job(job_id, {"ready": 2})
    job = get_job(job_id)
    assert (job.status, job.result, job.error) == ("done", {"ready": 1}, None)


def test_a_paid_job_s_row_says_who_approved_it_and_what_it_cost(campaign):
    job_id = open_job(campaign, "address_check", approved_by="young", cost_cents=848)
    job = get_job(job_id)
    assert (job.approved_by, job.cost_cents) == ("young", 848)
    assert get_job(open_job(campaign, "list_fetch")).approved_by is None


def test_undelivered_is_finished_jobs_oldest_first_until_marked(campaign):
    first = start_job_inline(campaign, "list_fetch", lambda: {"n": 1})
    second = start_job_inline(campaign, "address_check", lambda: {"n": 2})
    open_job(campaign, "list_fetch")
    assert [job.id for job in undelivered(campaign)] == [first, second]
    mark_delivered([first])
    assert [job.id for job in undelivered(campaign)] == [second]
    assert len(campaign_jobs(campaign)) == 3


def test_run_job_records_the_outcome_of_the_work_it_is_given(campaign):
    job_id = open_job(campaign, "list_fetch")
    run_job(job_id, lambda: {"ok": True})
    assert get_job(job_id).result == {"ok": True}
