#!/usr/bin/env python3
"""Measure the open directory against the licence list (implementation-plan.md 4.1).

Run by hand. Reads real contact data and writes no database. It fetches the
directory's California places that carry a phone into a file BESIDE the repository,
reads the canonical licence file beside the repository, matches the two on the
normalized phone, and prints counts only: no name, phone or address is printed.

    scripts/measure-directory.py --release 2026-11-18.0

Needs the `duckdb` command-line tool on PATH. The fetch is skipped when the file is
already there.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "s3://overturemaps-us-west-2/release/{release}/theme=places/type=place/*"
CALIFORNIA = (-124.49, 32.52, -114.12, 42.02)


def run(sql: str) -> str:
    done = subprocess.run(
        ["duckdb", "-no-agent", "-c", sql], capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        sys.exit(done.stderr)
    return done.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure the open directory against the licence list.")
    parser.add_argument("--release", required=True, help="the directory's release, e.g. 2026-11-18.0")
    parser.add_argument("--licences", default=str(ROOT / "ingestion-app-1" / "cslb-all.csv"))
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}\.\d+", args.release):
        sys.exit("--release looks like 2026-11-18.0")
    licences = Path(args.licences).resolve()
    if not licences.is_file() or "'" in str(licences):
        sys.exit(f"no licence file at {licences}")

    folder = ROOT / "directory" / "overture" / args.release
    folder.mkdir(parents=True, exist_ok=True)
    fetched = folder / "california-with-phone.parquet"
    west, south, east, north = CALIFORNIA
    if not fetched.exists():
        print(f"fetching to {fetched} …", file=sys.stderr)
        run(
            "load httpfs; copy (select id, names.\"primary\" as name, basic_category, "
            "taxonomy.\"primary\" as category, confidence, operating_status, "
            "phones[1] as phone, len(phones) as phone_count, "
            "addresses[1].postcode as postcode, addresses[1].freeform as street, "
            "brand.names.\"primary\" as brand "
            f"from read_parquet('{SOURCE.format(release=args.release)}', hive_partitioning=1) "
            f"where bbox.xmin between {west} and {east} and bbox.ymin between {south} and {north} "
            "and addresses[1].region = 'US-CA' and phones[1] is not null) "
            f"to '{fetched}' (format parquet);"
        )

    views = (
        f"create view d as select *, right(regexp_replace(phone, '[^0-9]', '', 'g'), 10) as p, "
        f"left(postcode, 5) as zip from read_parquet('{fetched}'); "
        f"create view l as select trade, right(regexp_replace(phone, '[^0-9]', '', 'g'), 10) as p, "
        f"left(addr_zip, 5) as zip from read_csv('{licences}', all_varchar=true) "
        "where length(regexp_replace(phone, '[^0-9]', '', 'g')) >= 10; "
        "create view dp as select p, any_value(zip) as zip, max(confidence) as confidence, "
        "any_value(category) as category, any_value(operating_status) as status from d group by p; "
        "create view lp as select p, any_value(zip) as zip, any_value(trade) as trade from l group by p; "
    )
    print(run(
        views
        + "select 'directory places with a phone' as what, count(*) as n from d "
        "union all select 'directory distinct phones', count(*) from dp "
        "union all select 'licence rows with a phone', count(*) from l "
        "union all select 'licence distinct phones', count(*) from lp "
        "union all select 'licensed phones the directory holds', count(*) from lp join dp using (p); "
        "select lp.trade, count(*) as licensed, count(dp.p) as in_directory, "
        "round(100.0 * count(dp.p) / count(*), 1) as pct from lp left join dp using (p) "
        "group by 1 order by 2 desc; "
        "select count(*) as matched, sum((lp.zip = dp.zip)::int) as same_postcode, "
        "round(100.0 * sum((lp.zip = dp.zip)::int) / count(*), 1) as pct "
        "from lp join dp using (p); "
        "select case when lp.p is null then 'not licensed' else 'licensed' end as kind, "
        "count(*) as n, round(quantile_cont(confidence, 0.05), 2) as p05, "
        "round(quantile_cont(confidence, 0.25), 2) as p25, round(median(confidence), 2) as p50, "
        "round(quantile_cont(confidence, 0.75), 2) as p75 from dp left join lp using (p) group by 1; "
        "select floor(confidence * 10) / 10 as confidence_from, count(*) as phones, "
        "count(lp.p) as licensed, round(100.0 * sum((lp.zip = dp.zip)::int) / nullif(count(lp.p), 0), 1) "
        "as licensed_same_postcode_pct from dp left join lp using (p) group by 1 order by 1; "
        "select status, count(*) as phones, count(lp.p) as licensed from dp left join lp using (p) group by 1; "
        "select dp.category, count(*) as licensed_phones from lp join dp using (p) "
        "group by 1 order by 2 desc limit 20; "
        "select count(*) as places, sum((phone_count > 1)::int) as with_several_phones, "
        "sum((brand is not null)::int) as with_a_brand, sum((street is null or postcode is null)::int) "
        "as missing_street_or_postcode from d;"
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
