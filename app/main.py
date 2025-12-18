from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

import psycopg2
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from psycopg2.extras import RealDictCursor

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FALLBACK_JSON = PROJECT_ROOT / "data" / "processed" / "trends.json"

# Require Postgres; SQLite/JSON fallbacks removed to align with the architecture.
POSTGRES_URL = os.getenv("POSTGRES_URL") or os.getenv("DATABASE_URL")
if not POSTGRES_URL:
    raise RuntimeError("POSTGRES_URL (or DATABASE_URL) must be set; SQLite/JSON fallbacks removed.")


class HistoryPoint(BaseModel):
    label: str
    volume: float


class Trend(BaseModel):
    term: str
    current_volume: float
    previous_volume: Optional[float] = None
    momentum_pct: Optional[float] = None
    state: str
    source_breakdown: Dict[str, float] = Field(default_factory=dict)
    updated_at: str


class TrendDetail(Trend):
    history: List[HistoryPoint]


class SourceMeta(BaseModel):
    source: str
    total_volume: float
    term_count: int
    last_updated: Optional[str] = None


class TrendStore:
    """
    Lightweight data access layer for the demo API.
    Postgres-only (per architecture); JSON fallback kept only for emergencies.
    """

    def __init__(self, fallback_json: Path):
        self.fallback_json = fallback_json

    def _rows_from_postgres(self) -> Optional[List[Dict]]:
        conn = psycopg2.connect(POSTGRES_URL, cursor_factory=RealDictCursor)
        cur = conn.cursor()
        try:
            # Read the full trends table; schema matches batch job output.
            cur.execute(
                """
                SELECT term, current_volume, previous_volume, momentum_pct,
                       state, source_breakdown, updated_at
                FROM trends
                """
            )
            rows = cur.fetchall()
            return [self._expand_source_breakdown(dict(row)) for row in rows]
        finally:
            cur.close()
            conn.close()
    def _expand_source_breakdown(self, record: Dict) -> Dict:
        # Postgres JSONB already arrives as dict; ensure updated_at is serialized to string.
        record["source_breakdown"] = record.get("source_breakdown") or {}
        ts = record.get("updated_at")
        if ts and not isinstance(ts, str):
            record["updated_at"] = ts.isoformat()
        return record

    def _rows_from_json(self) -> Optional[List[Dict]]:
        if not self.fallback_json.exists():
            return None
        return json.loads(self.fallback_json.read_text())

    def load_records(self) -> List[Dict]:
        # Prefer Postgres; fallback to precomputed JSON only if DB unavailable.
        records = self._rows_from_postgres() or self._rows_from_json()
        if not records:
            raise HTTPException(
                status_code=503,
                detail="No trend data found. Run the Spark batch job first.",
            )
        return records


store = TrendStore(FALLBACK_JSON)
app = FastAPI(title="Fashion Trend Ticker (PoC)", version="0.1.0")

# Mount static dashboard assets.
dashboard_dir = PROJECT_ROOT / "dashboard"
if dashboard_dir.exists():
    app.mount("/dashboard", StaticFiles(directory=dashboard_dir, html=True), name="dashboard")

# Simple in-memory cache for /trends/top to mimic the Redis layer in the architecture diagram.
TOP_CACHE_TTL_SECONDS = 30
_top_cache: Dict[str, Dict] = {}


@app.get("/")
def root():
    # Redirect to the static dashboard if present; otherwise show health.
    if dashboard_dir.exists():
        return RedirectResponse(url="/dashboard")
    return {"status": "ok"}


def _filter_and_sort(
    records: List[Dict], state: Optional[str], sort: str, limit: int
) -> List[Dict]:
    filtered = records
    if state:
        filtered = [r for r in filtered if r.get("state", "").lower() == state.lower()]

    sort_key = "momentum_pct" if sort == "momentum" else "current_volume"
    filtered.sort(key=lambda r: r.get(sort_key) or 0, reverse=True)
    return filtered[:limit]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/trends/top", response_model=List[Trend])
def get_top_trends(
    limit: int = Query(10, ge=1, le=500),
    state: Optional[str] = Query(
        None, description="Optional filter for TRENDING, STABLE, DECLINING"
    ),
    sort: str = Query(
        "momentum",
        pattern="^(momentum|volume)$",
        description="Sort by momentum pct or by total volume.",
    ),
):
    cache_key = f"{state}:{sort}:{limit}"
    now = time.time()
    cached = _top_cache.get(cache_key)
    if cached and (now - cached["ts"] < TOP_CACHE_TTL_SECONDS):
        return cached["data"]

    records = store.load_records()
    result = _filter_and_sort(records, state, sort, limit)
    _top_cache[cache_key] = {"ts": now, "data": result}
    return result


@app.get("/api/v1/terms/{term}", response_model=TrendDetail)
def get_term(term: str):
    records = store.load_records()
    record = next((r for r in records if r["term"].lower() == term.lower()), None)
    if not record:
        raise HTTPException(status_code=404, detail=f"Term '{term}' not found")

    history = []
    if record.get("previous_volume") is not None:
        history.append(HistoryPoint(label="previous", volume=record["previous_volume"]))
    history.append(HistoryPoint(label="current", volume=record["current_volume"]))

    # Return detail + synthetic history (previous/current) to give the UI a tiny timeline.
    return TrendDetail(**record, history=history)


@app.get("/api/v1/meta/sources", response_model=List[SourceMeta])
def get_sources():
    records = store.load_records()
    aggregated: Dict[str, Dict[str, float | int | str]] = {}

    for rec in records:
        for source, volume in (rec.get("source_breakdown") or {}).items():
            entry = aggregated.setdefault(
                source, {"total_volume": 0.0, "term_count": 0, "last_updated": None}
            )
            entry["total_volume"] += float(volume)
            entry["term_count"] += 1
            entry["last_updated"] = rec.get("updated_at") or entry["last_updated"]

    return [
        SourceMeta(
            source=source,
            total_volume=vals["total_volume"],
            term_count=vals["term_count"],
            last_updated=vals["last_updated"],
        )
        for source, vals in aggregated.items()
    ]
