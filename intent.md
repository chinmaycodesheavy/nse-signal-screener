# Project Intent: NSE Filing "Signal vs. Noise" Screener

## 1. Overview & Problem Statement
Every trading day, hundreds of corporate announcements and PDF filings are published for NSE-listed companies. Roughly 80% of them are routine regulatory compliance noise (*trading window closures, loss of share certificates, newspaper publications*), burying genuinely material events (*large order wins, capacity expansions, acquisitions, promoter pledge changes, regulatory penalties*).

**One-Sentence Pitch:**  
An AI-powered corporate filing screener that filters out NSE compliance noise, extracts structured facts from high-signal PDFs with verbatim citations, and enriches each event with live & historical market context via NSE's official MCP servers.

---

## 2. Goals

### Product & User Goals
- **Eliminate filing fatigue:** Surface only high-signal corporate announcements in a clean, scannable feed with a visible *"X noise filings hidden"* counter.
- **5-second comprehension:** Let a retail investor immediately see *what happened*, *how big it is*, *whether the stock already reacted today*, and *how the stock historically reacted to similar events*.
- **Zero-friction access:** Allow anyone to browse the live signal feed and filter by event category or watchlist (`localStorage`) without creating an account.
- **Verifiable trust:** Every extracted number or claim links directly to an exact quoted snippet and the original official filing PDF.

### AI Engineering & Learning Goals
- **Programmatic MCP integration:** Connect a production Python backend directly to NSE’s official remote MCP endpoints (`nse-bhavcopy` and `cm-market`) using the official `mcp` SDK.
- **Cost & latency routing:** Implement a two-stage pipeline (cheap/fast noise classifier → structured LLM extraction + MCP enrichment only on high-signal filings).
- **Deterministic financial math:** Strictly separate LLM reasoning (reading/classifying PDFs) from deterministic Python computation (returns, 20-day average volume multiples, distance from 52-week high/low, historical `+1D`/`+5D` reactions).
- **Measurable AI evaluation:** Build a lightweight offline eval dataset (50+ labeled real NSE filings) to benchmark classifier precision/recall and extraction accuracy.
- **Production deployment:** Ship a live, publicly accessible FastAPI + Next.js web app with automated scheduled ingestion.

---

## 3. Non-Goals (Explicitly Out of Scope for v1)
- **No trade execution or broker integration:** Strictly an informational research tool; no order placement, Zerodha/Upstox execution, or portfolio syncing.
- **No investment advice or buy/sell ratings:** Never output "Buy", "Sell", "Target Price", or SEBI-regulated advisory language.
- **No intraday tick-level charting or F&O/options chain analytics:** Official NSE MCP provides near-real-time snapshots and 5-year EOD data, not tick feeds or derivatives.
- **No open-ended "chat with any stock" wrapper:** Focus on structured, proactive signal cards rather than a generic chatbot interface.
- **No complex user auth, subscriptions, or paywalls:** Keep v1 login-free (browser `localStorage` watchlist) and free to use in compliance with NSE MCP terms.
- **No full-text RAG over annual reports / concalls in v1:** Scope strictly to daily corporate announcements and their attached PDFs.

---

## 4. Target User Experience
1. **Main Feed (Next.js):**
   - Top summary bar: *Filings scanned → Noise hidden → High-signal events today*.
   - Filter bar: Event category (`Order Wins`, `Capex`, `Acquisitions`, `Promoter Activity`, `Regulatory`, `Earnings`), Universe (`All NSE`, `Nifty 500`, `My Watchlist`), and a `Show hidden noise` toggle.
   - **Signal Card:** Displays ticker, event tag, impact badge, 1-line headline, extracted key metrics (deal size, counterparty, timeline), live price & volume multiple (`cm-market`), technical position (`nse-bhavcopy`), and historical precedent (`+1D`/`+5D` avg reaction).
2. **Evidence & Context Drawer (on card click):**
   - Structured summary paired with **verbatim PDF quotes** and direct link to the source filing PDF.
   - 3-month price & volume chart with past event markers (powered by `nse-bhavcopy`).
   - Historical precedent table showing past similar filings and their post-event returns.
3. **Personal Watchlist:**
   - Users add tickers locally to filter the feed to only their holdings (optional Telegram alert channel in v2).

---

