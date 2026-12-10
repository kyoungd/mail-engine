"""Operator CLI for businesses and campaigns (implementation-plan.md 1.6).
Thin: parse, call the verb, print."""

import argparse
from uuid import UUID

from seams.card_renderer import CardRenderer, ChromeRenderer, find_chrome
from service.campaigns import create_business, create_campaign
from service.cards import card_problems, load_card
from service.queries import get_campaign


def _renderer() -> CardRenderer | None:
    chrome = find_chrome()
    return ChromeRenderer(chrome) if chrome else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Add a business, add or show a campaign, check or load a card.",
        epilog=(
            "examples:\n"
            '  python -m jobs.campaign_cli business add "Acme Plumbing" --town Burbank\n'
            '  python -m jobs.campaign_cli campaign add <business-id> "Spring Push"\n'
            "  python -m jobs.campaign_cli campaign show <campaign-id>\n"
            "  python -m jobs.campaign_cli campaign card check <campaign-id> <card-name>\n"
            "  python -m jobs.campaign_cli campaign card load <campaign-id> <card-name>\n\n"
            "A card is the folder cards/<card-name>/ in the campaign's folder. `check` exits "
            "1 when the card is refused."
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
    card = campaign.add_parser("card").add_subparsers(dest="card_verb", required=True)
    for card_verb in ("check", "load"):
        card_parser = card.add_parser(card_verb)
        card_parser.add_argument("campaign_id", type=UUID)
        card_parser.add_argument("card_name")

    args = parser.parse_args(argv)

    if args.noun == "business":
        print(create_business(args.name, args.phone, args.web, args.licence, args.town))
    elif args.verb == "add":
        print(create_campaign(args.business_id, args.name))
    elif args.verb == "card" and args.card_verb == "load":
        print(load_card(args.campaign_id, args.card_name, renderer=_renderer()))
    elif args.verb == "card":
        problems = card_problems(args.campaign_id, args.card_name, renderer=_renderer())
        if not problems:
            print("no problems")
        for problem in problems:
            kind = "refused" if problem.refuses else "advice "
            side = f" ({problem.side})" if problem.side else ""
            print(f"{kind}  {problem.name}{side}: {problem.detail}")
        return 1 if any(problem.refuses for problem in problems) else 0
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
