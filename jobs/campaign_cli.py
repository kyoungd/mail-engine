"""Operator CLI for businesses and campaigns (implementation-plan.md 1.6).
Thin: parse, call the verb, print."""

import argparse
from uuid import UUID

from service.campaigns import create_business, create_campaign
from service.queries import get_campaign


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Add a business, add a campaign, or show a campaign.",
        epilog=(
            "examples:\n"
            '  python -m jobs.campaign_cli business add "Acme Plumbing" --town Burbank\n'
            '  python -m jobs.campaign_cli campaign add <business-id> "Spring Push"\n'
            "  python -m jobs.campaign_cli campaign show <campaign-id>"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    nouns = parser.add_subparsers(dest="noun", required=True)

    business = nouns.add_parser("business").add_subparsers(dest="verb", required=True)
    business_add = business.add_parser("add")
    business_add.add_argument("name")
    business_add.add_argument("--phone")
    business_add.add_argument("--web")
    business_add.add_argument("--licence")
    business_add.add_argument("--town")

    campaign = nouns.add_parser("campaign").add_subparsers(dest="verb", required=True)
    campaign_add = campaign.add_parser("add")
    campaign_add.add_argument("business_id", type=UUID)
    campaign_add.add_argument("name")
    campaign_show = campaign.add_parser("show")
    campaign_show.add_argument("campaign_id", type=UUID)

    args = parser.parse_args(argv)

    if args.noun == "business":
        print(create_business(args.name, args.phone, args.web, args.licence, args.town))
    elif args.verb == "add":
        print(create_campaign(args.business_id, args.name))
    else:
        shown = get_campaign(args.campaign_id)
        worth = (
            "not set"
            if shown.customer_worth_cents is None
            else f"${shown.customer_worth_cents / 100:,.2f}"
        )
        print(f"campaign:       {shown.name}")
        print(f"status:         {shown.status}")
        print(f"question:       {shown.question or 'not set'}")
        print(f"response mode:  {shown.response_mode or 'not set'}")
        print(f"customer worth: {worth}")
        print(f"folder:         {shown.folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
