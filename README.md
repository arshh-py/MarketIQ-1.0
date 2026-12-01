# MarketIQ

MarketIQ is a market-research dashboard for discovering businesses, examining search visibility, and exploring product-related places. It combines live provider results with stored observations, statistical analysis, AI-generated interpretation, and scholarly context.

The project extends the existing Rankenberry SEO Rank Tracker and retains its legacy routes. It is licensed under [AGPL-3.0](LICENSE).

## What it does

- **Discover businesses:** search by industry, city, and optional brand or product terms. Results are candidates derived from public search listings, not independently verified businesses.
- **Basic analytics:** inspect collected rankings, visibility, reviews, and available price observations with their source and time.
- **Statistical analytics:** compare observations for the same query over time. Trends need repeated collections; missing history is not generated.
- **AI intelligence:** generate an interpretation using the configured provider. AI can make mistakes; check its claims and references against original sources.
- **Research intelligence:** find academic papers through OpenAlex or Semantic Scholar, with a Crossref fallback. Papers generally provide industry background, not proof of a local trend.
- **Product places map:** query Scrapingdog Google Maps Search and plot returned coordinates. Enter a product and city; optionally enter a place category such as hotels or farms. A map listing is a lead to investigate, **not evidence that the place needs the product**.
- **Scheduled collection:** configure a five-hour or other recurring search while the backend remains running.

The Raspberry Pi page describes a proposed hardware deployment; the hosted version does not claim an attached Pi. See [hosting notes](deploy/HOSTING.md) and the [technical-round guide](docs/TECHNICAL_ROUND.md).

## Stack and flow

Vue 3 + Vite + Pinia + Leaflet and Plotly → FastAPI → Scrapingdog / research providers → SQLite. APScheduler runs collection jobs in the backend process. The Scrapingdog key stays on the backend; map responses expose selected listing fields and Google Maps links, not provider URLs containing the key. Map tiles use OpenStreetMap.

## Run locally on Windows

Prerequisites: Python 3.10+ and Node.js 20. From the repository root in PowerShell:

```powershell
cd backend
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item ..\.env.example .env
notepad .env
```

In Notepad set the following values; replace the placeholder with your own key and save the file:

```dotenv
DEMO_MODE=false
SERP_PROVIDER=scrapingdog
SCRAPINGDOG_API_KEY=YOUR_KEY_HERE
LLM_PROVIDER=scrapingdog
```

These are **file contents**, not PowerShell commands. Never commit or share your key. The same key is used for search, Maps, and Scrapingdog AI when enabled for the account; provider usage may incur credits.

In a second PowerShell window, build the frontend:

```powershell
cd frontend\rankenberry-frontent
npm ci
npm run build
```

From `backend`, start the API and built website:

```powershell
.\venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 5001
```

Open `http://127.0.0.1:5001/`. API docs are at `http://127.0.0.1:5001/docs`. SQLite defaults to a local file; set `DATABASE_URL` to choose a different SQLite file. For frontend development use `npm run dev` in the frontend folder and the proxy settings in `vite.config.js`.

## Product places map

Open **Demand Zones** in the sidebar, or **Explore markets → Find places for a product**. Fill product, city, country code, and optionally a type of place. With a place type, the provider query is `<place type> in <city>`; otherwise it is `<product> in <city>`. Pins are returned listings with usable coordinates, and each listing links to Google Maps. Search is on demand and uses a provider request.

The endpoint `POST /api/product-places` accepts `product`, `location`, optional `place_type`, and a two-letter `country`. It returns the actual query, timestamp, selected listing details, and a demand limitation. An empty set is valid; provider failures are surfaced as errors.

## Test and deploy

From `backend`:

```powershell
.\venv\Scripts\python.exe -m pytest tests\test_marketiq.py -q
```

The root `Dockerfile` builds the frontend and runs the backend in one container. Configure runtime secrets and storage as described in [deploy/HOSTING.md](deploy/HOSTING.md). Run one backend instance with persistent SQLite storage for reliable history and scheduling. **Render free instances can sleep and lose local SQLite data on restart**; they are suitable for a temporary demo, not durable scheduled collection.

## Data and interpretation limits

Search snippets and map listings may be incomplete or unrelated; verify original sources. The visibility score is an application-specific transformation of search rank, not market share. Listings do not establish product demand. AI output and academic context are not verified facts about a business. The app does not fabricate price history when observations are missing. Public shared-password access is a demo gate, not a multi-user security model.
