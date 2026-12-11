"""The rows that record a long job run for a campaign (implementation-plan.md 4.7;
correction C8): a list fetch, an address check.

A job is opened, then finished or failed, exactly once. A finished job's result is
told to the guide at the owner's next message and then marked delivered, so it is
told once. A paid job's row also says who approved it and what it cost.
"""

from typing import Any
from uuid import UUID

from psycopg import errors as pg_errors
from psycopg.types.json import Jsonb

from db.readonly import readonly_connection
from db.session import transaction
from domain.errors import ValidationError
from domain.types import CampaignJob

_COLS = (
    "id, campaign_id, kind, status, started_at, finished_at, result, error, "
    "approved_by, cost_cents"
)


def _job(row: tuple) -> CampaignJob:
    return CampaignJob(
        id=row[0], campaign_id=row[1], kind=row[2], status=row[3], started_at=row[4],
        finished_at=row[5], result=row[6], error=row[7], approved_by=row[8],
        cost_cents=row[9],
    )


def open_job(
    campaign_id: UUID, kind: str, approved_by: str | None = None,
    cost_cents: int | None = None,
) -> UUID:
    try:
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "insert into campaign_jobs (campaign_id, kind, approved_by, cost_cents) "
                    "values (%s, %s, %s, %s) returning id",
                    (campaign_id, kind, approved_by, cost_cents),
                )
                row = cur.fetchone()
                assert row is not None
                return row[0]
    except pg_errors.UniqueViolation as error:
        raise ValidationError(
            "already_running", f"a {kind} job is already running for this campaign"
        ) from error


def finish_job(job_id: UUID, result: dict[str, Any]) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaign_jobs set status = 'done', finished_at = now(), result = %s "
                "where id = %s and status = 'running'",
                (Jsonb(result), job_id),
            )


def fail_job(job_id: UUID, error: str) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaign_jobs set status = 'failed', finished_at = now(), error = %s "
                "where id = %s and status = 'running'",
                (error, job_id),
            )


def fail_abandoned() -> int:
    """Mark every job still `running` as failed. Called once, when the private
    application starts: a job that was running when the process died is not running."""
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaign_jobs set status = 'failed', finished_at = now(), "
                "error = 'the application restarted while this was running' "
                "where status = 'running'"
            )
            return cur.rowcount


def undelivered(campaign_id: UUID) -> list[CampaignJob]:
    """Finished jobs the guide has not been told about, oldest first."""
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"select {_COLS} from campaign_jobs where campaign_id = %s "  # noqa: S608
                "and status <> 'running' and delivered_at is null order by finished_at, id",
                (campaign_id,),
            )
            return [_job(r) for r in cur.fetchall()]


def mark_delivered(job_ids: list[UUID]) -> None:
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "update campaign_jobs set delivered_at = now() "
                "where id = any(%s) and delivered_at is null",
                (job_ids,),
            )


def campaign_jobs(campaign_id: UUID, limit: int = 10) -> list[CampaignJob]:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"select {_COLS} from campaign_jobs where campaign_id = %s "  # noqa: S608
                "order by started_at desc, id limit %s",
                (campaign_id, limit),
            )
            return [_job(r) for r in cur.fetchall()]


def get_job(job_id: UUID) -> CampaignJob:
    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"select {_COLS} from campaign_jobs where id = %s", (job_id,))  # noqa: S608
            row = cur.fetchone()
            if row is None:
                raise ValidationError("no_job", f"no job {job_id}")
            return _job(row)
