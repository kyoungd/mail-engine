"""Operator CLI for who may sign in (implementation-plan.md 7.2). Nobody signs
themselves up. Thin: parse, call the verb, print.

    python -m jobs.users_cli add you@example.com
    python -m jobs.users_cli list
    python -m jobs.users_cli remove you@example.com
    python -m jobs.users_cli link you@example.com    # a sign-in link, where no email is set up
"""

import argparse
import os

from service.auth import add_user, issue_link, list_users, remove_user


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="users_cli")
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb in ("add", "remove", "link"):
        verbs.add_parser(verb).add_argument("email")
    verbs.add_parser("list")
    args = parser.parse_args(argv)

    if args.verb == "add":
        print(f"allowed: {add_user(args.email).email}")
    elif args.verb == "remove":
        print("removed" if remove_user(args.email) else "no such address")
    elif args.verb == "list":
        for user in list_users():
            print(user.email)
    else:
        host = os.environ.get("PRIVATE_HOST", "<PRIVATE_HOST>")
        print(f"https://{host}/sign-in/{issue_link(args.email)}")


if __name__ == "__main__":
    main()
