from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from typing import Iterable, List

try:
    from ingestion.custom_trendreq import TrendReq
except ImportError:
    # Fallback if custom headers file is not used
    from pytrends.request import TrendReq

try:
    from ingestion.snapshot_utils import write_snapshot
except ModuleNotFoundError:
    import sys
    from pathlib import Path

    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from ingestion.snapshot_utils import write_snapshot

DEFAULT_TERMS = [
    "sustainable fabrics",
    "oversized silhouettes",
    "minimalist design",
    "vintage revival",
    "boxy fits",
]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch interest data from Google Trends and write the raw snapshot."
    )
    parser.add_argument(
        "--terms",
        type=lambda v: [item.strip() for item in v.split(",") if item.strip()],
        default=None,
        help="Comma-separated list of search terms. Defaults to known fashion topics.",
    )
    parser.add_argument(
        "--timeframe",
        default=os.getenv("GOOGLE_TRENDS_TIMEFRAME", "now 7-d"),
        help="Timeframe parameter for pytrends (default: now 7-d).",
    )
    parser.add_argument(
        "--geo",
        default=os.getenv("GOOGLE_TRENDS_GEO", "US"),
        help="Geographic code (default: US).",
    )
    return parser.parse_args()


def _fetch_interest(terms: List[str], timeframe: str, geo: str):
    pytrends = TrendReq(hl="en-US", tz=0)
    pytrends.build_payload(terms, timeframe=timeframe, geo=geo)
    df = pytrends.interest_over_time()
    if df.empty:
        raise RuntimeError("No trend data returned for the selected terms/timeframe.")

    latest_row = df.tail(1).iloc[0]
    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    records = []
    for term in terms:
        volume = int(latest_row.get(term, 0)) if term in latest_row else 0
        records.append({"term": term.lower(), "source": "google_trends", "volume": volume, "fetched_at": timestamp})
    return records


def main():
    args = _parse_args()
    terms = args.terms or DEFAULT_TERMS
    records = _fetch_interest(terms, args.timeframe, args.geo)
    path = write_snapshot(records, "google_trends.json")
    print(f"Wrote {len(records)} Google Trends records to {path}")


if __name__ == "__main__":
    main()
