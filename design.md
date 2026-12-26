# Technical Design: NSE Filing "Signal vs. Noise" Screener

> Grounded in [intent.md](file:///c:/Users/dell/Downloads/AI-Engineering-Job-Switch/intent.md).  
> Target Stack: **Python (FastAPI + official `mcp` SDK + SQLAlchemy)** · **Next.js (App Router + Tailwind CSS)** · **Postgres (Supabase) / SQLite (local dev)**

---

## 1. System Architecture

Every filing is ingested, classified, extracted, and enriched **once** by a scheduled background worker and persisted in the database. End-user requests hit only the FastAPI read API + DB cache — **never** triggering live LLM or NSE MCP calls per page load.

```mermaid
flowchart LR
    subgraph Sources["External Data Sources"]
        NSE_ANN["NSE Announcements Feed\n(BSE API Fallback)"]
        NSE_LIVE["NSE Official MCP\ncmmkt (Live Snapshot)"]
        NSE_HIST["NSE Official MCP\nbhavcopy (5Y EOD)"]
    end

    subgraph Worker["Scheduled Ingestion Worker (Every 15–30m IST)"]
        FETCH["1. Fetch & Deduplicate"]
        NOISE["2. Stage 1: Noise Filter\n(Rules + Fast LLM)"]
        EXTRACT["3. Stage 2: PDF Parser &\nStructured LLM Extractor"]
        ENRICH["4. Stage 3: MCP Client +\nDeterministic Math Engine"]
    end

    subgraph Data["Persistence Layer"]
        DB[("Postgres / SQLite\nFilings, Extractions,\nEOD Price Cache")]
    end

    subgraph Serving["User-Facing App"]
        API["FastAPI Backend\n(Read-Only Feed & Detail API)"]
        UI["Next.js Web App\n(Vercel)"]
    end

    NSE_ANN --> FETCH --> NOISE
    NOISE -- "Noise (80%)" --> DB
    NOISE -- "Signal (20%)" --> EXTRACT --> ENRICH
    NSE_LIVE --> ENRICH
    NSE_HIST --> ENRICH
    ENRICH --> DB
    DB --> API --> UI
```

---

## 2. Repository Structure

```text
nse-signal-screener/
├── intent.md
├── design.md
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── app/
│   │   ├── main.py                  # FastAPI app entrypoint, CORS, lifespan
│   │   ├── config.py                # Pydantic Settings (env vars, URLs, limits)
│   │   ├── db/
│   │   │   ├── session.py           # Async SQLAlchemy engine (SQLite local / Postgres prod)
│   │   │   ├── models.py            # ORM tables
│   │   │   └── migrations/          # Alembic migrations
│   │   ├── schemas/
│   │   │   ├── filing.py            # Pydantic DTOs for API & pipeline
│   │   │   └── market.py            # MarketContext, Technicals, Precedent DTOs
│   │   ├── services/
│   │   │   ├── announcements.py     # NSE announcements fetcher + BSE fallback
│   │   │   ├── pdf_parser.py        # Bounded PDF download + text extraction (≤10 pages)
│   │   │   ├── noise_filter.py      # Stage 1: deterministic rules + fast LLM classifier
│   │   │   ├── extractor.py         # Stage 2: structured LLM extraction + citation check
│   │   │   ├── nse_mcp_client.py    # Official `mcp` SDK client (cmmkt + bhavcopy)
│   │   │   ├── analytics.py         # Stage 3: deterministic Python math (DMA, vol, +1D/+5D)
│   │   │   └── pipeline.py          # Orchestrates full ingest run & records metrics
│   │   └── api/
│   │       └── v1/
│   │           ├── feed.py          # GET /feed, GET /filings/{id}, GET /stats/today
│   │           └── health.py        # GET /health, POST /ingest/trigger (secret-gated)
│   ├── scripts/
│   │   ├── spike_mcp.py             # Phase 0: discover & test NSE MCP tools
│   │   └── run_ingest.py            # CLI entrypoint for cron / GitHub Actions
│   └── tests/
│       ├── test_analytics.py        # Unit tests for deterministic financial math
│       ├── test_noise_filter.py     # Rule-based filter unit tests
│       └── test_api.py              # FastAPI integration tests
├── evals/
│   ├── golden_filings.jsonl         # ≥50 labeled real NSE filings (signal/noise + category)
│   ├── run_eval.py                  # Computes Recall, Precision, F1 & grounding audit
│   └── reports/                     # Timestamped eval JSON/Markdown outputs
├── frontend/
│   ├── package.json
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx           # Shell + SEBI non-advisory disclaimer footer
│   │   │   └── page.tsx             # Main Live Signal Feed
│   │   ├── components/
│   │   │   ├── StatBar.tsx          # Scanned -> Hidden -> High-Signal bar
│   │   │   ├── FilterBar.tsx        # Category pills, Universe, Show Noise toggle
│   │   │   ├── SignalCard.tsx       # 5-second scannable card
│   │   │   ├── EvidenceDrawer.tsx   # Slide-over PDF quote, chart & precedent table
│   │   │   ├── PriceChart.tsx       # 3-month OHLCV + event markers (Recharts)
│   │   │   └── WatchlistModal.tsx   # localStorage ticker manager
│   │   └── lib/
│   │       ├── api.ts               # Typed FastAPI client
│   │       ├── types.ts             # Mirrors backend Pydantic DTOs
│   │       └── watchlist.ts         # localStorage persistence helper
└── .github/
    └── workflows/
        └── ingest.yml               # Scheduled cron (every 30m during IST market hours)
```

---

## 3. Database Schema

Designed with SQLAlchemy 2.0 so local development runs zero-config on **SQLite** and production switches via a single `DATABASE_URL` to **Supabase Postgres**.

### `filings` (All ingested announcements — both Signal and Noise)
| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` (PK) | Internal unique ID |
| `source_filing_id` | `TEXT` (UNIQUE, indexed) | Deduplication key (`nse:<id>` or `bse:<id>`) |
| `symbol` | `TEXT` (indexed) | NSE ticker (e.g. `KEC`, `RELIANCE`) |
| `company_name` | `TEXT` | Full company name |
| `announced_at` | `TIMESTAMPTZ` (indexed) | Official exchange timestamp (IST -> UTC) |
| `raw_subject` | `TEXT` | Original announcement subject line |
| `raw_category` | `TEXT` | Exchange-provided category |
| `pdf_url` | `TEXT` | Direct official PDF attachment URL |
| `is_signal` | `BOOLEAN` (indexed) | `true` = Signal, `false` = Noise |
| `filter_stage` | `TEXT` | `rule_noise` \| `llm_noise` \| `llm_signal` |
| `event_category` | `TEXT` (indexed) | `ORDER_WIN`, `CAPEX`, `ACQUISITION`, `PROMOTER`, `REGULATORY`, `EARNINGS`, `OTHER` |
| `impact_level` | `TEXT` | `HIGH` \| `MEDIUM` \| `LOW` \| `NOISE` |
| `noise_reason` | `TEXT` (nullable) | Short reason when `is_signal=false` (shown in "Show hidden noise") |
| `status` | `TEXT` | `PENDING` \| `PROCESSED` \| `FAILED` |
| `created_at` | `TIMESTAMPTZ` | Ingestion timestamp |

### `filing_extractions` (1-to-1 with Signal filings only)
| Column | Type | Notes |
|---|---|---|
| `filing_id` | `UUID` (PK, FK → `filings.id`) | One extraction per signal filing |
| `headline` | `TEXT` | Clean 1-line summary (≤120 chars) |
| `deal_value_cr` | `NUMERIC` (nullable) | Extracted deal/capex/penalty amount in ₹ Crore |
| `counterparty` | `TEXT` (nullable) | Client, acquirer, or regulator name |
| `timeline` | `TEXT` (nullable) | Execution window (e.g. `"18 months"`) |
| `bullish_points` | `JSONB` | List of 1–3 concise factual takeaways |
| `watchout_points` | `JSONB` | List of 1–2 caveats/risks mentioned in filing |
| `evidence_quote` | `TEXT` (NOT NULL) | **Exact verbatim quote** copied from the PDF |
| `evidence_page` | `INT` (nullable) | Page number where quote was found |
| `pdf_truncated` | `BOOLEAN` | `true` if PDF exceeded 10-page cap or was scanned |
| `model_used` | `TEXT` | e.g. `gemini-2.5-flash` |

### `market_contexts` (1-to-1 with Signal filings, computed deterministically)
| Column | Type | Notes |
|---|---|---|
| `filing_id` | `UUID` (PK, FK → `filings.id`) | Linked signal filing |
| `ltp` | `NUMERIC` | Last traded price at enrichment time (`cmmkt`) |
| `day_change_pct` | `NUMERIC` | Session % change |
| `volume_multiple_20d` | `NUMERIC` (nullable) | Today's volume / 20-day avg volume (`bhavcopy`) |
| `pct_from_52w_high` | `NUMERIC` (nullable) | Distance from 52-week high (`bhavcopy`) |
| `above_50_dma` | `BOOLEAN` (nullable) | `ltp > 50-day SMA` |
| `above_200_dma` | `BOOLEAN` (nullable) | `ltp > 200-day SMA` |
| `precedent_summary` | `JSONB` (nullable) | `{ "count": 3, "avg_1d_pct": 4.1, "avg_5d_pct": 6.8, "events": [...] }` |
| `enriched_at` | `TIMESTAMPTZ` | Timestamp of last MCP refresh |

### `eod_prices` (Local cache of `nse-bhavcopy` to avoid repeat MCP calls)
| Column | Type | Notes |
|---|---|---|
| `symbol` | `TEXT` (PK part 1) | NSE ticker |
| `trade_date` | `DATE` (PK part 2) | Trading date |
| `open`, `high`, `low`, `close` | `NUMERIC` | OHLC prices |
| `volume` | `BIGINT` | Traded volume |

### `ingestion_runs` (Observability & "Last Updated" banner)
| Column | Type | Notes |
|---|---|---|
| `id` | `UUID` (PK) | Run ID |
| `started_at` / `finished_at` | `TIMESTAMPTZ` | Run duration |
| `fetched_count` | `INT` | Total raw announcements seen |
| `new_signal_count` | `INT` | New high-signal cards created |
| `new_noise_count` | `INT` | New noise filings filtered out |
| `status` | `TEXT` | `SUCCESS` \| `PARTIAL` \| `FAILED` |
| `error_summary` | `TEXT` (nullable) | Any source/MCP fallback notes |

---

## 4. Core Data Contracts (Pydantic)

```python
from typing import Literal
from pydantic import BaseModel, Field

EventCategory = Literal[
    "ORDER_WIN", "CAPEX", "ACQUISITION", "PROMOTER",
    "REGULATORY", "EARNINGS", "CORPORATE_ACTION", "OTHER"
]

class NoiseClassification(BaseModel):
    is_signal: bool
    event_category: EventCategory
    impact_level: Literal["HIGH", "MEDIUM", "LOW", "NOISE"]
    reason: str = Field(max_length=160)

class FilingExtraction(BaseModel):
    headline: str = Field(max_length=120)
    deal_value_cr: float | None = None
    counterparty: str | None = None
    timeline: str | None = None
    bullish_points: list[str] = Field(min_length=1, max_length=3)
    watchout_points: list[str] = Field(default_factory=list, max_length=2)
    evidence_quote: str = Field(
        description="Exact verbatim sentence copied from the PDF supporting the headline/numbers."
    )
    evidence_page: int | None = None
```

---

## 5. Ingestion & Enrichment Pipeline

### Step 0: Announcements Ingestion (`services/announcements.py`)
- Primary source: NSE corporate announcements JSON/RSS feed using a session with browser-like headers + cookie warmup.
- Automatic fallback: BSE corporate announcements API (mapped to NSE symbols via a cached ISIN → NSE Symbol lookup table) if NSE returns `403`/`429` or times out.
- Deduplicates immediately against `filings.source_filing_id` so already-seen filings cost **$0**.

### Stage 1: Two-Tier Noise Filter (`services/noise_filter.py`)
1. **Deterministic Regex Pre-Filter (Free, <1ms):** Immediately marks obvious compliance spam as `rule_noise`:
   - `Loss of Share Certificate`, `Duplicate Share Certificate`, `Trading Window Closure`, `Intimation of Newspaper Publication`, `Compliance Certificate under Reg 74(5)`, `Investor Grievance Report`, `Change in RTA`.
2. **Fast LLM Classifier (Cheap model, e.g. Gemini Flash-Lite / Flash):** Classifies the remaining announcements using `(symbol, company_name, raw_subject, raw_category)` into `NoiseClassification`.
   - Only `is_signal == True` filings proceed to PDF download & Stage 2.

### Stage 2: Bounded PDF Parser & Grounded Extractor (`services/pdf_parser.py`, `services/extractor.py`)
- Downloads PDF with strict `10s` timeout and `10 MB` max size limit.
- Extracts text via `pypdf` / `pymupdf`, **capped at first 10 pages** (`pdf_truncated=True` if longer).
- If extracted text is empty (scanned image PDF), passes the first 3 rendered pages directly to a multimodal LLM (Gemini Flash) or flags as headline-only fallback.
- Calls LLM with `response_schema=FilingExtraction` and a system prompt that:
  - Forbids price targets, buy/sell recommendations, or speculation.
  - Requires `evidence_quote` to be copied verbatim from the PDF text.
- **Grounding Check:** Verifies via normalized substring match that `evidence_quote` (or its key numeric tokens) actually appears in the extracted PDF text; if not, retries once or flags for fallback.

### Stage 3: NSE MCP Client & Deterministic Analytics (`services/nse_mcp_client.py`, `services/analytics.py`)
- Connects programmatically using the official Python `mcp` SDK (`streamablehttp_client`) to:
  - `https://mcp.nseindia.in/cmmkt/mcp` → live/delayed LTP, day % change, current session volume.
  - `https://mcp.nseindia.in/bhavcopy/cm/mcp` → 5-year EOD OHLCV history & corporate actions.
- **Caching Strategy:**
  - Before calling `bhavcopy`, check `eod_prices` in DB. If the last 1 year of EOD candles for `symbol` is already cached up to the previous trading day, read from DB directly (0 MCP calls).
  - Only fetch missing date ranges from `bhavcopy` and upsert into `eod_prices`.
- **Deterministic Math (`analytics.py` — Pure Python, 100% unit-tested):**
  - `volume_multiple_20d = today_volume / mean(last_20_eod_volumes)`
  - `pct_from_52w_high = ((ltp - max_252d_high) / max_252d_high) * 100`
  - `above_50_dma = ltp > mean(last_50_closes)`
  - `above_200_dma = ltp > mean(last_200_closes)`
  - **Historical Precedent:** Queries past `filings` in DB for the same `(symbol, event_category)` (excluding today), joins with `eod_prices` to compute exact `+1 trading day` and `+5 trading day` close-to-close returns, and aggregates average returns.

---

## 6. FastAPI Endpoints (`/api/v1`)

| Method | Path | Purpose | Query Params / Body |
|---|---|---|---|
| `GET` | `/api/v1/feed` | Paginated signal (or noise) feed | `category`, `impact`, `symbols` (comma-separated watchlist), `include_noise=false`, `limit=30`, `cursor` |
| `GET` | `/api/v1/filings/{id}` | Full detail view for Evidence Drawer | Returns extraction + verbatim quote + 3M EOD price series + past precedent table |
| `GET` | `/api/v1/stats/today` | Top stat bar counters | Returns `scanned_today`, `noise_hidden_today`, `signals_today`, `last_updated_at` |
| `GET` | `/api/v1/health` | Liveness + last ingestion run status | Returns DB health + `last_run` metadata |
| `POST` | `/api/v1/ingest/trigger` | Trigger ingestion run (cron-only) | Protected by `X-Ingest-Secret` header |

All public `GET` endpoints set short HTTP cache headers (`Cache-Control: public, max-age=60`) and serve strictly from DB (`< 300ms` p95).

---

## 7. Frontend Design (Next.js App Router)

- **Zero Auth, Instant Value:** Opens directly into the Live Signal Feed with SSR/ISR initial load.
- **URL-Synced Filters:** Selecting `Order Wins` or `HIGH` impact updates query params (`?category=ORDER_WIN&impact=HIGH`) so filtered views are shareable.
- **Watchlist (`lib/watchlist.ts`):** Stored in `localStorage` under `nse_screener_watchlist_v1`. Selecting the `My Watchlist` tab passes `?symbols=KEC,INFY,TCS` to `/api/v1/feed`.
- **Components:**
  - `StatBar`: Displays `487 scanned → 461 noise hidden → 26 high-signal` + `Last updated X mins ago` badge.
  - `SignalCard`: Renders category badge, impact pill, company + live LTP / day % / volume multiple, 1-line headline, extracted deal metrics, technical pill (`6% below 52W High · Above 200 DMA`), and precedent badge.
  - `EvidenceDrawer`: Slide-over panel showing:
    1. Structured Bullish / Watch-out bullets + highlighted verbatim `evidence_quote` + `"Open Official NSE PDF ↗"` button.
    2. 3-month interactive Price & Volume chart (`Recharts`) with markers on prior signal dates.
    3. Historical Precedent table (`Date | Event | +1D Return | +5D Return`).
- **Disclaimer Footer:** Persistent subtle banner: *"Data sourced via NSE official MCP & public exchange filings. For informational & educational purposes only — not SEBI-registered investment advice."*

---

## 8. Offline Evaluation Design (`evals/`)

- **Dataset (`evals/golden_filings.jsonl`):** 50–100 real historical NSE announcements manually labeled with `{ "source_filing_id", "raw_subject", "raw_category", "expected_is_signal", "expected_category" }`.
- **Metrics (`evals/run_eval.py`):**
  - Runs Stage 1 (`noise_filter.py`) across the dataset and prints a confusion matrix:
    - Target: **Signal Recall ≥ 90%**, **Noise Precision ≥ 85%**.
  - Runs Stage 2 (`extractor.py`) on a 20-filing subset of PDFs and verifies:
    - Valid Pydantic JSON rate = **100%**.
    - Verbatim `evidence_quote` substring match rate ≥ **95%**.
- Outputs a markdown scorecard to `evals/reports/` that can be linked directly in the repo `README.md`.

---

## 9. Deployment, Config & Failure Modes

### Hosting Topology (Free / Low-Cost)
| Component | Platform | Region | Est. Cost |
|---|---|---|---|
| Frontend (Next.js) | Vercel (Hobby) | Global Edge | ₹0/mo |
| Backend API (FastAPI) | Fly.io / Cloud Run | **Mumbai (`bom` / `asia-south1`)** | ₹0–₹250/mo |
| Database | Supabase (Postgres) | Mumbai (`ap-south-1`) | ₹0/mo |
| Scheduled Cron | GitHub Actions (`ingest.yml`) | Runs every 30m, 9:00–18:00 IST Mon–Fri | ₹0/mo |
| LLM API | Gemini Flash (Stage 1 & 2) | Pay-as-you-go (~30–50 signals/day) | ₹50–₹150/mo |

### Required Environment Variables
```env
DATABASE_URL=sqlite+aiosqlite:///./dev.db   # Postgres URL in prod
LLM_API_KEY=...                             # Gemini / OpenAI key
NSE_MCP_CMMKT_URL=https://mcp.nseindia.in/cmmkt/mcp
NSE_MCP_BHAVCOPY_URL=https://mcp.nseindia.in/bhavcopy/cm/mcp
INGEST_SECRET=...                           # Protects POST /api/v1/ingest/trigger
CORS_ORIGINS=http://localhost:3000
```

### Graceful Degradation Matrix
| Failure Scenario | System Behavior |
|---|---|
| NSE announcements API returns `403` / timeout | Fall back to BSE announcements feed; log warning in `ingestion_runs`. |
| NSE MCP (`cmmkt` or `bhavcopy`) temporarily unavailable | Save Stage 2 filing extraction anyway with `market_context = null`; UI shows *"Market context pending"* badge and retries on next cron tick. |
| Scanned / huge (>10 page) PDF | Truncate at 10 pages (`pdf_truncated=true`) or fall back to headline-only summary; never crash the pipeline. |
| All upstream feeds down | FastAPI continues serving cached DB feed with *"Last updated at …"* timestamp. |
