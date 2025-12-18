# Fashion Trend Ticker (Demo)

Proof-of-concept implementation of the architecture from the proposal:

- Raw snapshots (mock Google Trends + curated fashion news RSS feeds) live under `data/raw/{latest,previous}/`.
- A Spark batch job (`process/trend_batch_job.py`) cleans/merges, scores momentum, and persists results.
- Processed outputs land in `data/processed/trends.json` and Postgres (required; no SQLite fallback).

## Quickstart
1) Activate the venv
```bash
source .venv/bin/activate
```

2) Refresh raw snapshots (optional, runs against live APIs)
- Google Trends: `python ingestion/google_trends_fetch.py --terms "sustainable fabrics,quiet luxury"`
- News mentions (fashion RSS feeds): `python ingestion/news_mentions_fetch.py --terms "sustainable fabrics,quiet luxury"`
  - Pulls curated RSS feeds (Vogue, Highsnobiety, Business of Fashion, etc.) to approximate social buzz.
- Manual import from a scraped CSV (e.g., Selenium scraper): `python ingestion/merge_scraped_trends.py --csv /path/to/export.csv --term "quiet luxury"`

3) Generate processed data (Spark)
- Run Spark batch: `python process/trend_batch_job.py`

4) Run the API
```bash
uvicorn app.main:app --reload --port 8000
```

Then hit:
- `GET http://localhost:8000/api/v1/trends/top?limit=5`
- `GET http://localhost:8000/api/v1/terms/sustainable%20fabrics`
- `GET http://localhost:8000/api/v1/meta/sources`
- Dashboard UI: open `http://localhost:8000/dashboard` (served from `/dashboard`).

## Architecture walkthrough (demo)
### Ingestion (mocked)
- Fetchers live under `ingestion/`:
  - `ingestion/google_trends_fetch.py`: uses `pytrends` to pull interest-per-term data and writes `data/raw/latest/google_trends.json` (rotates previous snapshot automatically).
  - `ingestion/news_mentions_fetch.py`: counts term mentions across curated RSS feeds and writes `data/raw/latest/news_mentions.json`.
- Both scripts rotate the latest snapshot into `data/raw/previous/` before writing new data.

### Processing
- `process/trend_batch_job.py`: Spark batch job that:
  - Reads both snapshots.
  - Aggregates per term and per source (keeps source_breakdown for the API).
  - Joins with the previous snapshot to compute momentum_pct and state (TRENDING/DECLINING/STABLE).
  - Persists outputs to Postgres.

### Serving
- `app/main.py`: FastAPI service that reads from Postgres; JSON fallback only if DB unavailable. Endpoints:
  - `GET /api/v1/trends/top` — ranked list with filters/sorting.
  - `GET /api/v1/terms/{term}` — details + minimal history (previous vs current volume).
  - `GET /api/v1/meta/sources` — per-source volume + counts.
- The API returns JSON that the dashboard can render; there is no UI here by design.
- `/dashboard`: static dashboard (HTML/JS/CSS) that calls the API.

### Data flow (end-to-end demo)
1) Run the fetchers (or manually drop data) so `data/raw/latest/` and `data/raw/previous/` contain snapshots.
2) Run the Spark job to refresh processed artifacts and Postgres.
3) Start FastAPI with Uvicorn; dashboard or curl hits the endpoints above.

## Notes
- Spark needs a local JRE/JDK (Java 17 recommended). Ensure `JAVA_HOME` points to a compatible JDK.
- Postgres: set `POSTGRES_URL` (or `DATABASE_URL`) to something like `postgresql://user:pass@localhost:5432/trends`. You can use a local Postgres install or a Docker container (e.g., `docker run -d --name fashion-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=trends -p 5432:5432 postgres:15`). Postgres is required; no SQLite fallback.
- Google Trends fetcher uses `pytrends`. You can adjust timeframe/geo via `--timeframe`, `--geo`, or env vars (`GOOGLE_TRENDS_TIMEFRAME`, `GOOGLE_TRENDS_GEO`).
- News mentions fetcher uses `feedparser` and curated RSS feeds. Customize via `--feeds` or environment variables.
