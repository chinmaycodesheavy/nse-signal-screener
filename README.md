# NSE Filing "Signal vs. Noise" Screener

**Live Demo:** https://nse-signal-screener.vercel.app *(zero login required)*

An AI-powered corporate filing screener for Indian equities that filters out ~80% routine NSE compliance noise, extracts structured facts from high-signal PDFs with **verbatim citations**, and enriches every event with live & historical market context via **NSE's official Model Context Protocol (MCP) servers**.

> **Disclaimer:** Data is sourced via NSE’s official MCP endpoints (`cm-market` and `nse-bhavcopy`) and public exchange filings. Strictly for **informational and educational purposes only** — not SEBI-registered investment advice.

---

## Why This Exists
NSE publishes hundreds of corporate announcements every trading day, and most are routine SEBI compliance filings (*trading window closures, loss of share certificates, Reg 74(5) certificates, newspaper clippings*). This app runs an **analyze-once** ingestion pipeline so retail investors can scan material events (*order wins, capex, acquisitions, promoter actions, regulatory orders*) in 5 seconds — complete with:
- **Verified PDF Evidence:** Exact verbatim quote checked against extracted PDF text + direct link to the official NSE PDF.
- **Deterministic Market Context (NSE MCP):** Live LTP, day % change, 20-day volume multiple, distance from 52-week high, 50/200 DMA flags, and 3-month EOD price chart.
- **Historical Precedent:** Deterministic `+1D` and `+5D` post-event returns computed in Python (never by an LLM) from cached `nse-bhavcopy` history.

---

## Architecture

```mermaid
flowchart LR
    NSE_ANN["NSE Corporate Announcements"] --> FETCH["Deduplicated Ingest"]
    FETCH --> S1["Stage 1: Regex + Fast LLM Noise Filter"]
    S1 -- "Noise (~80%)" --> DB[("SQLite / Supabase Postgres")]
    S1 -- "Signal (~20%)" --> S2["Stage 2: Bounded PDF Parser + Gemini Structured Extractor"]
    S2 --> S3["Stage 3: Official NSE MCP (cmmkt + bhavcopy) + Pure-Python Math"]
    S3 --> DB
    DB --> API["FastAPI Read API (<300ms)"]
    API --> UI["Next.js App Router UI (Vercel)"]
```

### Engineering Highlights
- **Programmatic Remote MCP Client & Multi-Tool Agent:** Connects directly to `https://mcp.nseindia.in/cmmkt/mcp` and `https://mcp.nseindia.in/bhavcopy/cm/mcp` via the official Python `mcp` SDK (`streamable_http_client`), with a live 10-tool **NSE MCP Deep-Dive Agent** executing parallel tool calls inside the Evidence Drawer.
- **Two-Stage Cost & Latency Routing:** Free deterministic regex rules discard obvious compliance spam before calling `gemini-3.5-flash-lite` (Stage 1) and `gemini-3.5-flash` / `flash-lite` (Stage 2 PDF extraction).
- **Smart Page Ranking PDF Parser:** Scans up to 120 pages locally in Python, always retains Pages 1–3 (SEBI Reg 30 cover + Annexure A), and ranks remaining pages by financial materiality density so buried tables aren't missed.
- **Zero-LLM Financial Math & Strict Guardrails:** All SMAs, volume multiples, 52W distances, and `+1D/+5D` event returns are computed deterministically in [`backend/app/services/analytics.py`](backend/app/services/analytics.py); `/ask` enforces strict domain & SEBI non-advisory guardrails, a 30-min `(filing_id, question)` cache, and per-IP rate limiting.
- **Full Production Observability (Arize AX / OpenInference):** Auto-instruments `google-genai` LLM calls alongside custom `AGENT`, `TOOL` (`mcp_tool:nse-bhavcopy:*` / `cm-market:*`), and `CHAIN` spans via `arize-otel`.

---

## Production Observability (Arize AX Trace Waterfall)

