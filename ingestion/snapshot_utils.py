from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Iterable, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_LATEST = PROJECT_ROOT / "data" / "raw" / "latest"
RAW_PREVIOUS = PROJECT_ROOT / "data" / "raw" / "previous"


def _rotate_snapshot(filename: str) -> Path:
    """Move the latest snapshot file into the previous directory, if it exists."""
    RAW_LATEST.mkdir(parents=True, exist_ok=True)
    RAW_PREVIOUS.mkdir(parents=True, exist_ok=True)

    latest_path = RAW_LATEST / filename
    prev_path = RAW_PREVIOUS / filename

    if latest_path.exists():
        # Replace the existing previous snapshot.
        if prev_path.exists():
            prev_path.unlink()
        shutil.move(latest_path, prev_path)

    return latest_path


def write_snapshot(records: Iterable[Mapping], filename: str) -> Path:
    """
    Persist newline-delimited JSON records under data/raw/latest/.
    Automatically rotates the previous file.
    """
    destination = _rotate_snapshot(filename)
    with destination.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record))
            handle.write("\n")
    return destination
