# MarketIQ — Technical Round Guide

## 60-second explanation

MarketIQ collects public search observations for a chosen market, stores timestamped evidence in SQLite, and presents basic analytics, historical statistics, AI interpretations, and academic context. A separate map search uses Scrapingdog's Google Maps Search API to plot returned listings for a product or target place type. The map helps identify leads for follow-up; it does not measure or prove their demand. A Raspberry Pi is a possible future host, not a connected device in the current deployment.

## Suggested live demo

1. Open **Explore markets**, enter an industry and location, optionally a brand, and run discovery.
2. Open a candidate profile and show its source, Layer 1 observations, and Layer 2's query-specific history. Explain why a new search may have insufficient historical data.
3. Open Layer 3 and explain that AI interpretations require source verification. Open Layer 4 and distinguish the paper's context from local evidence.
4. In **Find places for a product**, enter a product, city, and a target place type such as `hotels`. Run the map search and open a source listing. The pins show listed places in that category, not confirmed buyers.
5. Show Collection History and explain that scheduled searches require an online backend and durable storage.

## Architecture

```text
Vue / Pinia UI
  ├─ discovery → FastAPI → configured search provider → SQLite snapshots
  ├─ analytics → FastAPI → stored observations / statistical calculations
  ├─ AI → configured external provider → interpretation + references
  ├─ research → OpenAlex or Semantic Scholar → Crossref fallback
  └─ product places → Scrapingdog Google Maps Search → filtered listing data
                         └─ Leaflet map + OpenStreetMap tiles
```

The Maps key is read from the backend environment and provider links containing credentials are not forwarded. Each map result is normalized to a name, coordinates, category, address, optional rating, and a Google Maps search link. Invalid coordinates are omitted. When a category is supplied, the Maps search targets that category and city; product fit must be verified separately.

## Questions judges may ask

**How do you know a location needs the product?** Maps search alone does not establish need. The UI labels pins as potential leads and requires direct validation or another evidence source.

**Is visibility market share?** No. It is an internal score derived from a returned rank for a particular query. It is useful for comparing recorded search observations, not sales or market share.

**Where do graphs come from?** Timestamped search snapshots stored in SQLite. Trend calculations default to a single query to avoid mixing unrelated search terms. A new profile may not have enough history for a trend.

**Is AI output verified?** No. The report distinguishes observations and interpretations and may provide references; users should verify claims and numerical values against original sources.

**What happens if a research provider is rate-limited?** The backend attempts Crossref as a fallback and identifies the provider used. All sources can still be unavailable, and errors are shown rather than fabricated results.

**Where is the Pi?** The current deployment is cloud hosted. The Pi section illustrates a future edge setup; scheduling, storage, connectivity and restart recovery on physical Pi hardware have not been validated.

**Will the free hosted demo collect every five hours?** Not reliably: the host can sleep, and ephemeral SQLite can disappear on restart. A persistent disk and continuously running single instance are needed for durable history and scheduling.

**How is the app tested?** Backend regression tests cover discovery, analytics, provider errors, research fallback, map normalization, and credential redaction. Production build checks the frontend. Live provider results and availability can change and are verified separately.
