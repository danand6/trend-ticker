#!/usr/bin/env python
"""
Batch runner to scrape multiple terms via GoogleTrendsScraper and push them into the pipeline.

Flow per term:
- Use Selenium-based GoogleTrendsScraper to fetch the trend series.
- Write a temporary CSV for the term.
- Invoke ingestion/merge_scraped_trends.py to update data/raw/latest/google_trends.json.

After all terms:
- Optionally truncate the Postgres trends table.
- Run the Spark batch job to persist processed data.

Prereqs:
- CHROMEDRIVER env set to a valid chromedriver path.
- POSTGRES_URL set (Postgres only).
- Java 17 configured for Spark.
- GoogleTrends-Scraper dependencies installed (selenium, etc).
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterable, List

ROOT = Path(__file__).resolve().parents[1]
SCRAPER_ROOT = ROOT / "GoogleTrends-Scraper"
sys.path.append(str(SCRAPER_ROOT / "src"))

try:
    from GoogleTrendsScraper import GoogleTrendsScraper  # type: ignore
except Exception as exc:  # pragma: no cover
    raise RuntimeError(
        "Failed to import GoogleTrendsScraper. Ensure GoogleTrends-Scraper/src is available."
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Batch scrape terms and refresh the pipeline.")
    parser.add_argument(
        "--terms-file",
        default=ROOT / "data" / "seed_terms.csv",
        type=Path,
        help="CSV with a 'term' column (default: data/seed_terms.csv)",
    )
    parser.add_argument(
        "--term-column",
        default="term",
        help="Column name in the terms CSV that contains the search terms (default: term)",
    )
    parser.add_argument(
        "--start", required=True, help="Start date (YYYY-MM-DD) for scraping window."
    )
    parser.add_argument(
        "--end", required=True, help="End date (YYYY-MM-DD) for scraping window."
    )
    parser.add_argument("--geo", default="US", help="Geo code (default: US)")
    parser.add_argument(
        "--sleep",
        type=float,
        default=2.0,
        help="Sleep seconds between term scrapes to reduce rate limiting (default: 2s)",
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Truncate the trends table before running Spark.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chrome headless. Disable to watch progress / unblock prompts.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print extra progress details after each step.",
    )
    return parser.parse_args()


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


def run_merge(csv_path: Path, term: str, verbose: bool = False):
    cmd = [
        str(ROOT / ".venv" / "bin" / "python"),
        str(ROOT / "ingestion" / "merge_scraped_trends.py"),
        "--csv",
        str(csv_path),
        "--term",
        term,
    ]
    subprocess.run(cmd, check=True)
    if verbose:
        print(f"    merged {term!r} into data/raw/latest/google_trends.json")


def truncate_table(verbose: bool = False):
    subprocess.run(
        ["psql", "-U", "postgres", "-d", "trends", "-c", "TRUNCATE trends;"],
        check=True,
    )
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
        print("  Spark batch job completed")


def main():
    args = parse_args()

    if not os.environ.get("CHROMEDRIVER"):
        raise RuntimeError("Set CHROMEDRIVER env to point to your chromedriver binary.")
    if not os.environ.get("POSTGRES_URL"):
        raise RuntimeError("Set POSTGRES_URL (or DATABASE_URL); Postgres is required.")

    terms = read_terms(args.terms_file, args.term_column)
    if not terms:
        raise RuntimeError(f"No terms found in {args.terms_file}")

    gts = GoogleTrendsScraper(
        sleep=args.sleep,
        path_driver=os.environ["CHROMEDRIVER"],
        headless=args.headless,
    )

    temp_dir = tempfile.TemporaryDirectory()
    try:
        for idx, term in enumerate(terms, start=1):
            print(f"[{idx}/{len(terms)}] Scraping {term!r} ...")
            try:
                df = gts.get_trends(term, args.start, args.end, args.geo)
                tmp_csv = Path(temp_dir.name) / f"scraped_{idx}.csv"
                df.to_csv(tmp_csv)
                if args.verbose:
                    print(f"    saved scraped CSV to {tmp_csv}")
                run_merge(tmp_csv, term, verbose=args.verbose)
                print(f"  ✔ merged {term!r}")
            except Exception as exc:
                print(f"  ! failed to scrape {term!r}: {exc}")
            time.sleep(args.sleep)
    finally:
        del gts
        temp_dir.cleanup()

    if args.truncate:
        print("Truncating trends table...")
        truncate_table(verbose=args.verbose)
    print("Running Spark batch job...")
    run_spark(verbose=args.verbose)
    print("Done. Restart uvicorn to pick up the new data.")


if __name__ == "__main__":
    main()
