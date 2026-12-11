"""The thread that runs a long job (implementation-plan.md 4.7).

A job's row is opened before the thread starts, so a second job of the same kind is
refused at once. The work runs on a thread of the private application and its outcome
is recorded on the row; the guide is told at the owner's next message.
"""

import threading
from collections.abc import Callable
from typing import Any
from uuid import UUID

from service.campaign_jobs import fail_job, finish_job, open_job

Work = Callable[[], dict[str, Any]]


def run_job(job_id: UUID, work: Work) -> None:
    try:
        result = work()
    except Exception as error:  # noqa: BLE001
        fail_job(job_id, f"{type(error).__name__}: {error}")
        return
    finish_job(job_id, result)


def start_job(
    campaign_id: UUID, kind: str, work: Work, approved_by: str | None = None,
    cost_cents: int | None = None,
) -> UUID:
    job_id = open_job(campaign_id, kind, approved_by, cost_cents)
    threading.Thread(target=run_job, args=(job_id, work), daemon=True).start()
    return job_id


def start_job_inline(
    campaign_id: UUID, kind: str, work: Work, approved_by: str | None = None,
    cost_cents: int | None = None,
) -> UUID:
    """The same, on the caller's thread. For tests and the command line."""
    job_id = open_job(campaign_id, kind, approved_by, cost_cents)
    run_job(job_id, work)
    return job_id
