#!/usr/bin/env bash
# campaign-rehearsal.sh — the dress rehearsal of an owner's first campaign
# (implementation-plan.md 9.1), run BY HAND by the operator.
#
# A throwaway database, the real model, the real directory, the real public domain,
# real email, and the printer's TEST key. Nothing prints. All three use cases
# (page, phone only, either), steps 1 to 22 of docs/use-cases.md.
#
# The address check is done by this script and not by the button: the button refuses
# a test key, and a test key's verdicts would mark every address undeliverable for
# good.
set -euo pipefail

ME="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DB=mailengine_chatbox_rehearsal

usage() {
  cat <<EOF
Usage: scripts/campaign-rehearsal.sh <step> [args]

Steps, in order:
  check                 the settings a rehearsal needs; refuses a live printer key
  create <your-email>   create $DB from template0, migrate it, allow <your-email>
                        to sign in, print a sign-in link
  serve                 how to start the two applications against $DB
  own-address <campaign-id>
                        put your own address (config/seeds.json) on file for that
                        campaign's business; no mailing is approved without it
  addresses <campaign-id> <your-email>
                        the address check for one campaign, every address passing
  checklist             what to look at and write down; no fake can show these
  drop                  drop $DB (asks you to type its name)

Run each of the three use cases through the browser between "serve" and "drop":
start a campaign, run "own-address" for it, talk it through to the approval, run
"addresses" when the guide asks for the address check, press the approval button,
then run the drop from the
"Run drops" page with the mailing's date. The printer's test key prints nothing.
EOF
}

env_me() {
  cd "$ME"
  set -a; . ./.env; set +a
  export OWNER_DATABASE_URL="${OWNER_DATABASE_URL%/*}/$DB"
  export READONLY_DATABASE_URL="${READONLY_DATABASE_URL%/*}/$DB"
}
admin() { psql "${OWNER_DATABASE_URL%/*}/postgres" -qtA "$@"; }
has() { [ -n "${!1:-}" ]; }

step_check() {
  env_me
  local bad=0 name
  for name in ANTHROPIC_API_KEY GUIDE_MODEL OVERTURE_RELEASE DIRECTORY_ROOT LOB_API_KEY \
              LOB_TEST_API_KEY LOB_COST_CENTS ADDRESS_CHECK_COST_CENTS DROP_PASSWORD \
              LANDING_DOMAIN PRIVATE_HOST SMTP_HOST SMTP_USER SMTP_PASS WEB_PORT PUBLIC_PORT; do
    if has "$name"; then echo "  ok       $name"; else echo "  MISSING  $name"; bad=1; fi
  done
  case "${LOB_API_KEY:-}" in
    test_*) echo "  ok       the printer key is a test key" ;;
    *) echo "  REFUSED  LOB_API_KEY is not a test key: a rehearsal must not print"; bad=1 ;;
  esac
  case "${LANDING_DOMAIN:-}" in
    *.example|"") echo "  MISSING  LANDING_DOMAIN is not a real domain"; bad=1 ;;
  esac
  if [ -f config/seeds.json ]; then
    echo "  ok       config/seeds.json"
  else
    echo "  MISSING  config/seeds.json (your own address)"; bad=1
  fi
  return $bad
}

step_create() {
  local email="${1:?give your email address}"
  env_me
  step_check >/dev/null || { echo "run 'check' first: something is missing"; exit 1; }
  if [ "$(admin -c "select 1 from pg_database where datname='$DB'")" = "1" ]; then
    echo "$DB already exists; run 'drop' first"; exit 1
  fi
  admin -c "create database $DB template template0"
  make migrate DB="$DB"
  PYTHONPATH=. uv run python -m jobs.users_cli add "$email"
  echo "Sign in with (works once, 15 minutes):"
  PYTHONPATH=. uv run python -m jobs.users_cli link "$email"
}

step_serve() {
  cat <<EOF
In two terminals, from $ME:
  make run DB=$DB           # the private application, on PRIVATE_HOST
  make run-public DB=$DB    # the landing pages, under LANDING_DOMAIN
Both must be reachable at their real names before the checklist can be done.
EOF
}

step_own_address() {
  local campaign="${1:?give the campaign id}" business
  env_me
  case "$campaign" in *[!0-9a-fA-F-]*) echo "not a campaign id: $campaign"; exit 1 ;; esac
  business="$(psql "$OWNER_DATABASE_URL" -qtA \
    -c "select business_id from campaigns where id = '$campaign'")"
  [ -n "$business" ] || { echo "no campaign $campaign in $DB"; exit 1; }
  make seed-contacts DB="$DB" BUSINESS="$business"
}

step_addresses() {
  local campaign="${1:?give the campaign id}" email="${2:?give your email address}"
  env_me
  PYTHONPATH=. uv run python -m jobs.rehearsal_check "$campaign" --by "$email"
}

step_checklist() {
  cat <<EOF
Look at each of these and write down what you saw (docs/current-state.md):

  1. The QR code on the printer's proof: is it there, is it clear of the address
     block, and where does scanning it land? (cases 1 and 3)
  2. The landing page opened from a phone on another network, by a card's code.
  3. A lead sent from that page: did the email arrive, and at the right address?
  4. "Don't mail me again" pressed once: is that business marked?
  5. A link to the page pasted into a message app: nothing must be recorded.
  6. The sign-in email: did it arrive, and did its link sign you in?
  7. What the three sittings cost: "python -m jobs.campaign_cli campaign cost
     <campaign-id>" against $DB, beside the model provider's usage page.
  8. For case 2 (phone only): the card has no web address and no QR code, and the
     page's address is a 404.
  9. The list preview, before the fetch: the count, ten businesses, the source and
     its terms. Ask the guide to fetch a different area without counting it first:
     it must be refused and the guide must say why.
 10. Ask for the approval before the address check is decided, and again after
     changing the card without looking at it: each must be refused, in plain words.
 11. A phone-only card with no offer code: the guide says once what is lost, and
     the card loads.
 12. "Someone phoned and asked us to stop mailing them": the guide finds them, the
     button marks them, and the next preview is one card fewer.
 13. The guide names the address check's two buttons as they read on the page, and
     says its review before it loads the card.
EOF
}

step_drop() {
  env_me
  local typed
  read -r -p "Type $DB to drop it: " typed
  [ "$typed" = "$DB" ] || { echo "not dropped"; exit 1; }
  admin -c "drop database $DB"
  echo "dropped $DB"
}

case "${1:-}" in
  check) step_check ;;
  create) shift; step_create "$@" ;;
  serve) step_serve ;;
  own-address) shift; step_own_address "$@" ;;
  addresses) shift; step_addresses "$@" ;;
  checklist) step_checklist ;;
  drop) step_drop ;;
  *) usage ;;
esac