## 5. Planned Architecture (Option B: FastAPI + Next.js)
- **Ingestion & Enrichment Worker (Python):**
  - Scheduled every 15–30 minutes during Indian market hours (9:00 AM – 6:00 PM IST).
  - Pulls new corporate announcements (NSE announcements feed, with BSE filings API as a cloud-friendly fallback).
  - Runs **Stage 1 (Noise Filter)** → discards routine compliance filings.
  - Runs **Stage 2 (PDF Parser + Structured Extraction)** → strict Pydantic schema with mandatory verbatim evidence quote.
  - Runs **Stage 3 (NSE MCP Enrichment)** → queries `https://mcp.nseindia.in/cmmkt/mcp` and `https://mcp.nseindia.in/bhavcopy/cm/mcp` + deterministic Python math for volume spikes, 52W range, and historical event reactions.
- **Database:** Supabase (Postgres) or Turso (SQLite) — stores classified filings, extracted JSON, and cached EOD price history so each filing is analyzed **once**.
- **Backend API:** FastAPI serving paginated feeds, filters, detail views, and health/metrics endpoints (deployed on Render / Railway / Fly.io in an India region such as Mumbai).
- **Frontend:** Next.js (App Router) + Tailwind CSS deployed on Vercel.

---

## 6. Success Criteria

### Product & Functional
- [ ] Live deployed URL accessible publicly with zero login required.
- [ ] Automated ingestion refreshes new filings at least every 30 minutes during NSE market hours without manual intervention.
- [ ] Every displayed Signal Card includes: structured event fields, verbatim PDF citation + working PDF link, live/latest price + volume multiple, and 52-week technical context from NSE MCP.
- [ ] Watchlist filtering and category filtering respond in `< 300ms` (served from DB cache, never blocking on live LLM/MCP calls per page load).

### AI Quality & Evals
- [ ] **Noise Classifier Eval (on ≥ 50 labeled real NSE filings):**
  - High-signal **Recall ≥ 90%** (rarely misses major order wins, acquisitions, or promoter events).
  - Noise **Precision ≥ 85%** (keeps the feed genuinely clean).
- [ ] **Extraction Grounding:** 0% hallucinated deal values across a 20-filing manual audit (every extracted number matches the cited PDF snippet).
- [ ] **Deterministic Math Verification:** 100% of price changes, volume multiples, and historical returns are computed in Python from raw MCP data, never generated by the LLM.

### Engineering & Reliability
- [ ] Graceful degradation: if NSE MCP or the announcements feed temporarily times out, the app serves cached data with a clear *"Last updated"* timestamp instead of crashing.
- [ ] Total recurring infrastructure + LLM cost stays under **₹500/month (~$6/month)** at steady state.

---

## 7. Constraints & Guardrails

### Legal, Compliance & Licensing
- **NSE MCP Terms of Use:** Official NSE MCP endpoints are strictly for **informational, educational, and non-commercial use**. The app must remain free/non-commercial and attribute data to NSE.
- **SEBI Non-Advisory Guardrail:** Display a clear site-wide disclaimer (*"For informational and educational purposes only. Not SEBI-registered investment advice."*). System prompts must explicitly forbid price targets or buy/sell recommendations.

### Technical Constraints
- **NSE Cloud IP / Geo-Blocking:** `nseindia.com` announcements endpoints frequently block non-Indian cloud IPs or requests without valid session headers. Mitigation: deploy the ingestion worker in an India region (e.g., Mumbai `bom`/`asia-south1`) and support BSE's public announcements API as a reliable fallback.
- **Rate Limits & Caching:** Never call NSE MCP on every frontend user request. Cache `nse-bhavcopy` historical data in the database and refresh EOD data once daily after market close.
- **Analyze-Once Cost Control:** Run LLM classification and PDF extraction strictly once per unique filing ID, deduplicated in the database.
- **PDF Size / Scanned PDFs:** Cap PDF parsing page limits (e.g., first 10 pages or fallback to headline/OCR notice) to prevent token blowups on 200-page annual filings.

---

## 8. Phased Delivery Plan
- **Phase 0 — Spike & Verification:** Connect to `mcp.nseindia.in/bhavcopy/cm/mcp` and `mcp.nseindia.in/cmmkt/mcp` via Python `mcp` SDK; inspect exact tool schemas and test fetching live announcements.
- **Phase 1 — Core Pipeline & Eval:** Build Stage 1 (noise filter), Stage 2 (PDF structured extractor), Stage 3 (NSE MCP enricher), SQLite/Postgres cache, and the 50-filing eval script.
- **Phase 2 — API & UI (MVP):** Build FastAPI endpoints + Next.js Signal Feed, Detail Drawer, and `localStorage` Watchlist.
- **Phase 3 — Deployment & Hardening:** Deploy Next.js (Vercel), FastAPI + Cron Worker (Mumbai region), DB (Supabase/Turso), add error logging and rate-limit caching.
