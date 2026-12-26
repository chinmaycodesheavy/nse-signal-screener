# Implementation Plan: NSE Filing "Signal vs. Noise" Screener

> Grounded in [intent.md](file:///c:/Users/dell/Downloads/AI-Engineering-Job-Switch/intent.md) and [design.md](file:///c:/Users/dell/Downloads/AI-Engineering-Job-Switch/design.md).  
> Strategy: Build vertically in small, verifiable phases. Every phase ends with a concrete **Exit Gate** before moving to the next.

---

## Phase 0 — Spike & Environment Verification (~1–2 hours)
**Goal:** Eliminate the two biggest external unknowns up front — NSE's official MCP tool schemas and live corporate announcements fetching — before writing application boilerplate.

### Tasks
- [ ] **0.1 Scaffold repo root & backend skeleton:**
  - Create `nse-signal-screener/` with `backend/`, `frontend/`, `evals/`, and `.gitignore`.
  - Initialize Python environment in `backend/` (`pyproject.toml` with `fastapi`, `uvicorn`, `mcp`, `httpx`, `sqlalchemy`, `aiosqlite`, `pydantic-settings`, `pypdf`, `google-genai` / `openai`, `pytest`).
  - Add `backend/.env.example` with all required variables from `design.md`.
- [ ] **0.2 NSE MCP Spike (`backend/scripts/spike_mcp.py`):**
  - Connect to `https://mcp.nseindia.in/cmmkt/mcp` and `https://mcp.nseindia.in/bhavcopy/cm/mcp` using the official `mcp` Python SDK.
  - Print all available tool names, input schemas, and sample responses for 1 liquid ticker (e.g. `RELIANCE` or `KEC`).
  - Record exact tool names & payload shapes in a short comment/doc block so `nse_mcp_client.py` has zero guesswork.
- [ ] **0.3 Announcements Feed Spike (`backend/scripts/spike_announcements.py`):**
  - Test fetching the latest 20 NSE corporate announcements (headers + cookie warmup) and download 1 sample PDF.
  - Test BSE public announcements API as fallback and verify ISIN → NSE symbol mapping.

### Phase 0 Exit Gate
- `python backend/scripts/spike_mcp.py` successfully lists tools and returns live + historical data for a test ticker.
- `python backend/scripts/spike_announcements.py` returns ≥10 real announcements with working PDF URLs.

---

## Phase 1 — Core Data Layer, Pipeline & Evals (~1–2 days)
**Goal:** Build the end-to-end analyze-once Python pipeline, deterministic financial math, local SQLite persistence, and the offline eval suite.

### Tasks
- [ ] **1.1 Config, DB Models & Migrations:**
  - Implement `backend/app/config.py`, `backend/app/db/session.py`, and `backend/app/db/models.py` (`filings`, `filing_extractions`, `market_contexts`, `eod_prices`, `ingestion_runs`).
  - Add Pydantic schemas in `backend/app/schemas/filing.py` and `backend/app/schemas/market.py`.
- [ ] **1.2 Announcements Fetcher (`backend/app/services/announcements.py`):**
  - Implement NSE fetcher + automatic BSE fallback + deduplication against `filings.source_filing_id`.
- [ ] **1.3 Stage 1 — Two-Tier Noise Filter (`backend/app/services/noise_filter.py`):**
  - Implement deterministic regex pre-filter for obvious compliance spam (*Trading Window Closure*, *Loss of Share Certificate*, *Reg 74(5)*, etc.).
  - Implement fast LLM classifier returning strict `NoiseClassification` schema.
  - Add unit tests in `backend/tests/test_noise_filter.py`.
- [ ] **1.4 Stage 2 — Bounded PDF Parser & Grounded Extractor:**
  - Implement `backend/app/services/pdf_parser.py` (`10s` timeout, `10 MB` cap, first 10 pages cap, scanned-PDF detection).
  - Implement `backend/app/services/extractor.py` returning strict `FilingExtraction` with SEBI non-advisory system prompt and normalized substring verification of `evidence_quote`.
- [ ] **1.5 Stage 3 — NSE MCP Client & Deterministic Analytics:**
  - Implement `backend/app/services/nse_mcp_client.py` using the verified Phase 0 tool names + `eod_prices` DB cache.
  - Implement `backend/app/services/analytics.py` (pure Python: `volume_multiple_20d`, `pct_from_52w_high`, `above_50_dma`, `above_200_dma`, and `+1D`/`+5D` historical precedent calculation).
  - Add unit tests in `backend/tests/test_analytics.py` covering edge cases (missing volume, <200 days history, market holidays).
- [ ] **1.6 Pipeline Orchestrator & CLI (`backend/app/services/pipeline.py`, `backend/scripts/run_ingest.py`):**
  - Wire Stages 0 → 1 → 2 → 3 with graceful degradation (if MCP fails, still persist Stage 2 extraction with `market_context = null`).
  - Record every run in `ingestion_runs`.
- [ ] **1.7 Offline Evaluation Harness (`evals/`):**
  - Collect and label 50 real NSE announcements in `evals/golden_filings.jsonl`.
  - Implement `evals/run_eval.py` to compute Signal Recall, Noise Precision, F1, and 20-PDF verbatim quote grounding rate.
  - Iterate on rules/prompt until **Signal Recall ≥ 90%** and **Noise Precision ≥ 85%**.

### Phase 1 Exit Gate
- `pytest backend/tests` passes 100%.
- `python backend/scripts/run_ingest.py` populates local SQLite with real Signal + Noise filings, verbatim PDF quotes, and NSE MCP market context.
- `python evals/run_eval.py` meets `intent.md` targets and writes a scorecard to `evals/reports/`.

---

## Phase 2 — FastAPI Backend & Next.js MVP Frontend (~1–2 days)
**Goal:** Expose the DB-cached read API and build the clean, zero-login Next.js Signal Feed + Evidence Drawer.

### Tasks
- [ ] **2.1 FastAPI Read & Trigger Endpoints (`backend/app/api/v1/`):**
  - `GET /api/v1/feed` (filters: `category`, `impact`, `symbols`, `include_noise`, cursor pagination).
  - `GET /api/v1/filings/{id}` (full extraction + 3-month cached EOD series + precedent table).
  - `GET /api/v1/stats/today` (`scanned_today`, `noise_hidden_today`, `signals_today`, `last_updated_at`).
  - `GET /api/v1/health` and secret-gated `POST /api/v1/ingest/trigger`.
  - Add `Cache-Control` headers and FastAPI integration tests (`backend/tests/test_api.py`).
- [ ] **2.2 Next.js Project Setup (`frontend/`):**
  - Initialize Next.js (App Router + TypeScript + Tailwind CSS) + `recharts` + `lucide-react`.
  - Create typed API client (`src/lib/api.ts`), shared types (`src/lib/types.ts`), and `localStorage` watchlist helper (`src/lib/watchlist.ts`).
- [ ] **2.3 Core UI Components:**
  - `StatBar.tsx`: *"X filings scanned → Y noise hidden → Z high-signal"* + `Last updated` timestamp.
  - `FilterBar.tsx`: Category pills, Universe (`All NSE` / `My Watchlist`), Impact filter, and `Show hidden noise` toggle synced to URL query params.
  - `SignalCard.tsx`: Clean 5-second scannable card matching `design.md` (event badge, live LTP + day % + vol multiple, deal metrics, technical pill, precedent summary, `+ Watchlist` button).
  - `EvidenceDrawer.tsx` + `PriceChart.tsx`: Slide-over drawer with bullish/watch-out bullets, highlighted verbatim PDF quote, `"Open Official NSE PDF ↗"` link, 3-month price/volume chart, and historical precedent table.
  - `WatchlistModal.tsx` + persistent SEBI non-advisory disclaimer footer in `layout.tsx`.

### Phase 2 Exit Gate
- Running FastAPI (`localhost:8000`) + Next.js (`localhost:3000`) displays real ingested NSE filings end-to-end.
- Category filtering, `Show hidden noise` toggle, Watchlist filtering, and Evidence Drawer all work smoothly with `< 300ms` API latency.

---

## Phase 3 — Production Deployment, Cron & Hardening (~0.5–1 day)
**Goal:** Ship a live, publicly accessible URL with automated market-hours ingestion and zero manual babysitting.

### Tasks
- [ ] **3.1 Production Database (Supabase Postgres — Mumbai `ap-south-1`):**
  - Provision free-tier Supabase project, set `DATABASE_URL`, and run Alembic migrations.
- [ ] **3.2 Deploy FastAPI Backend (Mumbai Region):**
  - Add `backend/Dockerfile` and deploy to Fly.io (`bom`) or Google Cloud Run (`asia-south1`).
  - Configure production secrets (`DATABASE_URL`, `LLM_API_KEY`, `INGEST_SECRET`, `CORS_ORIGINS`).
  - Verify `GET /api/v1/health` and live `POST /api/v1/ingest/trigger` from the deployed India IP.
- [ ] **3.3 Automated Ingestion Cron (`.github/workflows/ingest.yml`):**
  - Schedule GitHub Actions workflow every 30 minutes during NSE market hours (Mon–Fri, 9:00–18:00 IST / `03:30–12:30 UTC`) calling `POST /api/v1/ingest/trigger` with `X-Ingest-Secret`.
- [ ] **3.4 Deploy Next.js Frontend (Vercel):**
  - Connect repo to Vercel, set `NEXT_PUBLIC_API_URL`, and verify live feed + Evidence Drawer + PDF links on desktop & mobile.
- [ ] **3.5 Portfolio Polish (`README.md`):**
  - Add live demo URL, architecture diagram, eval scorecard numbers from Phase 1, and clear NSE attribution + SEBI disclaimer.

### Phase 3 Exit Gate
- Public Vercel URL loads live NSE filings with zero login.
- At least 2 consecutive scheduled GitHub Actions cron runs succeed during market hours without errors.
- All Success Criteria checkboxes in [intent.md](file:///c:/Users/dell/Downloads/AI-Engineering-Job-Switch/intent.md) are verified.
