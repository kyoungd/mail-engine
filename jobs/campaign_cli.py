"""Operator CLI for businesses and campaigns (implementation-plan.md 1.6).
Thin: parse, call the verb, print."""

import argparse
import os
import re
from uuid import UUID

import psycopg

from seams.card_renderer import CardRenderer, ChromeRenderer, find_chrome
from service.campaigns import create_business, create_campaign
from service.cards import card_problems, load_card
from service.contacts import carry_refusals
from service.lists import latest_list, list_report
from service.queries import campaign_cost, get_campaign


def _renderer() -> CardRenderer | None:
    chrome = find_chrome()
    return ChromeRenderer(chrome) if chrome else None


def _read_refusals(database: str) -> tuple[list[tuple], list[tuple]]:
    """A source database's tombstones and its contacts marked do not mail, read-only.
    A do-not-mail mark that arrived in a list file or by a merge has no tombstone, so
    both are read."""
    base, _, current = os.environ["READONLY_DATABASE_URL"].rpartition("/")
    if not re.fullmatch(r"[a-z0-9_]+", database) or database == current:
        raise SystemExit(f"--from names another database on this server, not {database!r}")
    with psycopg.connect(f"{base}/{database}") as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                "select phone_e164, list_key, channel, reason from suppression_tombstones"
            )
            tombstones = cur.fetchall()
            cur.execute(
                "select c.phone_e164, coalesce("
                "(select i.list_key from intake_cslb_ca i where i.contact_id = c.id and i.is_primary), "
                "(select i.list_key from intake_fbn_ca i where i.contact_id = c.id and i.is_primary)), "
                "'mail', 'do_not_mail' from contacts c where c.do_not_mail and c.is_seed = false"
            )
            marked = cur.fetchall()
    return tombstones, marked


def _show_list(campaign_id: UUID) -> int:
    list_id = latest_list(campaign_id)
    if list_id is None:
        print("this campaign has no list")
        return 1
    report = list_report(list_id)
    print(f"list:               {list_id}")
    print(f"directory release:  {report.release}, fetched {report.fetched_at.date()}")
    print(f"found:              {report.found}")
    for reason, count in report.set_aside.items():
        print(f"  set aside, {reason + ':':<12}{count}")
    print(f"  left out by owner:    {report.excluded_by_owner}")
    print(f"  waiting (later slices): {report.waiting}")
    print(f"  do not mail:          {report.do_not_mail}")
    print(f"  undeliverable:        {report.undeliverable}")
    print(f"  sharing an address:   {report.shared_address}")
    print(f"ready:              {report.ready}")
    declined = report.check_declined_at
    print(f"address check:      {'declined ' + str(declined.date()) if declined else 'not declined'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Add a business, add or show a campaign, check or load a card.",
        epilog=(
            "examples:\n"
            '  python -m jobs.campaign_cli business add "Acme Plumbing" --town Burbank\n'
            '  python -m jobs.campaign_cli campaign add <business-id> "Spring Push"\n'
            "  python -m jobs.campaign_cli campaign show <campaign-id>\n"
            "  python -m jobs.campaign_cli campaign card check <campaign-id> <card-name>\n"
            "  python -m jobs.campaign_cli campaign card load <campaign-id> <card-name>\n"
            "  python -m jobs.campaign_cli campaign list show <campaign-id>\n"
            "  python -m jobs.campaign_cli refusals carry --from mailengine_dev "
            "--business <business-id> --dry-run\n\n"
            "`refusals carry` reads another database's do-not-contact records, read-only, "
            "and writes a tombstone here, for the business they were made to, for each one "
            "that has none.\n"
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
    campaign.add_parser("cost").add_argument("campaign_id", type=UUID)
    card = campaign.add_parser("card").add_subparsers(dest="card_verb", required=True)
    for card_verb in ("check", "load"):
        card_parser = card.add_parser(card_verb)
        card_parser.add_argument("campaign_id", type=UUID)
        card_parser.add_argument("card_name")

    listing = campaign.add_parser("list").add_subparsers(dest="list_verb", required=True)
    listing.add_parser("show").add_argument("campaign_id", type=UUID)

    refusals = nouns.add_parser("refusals").add_subparsers(dest="verb", required=True)
    carry = refusals.add_parser("carry")
    carry.add_argument("--from", dest="source", required=True, help="the database to read")
    carry.add_argument(
        "--business", type=UUID, required=True,
        help="the business the refusals were made to; they mark only its contacts",
    )
    carry.add_argument("--dry-run", action="store_true", help="count, and write nothing")

    args = parser.parse_args(argv)

    if args.noun == "refusals":
        tombstones, marked = _read_refusals(args.source)
        print(f"read from {args.source}: {len(tombstones)} tombstones, "
              f"{len(marked)} contacts marked do not mail")
        if not args.dry_run:
            print(f"tombstones written here: {carry_refusals([*tombstones, *marked], args.business)}")
    elif args.verb == "list":
        return _show_list(args.campaign_id)
    elif args.noun == "business":
        print(create_business(args.name, args.phone, args.web, args.licence, args.town))
    elif args.verb == "add":
        print(create_campaign(args.business_id, args.name))
    elif args.verb == "cost":
        cost = campaign_cost(args.campaign_id)
        if not cost:
            print("the guide has cost nothing on this campaign yet")
        for model, usage in cost.items():
            print(f"{model}: {usage.input_tokens:,} in, {usage.output_tokens:,} out, "
                  f"{usage.cache_read_tokens:,} read from cache, "
                  f"{usage.cache_write_tokens:,} written to cache (tokens)")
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
