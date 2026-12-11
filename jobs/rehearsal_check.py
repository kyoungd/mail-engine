"""The address check for the REHEARSAL only (implementation-plan.md 9.1).

The owner's button refuses the printer's test key, rightly: that key answers
"undeliverable" for every address, for good. The rehearsal has no live key, so this
does what the button does, with a verifier that passes every address and gives each
its own delivery point. It refuses any database whose name does not end in
`_rehearsal`.

    python -m jobs.rehearsal_check <campaign-id> --by you@example.com
"""

import argparse
import hashlib
import os
from uuid import UUID

from jobs.verify_addresses import verify_addresses
from seams.address_verifier import VerificationResult
from service.lists import approve_address_check, latest_list, unchecked_members
from web.background import start_job_inline


class EveryAddressPasses:
    def verify(self, address: dict[str, str]) -> VerificationResult:
        line = address["addr_line1"]
        return VerificationResult(
            deliverability="deliverable",
            delivery_point=hashlib.sha256(
                f"{line}|{address.get('addr_zip', '')}".encode()
            ).hexdigest()[:12],
            std_addr_line1=line,
            std_addr_city=address.get("addr_city", ""),
            std_addr_state=address.get("addr_state", ""),
            std_addr_zip=address.get("addr_zip", ""),
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rehearsal_check")
    parser.add_argument("campaign_id", type=UUID)
    parser.add_argument("--by", required=True, help="who is recorded as approving")
    args = parser.parse_args(argv)

    database = os.environ["OWNER_DATABASE_URL"].rpartition("/")[2]
    if not database.endswith("_rehearsal"):
        raise SystemExit(f"refusing: {database!r} is not a rehearsal database")
    list_id = latest_list(args.campaign_id)
    if list_id is None:
        raise SystemExit("the campaign has no list yet")
    contact_ids, cost_cents = approve_address_check(
        args.campaign_id, list_id, len(unchecked_members(list_id))
    )

    def work() -> dict[str, int]:
        report = verify_addresses(EveryAddressPasses(), contact_ids=contact_ids)
        return {"checked": report.stamped, "could_not_be_checked": report.errored}

    start_job_inline(args.campaign_id, "address_check", work, args.by, cost_cents)
    print(f"checked {len(contact_ids)} addresses (pretend cost {cost_cents} cents); all pass")


if __name__ == "__main__":
    main()
