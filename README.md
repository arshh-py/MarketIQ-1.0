# MarketIQ — Evidence-Based SERP Business Intelligence Platform

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Python: 3.10+](https://img.shields.io/badge/Python-3.10+-brightgreen.svg)](https://www.python.org/)
[![Vue: 3](https://img.shields.io/badge/Vue-3-emerald.svg)](https://vuejs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-teal.svg)](https://fastapi.tiangolo.com/)

> **Attribution & Lineage:** MarketIQ builds upon and preserves the original [Rankenberry SEO Rank Tracker](https://github.com/your-username/seo-rank-tracker) open-source core, expanding from traditional URL-based rank tracking into an evidence-based, general-purpose SERP business intelligence platform across any industry and global location.

---

## 1. Product Overview

MarketIQ is a lightweight, self-hostable business intelligence engine that queries search engines (SpaceSERP, Serper.dev, SerpApi, or offline deterministic simulator), discovers active local business entities, deduplicates them across search queries, and analyzes market positioning across four structured analytical layers:

```
Industry + Location
       │
       ▼
[Search Query Generator] ──► [SERP API Provider] (SpaceSERP / Serper / SerpApi / Demo)
                                      │
                                      ▼
                             [Entity Extraction & Deduplication]
                                      │
                                      ▼
                             [SQLite Evidence Database]
                                      │
      ┌───────────────────────────────┴───────────────────────────────┐
      ▼                               ▼                               ▼
Layer 1: Basic Analytics    Layer 2: Statistical Analytics    Layer 3: AI Intelligence
 • Best & Average Rank       • Longitudinal Trend Series       • Verified Facts
 • Visibility Score (1-100)  • Simple Moving Averages (SMA)    • Statistical Findings
 • Price & Review Metrics    • Outlier Detection (Z-score/IQR) • AI Interpretations
 • Market Peer Comparison    • Rate of Change & Growth %       • Actionable Recommendations
                                      │
                                      ▼
                         Layer 4: Research Intelligence
                          • OpenAlex Scholarly Graph
                          • Semantic Scholar API
                          • Peer-Reviewed Empirical Citations
```

---

## 2. Key Capabilities & Analytical Layers

### Business Discovery & Entity Resolution
- **Multi-industry & multi-location:** Discover restaurants, hotels, clinics, retail shops, SaaS, schools, and professional services across any global city (e.g., Jaipur, London, New York, Singapore).
- **Automated query expansion:** Expands base industry terms into localized commercial queries.
- **Intelligent deduplication:** Deduplicates businesses using normalized domains and fuzzy name matching to prevent duplicates across queries while updating rank history.
- **Data provenance:** Captures data source attribution (`SpaceSERP`, `Serper`, `Manual Entry`, `Demo SERP Simulator`), exact timestamps, and search query lineage.

### The Four Analytical Layers
1. **Layer 1 — Basic Analytics:**
   - Real calculations for Best Rank, Average Rank, Search Visibility Index (0–100), Observed Pricing, and Customer Review Ratings.
   - **Missing Data Honesty:** Never fabricates prices or ratings when unavailable in search results; explicitly labels data gaps.
   - Computes market peer averages and percentage price differentials.
2. **Layer 2 — Statistical Analytics:**
   - Longitudinal tracking with Simple Moving Averages (SMA), growth/decline rate of change percentages, and standard deviations.
   - Dual-algorithm statistical outlier detection using Z-scores and Interquartile Range (IQR).
   - Real price history tracking without synthetic curve generation.
   - Interactive date filtering and query filtering backed by Plotly.js charts.
3. **Layer 3 — AI Business Intelligence:**
   - Structured JSON outputs strictly separated into **Verified Facts** (with observation IDs), **Statistical Findings**, **AI Interpretations**, and **Uncertain Predictions**.
   - Pluggable external LLM support (Gemini, OpenAI-compatible, Anthropic, Ollama).
   - Requires a configured external LLM key; the UI clearly reports unavailable analysis rather than simulating a live request.
4. **Layer 4 — Research Intelligence:**
   - Integrates with OpenAlex and Semantic Scholar APIs to retrieve peer-reviewed empirical papers.
   - Full citation generation with DOIs, author lists, and reconstructed inverted-index abstracts.
   - Distinguishes general academic literature from direct local-market empirical observations.

---

## 3. Technology Stack

- **Backend:** Python 3.10+ with FastAPI, SQLite (WAL mode), APScheduler, Uvicorn, and HTTPX.
- **Frontend:** Vue 3, Vite, Pinia state management, Bulma CSS, and Plotly.js.
- **Legacy Compatibility:** Preserves Rankenberry SEO Rank Tracker routes (`/legacy/rank-table`, `/legacy/keywords`, `/legacy/schedule`).

---

## 4. Installation & Local Development

### Prerequisites
- Python 3.10, 3.11, 3.12, or 3.13
- Node.js 18+ and npm

### Step 1: Clone Repository
```bash
git clone https://github.com/your-username/MarketIQ-1.0.git
cd MarketIQ-1.0
```

### Step 2: Backend Setup
```bash
cd backend
python -m venv venv

# Windows (PowerShell):
venv\Scripts\Activate.ps1
# Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### Step 3: Frontend Setup
```bash
cd ../frontend/rankenberry-frontent
npm install
npm run build
```

---

## 5. Configuration & Environment Variables

Create a `.env` file in the root or `backend/` directory (refer to `.env.example`):

```ini
# Database & Core
DATABASE_URL=sqlite:///./marketiq.db
DEMO_MODE=true

# SERP Providers (Scrapingdog is the primary live provider)
SERP_PROVIDER=scrapingdog
SCRAPINGDOG_API_KEY=
SPACESERP_API_KEY=
SERPER_API_KEY=
SERPAPI_KEY=

# LLM Providers (required for Layer 3)
LLM_PROVIDER=scrapingdog   # Uses SCRAPINGDOG_API_KEY; alternatives: gemini, openai, anthropic, ollama
LLM_API_KEY=
LLM_MODEL=gemini-2.5-flash

# Scholarly Research
OPENALEX_EMAIL=researcher@marketiq.local
```

> **Demo Mode:** When external API keys are omitted or `DEMO_MODE=true`, MarketIQ runs with its internal deterministic SERP simulator and Rule-Engine Evidence Analyzer. No credit card or paid API keys are required.

---

## 6. Running the Application

### Running the Backend Server
```bash
cd backend
python -m uvicorn app:app --host 0.0.0.0 --port 5001 --reload
```
API Documentation (Swagger UI) is available at: `http://localhost:5001/docs`

### Running the Frontend (Development)
```bash
cd frontend/rankenberry-frontent
npm run dev
```
Open `http://localhost:5173` in your browser.

### Single-Process Static Production Serving
When `frontend/rankenberry-frontent/dist` is built, FastAPI automatically serves the static bundle and SPA router directly on `http://localhost:5001/`.

---

## 7. Running the Test Suite

Execute the comprehensive test suite verifying all 4 layers, database persistence, deduplication, and error handling:

```bash
cd backend
python -m pytest tests/test_marketiq.py -v
```

Execute the automated End-to-End User Journey verification:
```bash
cd backend
python tests/run_e2e_verification.py
```

---

## 8. Raspberry Pi Zero 2 W Compatibility

MarketIQ has been specifically audited for deployment on constrained single-board computers like the **Raspberry Pi Zero 2 W (512 MB RAM)**:
- **Zero Heavy ML Dependencies:** Uses Python's native standard library (`statistics`, `math`) instead of pandas/scipy/scikit-learn.
- **Single Process:** Node.js/Vite is only needed during development; the Pi serves pre-built static assets directly from FastAPI/Uvicorn.
- **External AI Execution:** AI processing is offloaded to remote cloud APIs, requiring no local LLM inference on the Pi.
- Detailed step-by-step instructions, systemd service configuration, and memory cap settings are documented in [deploy/raspberry_pi/RASPBERRY_PI_DEPLOYMENT.md](file:///d:/MarketIQ-1.0/deploy/raspberry_pi/RASPBERRY_PI_DEPLOYMENT.md).

---

## 9. Known Limitations

- **Search Engine Snippet Limitations:** Live SERP providers occasionally truncate pricing and review metadata in search snippets. When not present in the snippet, MarketIQ reports `Not Observed` rather than guessing.
- **Scholarly Abstract Reconstructions:** Academic papers from OpenAlex with closed licensing or missing inverted indexes do not have plain-text abstracts; in those cases, the DOI and publication venue are provided.
- **Google Search Console OAuth:** GSC integration requires active Google Cloud Console credentials and is scoped to verified domains.
