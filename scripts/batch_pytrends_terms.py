#!/usr/bin/env python
"""
Batch Google Trends fetch using pytrends (no Selenium).

Reads a CSV of terms (default: data/seed_terms.csv, column "term"), batches them to reduce
rate limits, and appends/upserts results into data/raw/latest/google_trends.json via the
existing merge script. After all batches, runs the Spark job to refresh Postgres.

Usage:
  scripts/batch_pytrends_terms.py --timeframe "2025-10-01 2025-10-31" --geo US --batch-size 3 --sleep 30

Requires:
- POSTGRES_URL env set (Postgres only)
- Java 17 for Spark
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import List

try:
    from ingestion.custom_trendreq import TrendReq
except ImportError:
    from pytrends.request import TrendReq

ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Batch pytrends fetch for a list of terms.")
    p.add_argument(
        "--terms-file",
        type=Path,
        default=ROOT / "data" / "seed_terms.csv",
        help="CSV with a 'term' column (default: data/seed_terms.csv)",
    )
    p.add_argument(
        "--term-column",
        default="term",
        help="Column name containing terms (default: term)",
    )
    p.add_argument(
        "--timeframe",
        required=True,
        help="pytrends timeframe (e.g., '2025-10-01 2025-10-31' or 'today 3-m')",
    )
    p.add_argument("--geo", default="US", help="Geo code (default US)")
    p.add_argument("--batch-size", type=int, default=3, help="Terms per batch (default 3)")
    p.add_argument("--sleep", type=float, default=30.0, help="Seconds to sleep between batches")
    p.add_argument(
        "--truncate",
        action="store_true",
        help="Truncate the trends table before running Spark",
    )
    p.add_argument("--verbose", action="store_true", help="Print extra progress")
    p.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="Retries per batch on pytrends errors (default: 3)",
    )
    p.add_argument(
        "--backoff",
        type=float,
        default=60.0,
        help="Base backoff seconds after a failed batch (default: 60s)",
    )
    return p.parse_args()


def read_terms(path: Path, column: str) -> List[str]:
    import csv

    terms: List[str] = []
    with path.open() as handle:
        reader = csv.DictReader(handle)
        if column not in reader.fieldnames:
            raise RuntimeError(f"Column '{column}' not found in {path}")
        for row in reader:
            term = (row.get(column) or "").strip()
            if term:
                terms.append(term)
    return terms


def merge_terms(terms: List[str], tf: str, geo: str, verbose: bool = False):
    pytrends = TrendReq(hl="en-US", tz=0)
    pytrends.build_payload(terms, timeframe=tf, geo=geo)
    df = pytrends.interest_over_time()
    if df.empty:
        raise RuntimeError("pytrends returned empty data; likely throttled or invalid timeframe/geo.")

    # Take the last row's value for each term and merge individually to avoid clobbering values.
    last_row = df.tail(1).iloc[0]
    fetched_at = last_row.name.isoformat()

    for term in terms:
        val = float(last_row.get(term, 0)) if term in last_row else 0.0
        temp_csv = ROOT / "data" / "temp_pytrends.csv"
        with temp_csv.open("w") as handle:
            handle.write(f"{term},{val},{fetched_at}\n")

        cmd = [
            str(ROOT / ".venv" / "bin" / "python"),
            str(ROOT / "ingestion" / "merge_scraped_trends.py"),
            "--csv",
            str(temp_csv),
            "--term",
            term,
        ]
        subprocess.run(cmd, check=True)
        if verbose:
            print(f"  merged {term!r} (value={val})")


def merge_terms_with_retry(
    batch: List[str],
    timeframe: str,
    geo: str,
    max_retries: int,
    backoff: float,
    verbose: bool,
):
    """Retry wrapper to handle throttling/empties with backoff."""
    attempt = 0
    while True:
        attempt += 1
        try:
            merge_terms(batch, timeframe, geo, verbose=verbose)
            return True
        except Exception as exc:
            if attempt >= max_retries:
                print(f"  ! failed batch after {attempt} attempts: {exc}")
                return False
            sleep_secs = backoff * (2 ** (attempt - 1))
            print(f"  ! attempt {attempt} failed: {exc} — sleeping {sleep_secs:.0f}s before retry")
            time.sleep(sleep_secs)


def truncate_table(verbose: bool = False):
    subprocess.run(["psql", "-U", "postgres", "-d", "trends", "-c", "TRUNCATE trends;"], check=True)
    if verbose:
        print("  trends table truncated")


def run_spark(verbose: bool = False):
    env = os.environ.copy()
    env["SPARK_LOCAL_IP"] = "127.0.0.1"
    env["SPARK_LOCAL_HOSTNAME"] = "localhost"
    subprocess.run(
        [str(ROOT / ".venv" / "bin" / "python"), str(ROOT / "process" / "trend_batch_job.py")],
        check=True,
        env=env,
    )
    if verbose:
        print("  Spark batch completed")


def main():
    args = parse_args()
    if not os.environ.get("POSTGRES_URL"):
        raise RuntimeError("Set POSTGRES_URL (or DATABASE_URL); Postgres is required.")

    terms = read_terms(args.terms_file, args.term_column)
    if not terms:
        raise RuntimeError(f"No terms found in {args.terms_file}")

    # Batch terms
    batches = [terms[i : i + args.batch_size] for i in range(0, len(terms), args.batch_size)]
    for idx, batch in enumerate(batches, start=1):
        print(f"Batch {idx}/{len(batches)}: {batch}")
        ok = merge_terms_with_retry(
            batch,
            timeframe=args.timeframe,
            geo=args.geo,
            max_retries=args.max_retries,
            backoff=args.backoff,
            verbose=args.verbose,
        )
        if ok:
            print("  ✔ merged batch")
        if idx < len(batches):
            time.sleep(args.sleep)

    if args.truncate:
        print("Truncating trends table...")
        truncate_table(verbose=args.verbose)

    print("Running Spark batch job...")
    run_spark(verbose=args.verbose)
    print("Done. Restart uvicorn to pick up the new data.")


if __name__ == "__main__":
    main()