Every live deep-dive query and GitHub Actions ingestion run is traced end-to-end via OpenTelemetry (`arize-otel` + `openinference-instrumentation-google-genai`). Below is a real production trace for `RRKABEL` (`POST /api/v1/filings/{id}/ask`): **`5.57s` total latency**, **`4,168` tokens**, **`$0.001776` per uncached multi-tool query**, and **3 parallel NSE MCP tool calls**:

![Arize AX Production Trace Waterfall](docs/arize-trace-waterfall.png)

---

## Offline Eval Scorecard (50 Real NSE Filings — Dec 23–26, 2026)
Run via `python evals/run_eval.py` against **50 real corporate announcements** fetched from NSE's live equities API (25 signals + 25 compliance noise, each with real timestamps and `nsearchives.nseindia.in` PDF links in [`evals/golden_filings.jsonl`](evals/golden_filings.jsonl)):

| Metric | Result | Target (`intent.md`) |
|---|---|---|
| **Signal Recall** | **96.0%** (`24/25`) | ≥ 90.0% |
| **Noise Precision** | **95.8%** (`23/24`) | ≥ 85.0% |
| **Signal F1** | **94.1%** | — |
| **Category Accuracy** | **83.3%** | — |
| **Backend Unit & API Tests** | **14/14 Passed** | 100% |

*(Stage routing: 16/25 noise filings dropped at ₹0 cost by regex pre-filter; remaining filings classified by `gemini-3.5-flash-lite` with automatic heuristic fallback during Free-Tier 15 RPM `429`/`503` spikes. Real-world error analysis surfaced 2 fallback edge cases: plural `"orders"` and `"SEBI (LODR)"` boilerplate on investor-meet notices.)*

---

## Local Setup

### 1. Backend (FastAPI + NSE MCP Pipeline)
```bash
cd backend
uv venv .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"

# Optional: copy .env.example -> .env and add GEMINI_API_KEY
cp .env.example .env

# Run one live ingestion pass (populates backend/dev.db with real NSE filings + MCP prices)
.venv/Scripts/python.exe scripts/run_ingest.py --limit 20

# Start FastAPI server
.venv/Scripts/uvicorn.exe app.main:app --reload --port 8000
```

### 2. Frontend (Next.js App Router)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### 3. Tests & Evals
```bash
# Unit + FastAPI integration tests
PYTHONPATH=backend backend/.venv/Scripts/pytest.exe backend/tests -v

# 50-filing Stage 1 eval scorecard
backend/.venv/Scripts/python.exe evals/run_eval.py
```

---

## Production Deployment (Mumbai Region — Free / Low-Cost)

1. **Database (Supabase Postgres — `ap-south-1` Mumbai):**
   - Create a free Supabase project and copy the Postgres connection string (`DATABASE_URL`).
   - `config.py` automatically converts `postgres://` / `postgresql://` to `postgresql+asyncpg://`.
2. **Backend API (Fly.io — Mumbai `bom`):**
   - Deploying in Mumbai avoids NSE cloud IP geo-blocking.
   ```bash
   cd backend
   fly launch --no-deploy --region bom
   fly secrets set \
     DATABASE_URL="postgresql://..." \
     GEMINI_API_KEY="..." \
     INGEST_SECRET="$(openssl rand -hex 24)" \
     CORS_ORIGINS="https://your-app.vercel.app"
   fly deploy
   ```
3. **Scheduled Ingestion Cron (GitHub Actions):**
   - Add `API_BASE_URL` (your Fly.io URL) and `INGEST_SECRET` to GitHub Repository Secrets.
   - [`.github/workflows/ingest.yml`](.github/workflows/ingest.yml) automatically triggers ingestion every 30 minutes during NSE market hours (Mon–Fri, 9:00–18:00 IST).
4. **Frontend (Vercel):**
   - Import the repo in Vercel with root directory `frontend`.
   - Set `NEXT_PUBLIC_API_URL=https://your-fly-app.fly.dev` and deploy.
