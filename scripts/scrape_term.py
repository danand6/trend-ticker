#!/usr/bin/env python
"""
Scrape a single term via GoogleTrendsScraper, merge into raw snapshot, and refresh Postgres.

Usage:
  scripts/scrape_term.py --term "capsule wardrobe" --start 2025-11-24 --end 2025-11-27 [--truncate] [--geo US]

Requires:
- CHROMEDRIVER env set to chromedriver path
- POSTGRES_URL env set (Postgres only)
- Java 17 for Spark
- Selenium deps installed (from GoogleTrends-Scraper)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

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
    p = argparse.ArgumentParser(description="Scrape one term and refresh the pipeline.")
    p.add_argument("--term", required=True, help="Search term to scrape")
    p.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    p.add_argument("--end", required=True, help="End date YYYY-MM-DD")
    p.add_argument("--geo", default="US", help="Geo code (default US)")
    p.add_argument("--sleep", type=float, default=2.0, help="Sleep seconds after scrape (default 2)")
    p.add_argument("--headless", action="store_true", help="Run Chrome headless")
    p.add_argument("--truncate", action="store_true", help="Truncate trends table before Spark")
    return p.parse_args()


def run_merge(csv_path: Path, term: str):
    cmd = [
        str(ROOT / ".venv" / "bin" / "python"),
        str(ROOT / "ingestion" / "merge_scraped_trends.py"),
        "--csv",
        str(csv_path),
        "--term",
        term,
    ]
    subprocess.run(cmd, check=True)


def truncate_table():
    subprocess.run(["psql", "-U", "postgres", "-d", "trends", "-c", "TRUNCATE trends;"], check=True)


def run_spark():
    env = os.environ.copy()
    env["SPARK_LOCAL_IP"] = "127.0.0.1"
    env["SPARK_LOCAL_HOSTNAME"] = "localhost"
    subprocess.run(
        [str(ROOT / ".venv" / "bin" / "python"), str(ROOT / "process" / "trend_batch_job.py")],
        check=True,
        env=env,
    )


def main():
    args = parse_args()

    if not os.environ.get("CHROMEDRIVER"):
        raise RuntimeError("Set CHROMEDRIVER env to point to your chromedriver binary.")
    if not os.environ.get("POSTGRES_URL"):
        raise RuntimeError("Set POSTGRES_URL (or DATABASE_URL); Postgres is required.")

    gts = GoogleTrendsScraper(
        sleep=args.sleep,
        path_driver=os.environ["CHROMEDRIVER"],
        headless=args.headless,
    )

    tmp_dir = tempfile.TemporaryDirectory()
    try:
        print(f"Scraping '{args.term}' {args.start} to {args.end} ({args.geo})...")
        df = gts.get_trends(args.term, args.start, args.end, args.geo)
        tmp_csv = Path(tmp_dir.name) / "scraped.csv"
        df.to_csv(tmp_csv)
        print(f"  saved CSV to {tmp_csv}")
        run_merge(tmp_csv, args.term)
        print(f"  merged '{args.term}' into raw snapshot")
    finally:
        del gts
        tmp_dir.cleanup()

    if args.truncate:
        print("Truncating trends table...")
        truncate_table()

    print("Running Spark batch job...")
    run_spark()
    print("Done. Restart uvicorn to pick up the new data.")


if __name__ == "__main__":
    main()
