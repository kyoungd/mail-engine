"""Make the pieces of a mailing without printing anything, so a landing page can be
tried by its codes before a real mailing exists (implementation-plan.md 5.7).

It calls the real verbs (draft, approve, execute) with the FAKE printer: nothing is
sent and nothing is spent. It refuses any database whose name does not end in `_dev`
or `_test`, because the pieces it makes are not real mail.

    set -a; . ./.env; set +a
    export OWNER_DATABASE_URL="${OWNER_DATABASE_URL%/*}/mailengine_chatbox_dev"
    export READONLY_DATABASE_URL="${READONLY_DATABASE_URL%/*}/mailengine_chatbox_dev"
    PYTHONPATH=. uv run python scripts/make-test-pieces.py <campaign-id> <list-id> --limit 3
"""

import argparse
import os
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from db.readonly import readonly_connection
from seams.fakes import FakePrintApi
from service.execution import execute_wave
from service.waves import approve_wave, draft_wave


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("campaign_id", type=UUID)
    parser.add_argument("list_id", type=UUID)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()

    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("select current_database()")
            row = cur.fetchone()
            assert row is not None
            database = row[0]
            print(f"database: {database}")
            if not database.endswith(("_dev", "_test")):
                print("refused: test pieces are made only in a _dev or _test database")
                return 2
            cur.execute(
                "select v.id, v.name, b.page_name from variants v "
                "join campaigns c on c.id = v.campaign_id "
                "join businesses b on b.id = c.business_id "
                "where v.campaign_id = %s and v.creative ? 'page' "
                "order by v.created_at desc limit 1",
                (args.campaign_id,),
            )
            row = cur.fetchone()
    if row is None:
        print("refused: the campaign has no loaded card with a page")
        return 2
    variant_id, variant_name, page_name = row

    wave_id = draft_wave(
        f"test-pieces-{uuid4().hex[:8]}", 1,
        {"list": str(args.list_id), "limit": args.limit}, {str(variant_id): 1.0},
        datetime.now(UTC).date() + timedelta(days=1), campaign_id=args.campaign_id,
    )
    approve_wave(wave_id, "make-test-pieces")
    report = execute_wave(wave_id, FakePrintApi())
    print(f"card: {variant_name}; pieces made: {report.pieces_created}; printed: none (fake printer)")

    with readonly_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("select mailer_code from pieces where wave_id = %s order by 1", (wave_id,))
            codes = [r[0] for r in cur.fetchall()]
    port = os.environ.get("PUBLIC_PORT", "8002")
    for code in codes:
        print(f"  http://{page_name}.localhost:{port}/{code}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
