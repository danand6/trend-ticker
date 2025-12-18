from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from typing import Iterable, List

import feedparser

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

DEFAULT_FEEDS = [
    "https://www.vogue.com/rss/all",
    "https://www.highsnobiety.com/feed/",
    "https://www.businessoffashion.com/feed",
    "https://www.harpersbazaar.com/rss/all.xml",
]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Count fashion term mentions across news RSS feeds and write the raw snapshot."
    )
    parser.add_argument(
        "--terms",
        type=lambda v: [item.strip() for item in v.split(",") if item.strip()],
        default=None,
        help="Comma-separated list of search terms. Defaults to known fashion topics.",
    )
    parser.add_argument(
        "--feeds",
        type=lambda v: [item.strip() for item in v.split(",") if item.strip()],
        default=None,
        help="Comma-separated list of RSS feed URLs. Defaults to curated fashion outlets.",
    )
    return parser.parse_args()


def _count_mentions(feeds: Iterable[str], terms: List[str]) -> dict[str, int]:
    counts = {term: 0 for term in terms}
    lower_terms = [term.lower() for term in terms]

    for feed_url in feeds:
        parsed = feedparser.parse(feed_url)
        for entry in parsed.entries:
            content = f"{entry.get('title', '')} {entry.get('summary', '')}".lower()
            for idx, term in enumerate(lower_terms):
                if term in content:
                    counts[terms[idx]] += 1
    return counts


def main():
    args = _parse_args()
    terms = args.terms or DEFAULT_TERMS
    feeds = args.feeds or DEFAULT_FEEDS

    counts = _count_mentions(feeds, terms)
    timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    records = [
        {"term": term.lower(), "source": "news_mentions", "volume": count, "fetched_at": timestamp}
        for term, count in counts.items()
    ]

    path = write_snapshot(records, "news_mentions.json")
    print(f"Wrote {len(records)} news mention records to {path}")


if __name__ == "__main__":
    main()
