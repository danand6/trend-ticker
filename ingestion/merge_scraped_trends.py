from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

try:
    from ingestion.snapshot_utils import RAW_LATEST, write_snapshot
except ModuleNotFoundError:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from ingestion.snapshot_utils import RAW_LATEST, write_snapshot


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Merge a scraped Google Trends CSV into the latest snapshot JSON."
    )
    parser.add_argument("--csv", required=True, help="Path to the scraped Google Trends CSV.")
    parser.add_argument("--term", required=True, help="Term name to store in the snapshot.")
    parser.add_argument(
        "--source",
        default="google_trends",
        help="Source label to store (default: google_trends).",
    )
    parser.add_argument(
        "--filename",
        default="google_trends.json",
        help="Snapshot filename under data/raw/latest (default: google_trends.json).",
    )
    parser.add_argument(
        "--fetched-at",
        dest="fetched_at",
        default=None,
        help="ISO timestamp for fetched_at. Defaults to now (UTC).",
    )
    return parser.parse_args()


def _load_existing_snapshot(path: Path) -> List[Dict]:
    if not path.exists():
        return []
    records = []
    with path.open() as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            import json

            records.append(json.loads(line))
    return records


def _extract_last_value(csv_path: Path) -> float:
    """Extract last numeric value (second column) from a CSV (with or without header)."""
    last_val = None
    with csv_path.open() as handle:
        reader = csv.reader(handle)
        for row in reader:
            if len(row) < 2:
                continue
            try:
                val = float(row[1])
            except ValueError:
                continue
            last_val = val
    if last_val is None:
        # Help debug by showing a preview of the file.
        preview = csv_path.read_text().splitlines()[:5]
        raise RuntimeError(
            f"No numeric values found in {csv_path}. Preview: {preview}"
        )
    return last_val


def main():
    args = _parse_args()
    csv_path = Path(args.csv).expanduser().resolve()
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    fetched_at = args.fetched_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    last_value = _extract_last_value(csv_path)

    latest_path = RAW_LATEST / args.filename
    existing = _load_existing_snapshot(latest_path)
    # Remove any prior entry for this term to avoid duplicates.
    existing = [rec for rec in existing if rec.get("term", "").lower() != args.term.lower()]

    existing.append(
        {
            "term": args.term.lower(),
            "source": args.source,
            "volume": last_value,
            "fetched_at": fetched_at,
        }
    )

    write_snapshot(existing, args.filename)
    print(f"Updated {latest_path} with term '{args.term}' (volume={last_value}).")


if __name__ == "__main__":
    main()
