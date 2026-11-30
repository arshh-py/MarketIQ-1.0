# MarketIQ Roadmap & Implementation Status

## Fully Implemented & Tested
- [x] Multi-industry and multi-location SERP business discovery engine
- [x] Automated search query generation & expansion
- [x] Intelligent entity deduplication across domains and fuzzy business names
- [x] Pluggable SERP providers (SpaceSERP, Serper.dev, SerpApi, and Demo Simulator)
- [x] SQLite database schema with indexes and WAL mode
- [x] Layer 1: Basic Business Analytics (Rank, visibility index 0-100, observed prices, reviews, competitor comparison)
- [x] Missing data transparency (No fabrication of unobserved prices or ratings)
- [x] Layer 2: Statistical Analytics (SMA moving averages, growth %, Z-score/IQR outlier detection, reliable price history)
- [x] Layer 3: AI Intelligence (Verified facts, statistical findings, AI interpretations, predictions, demo deterministic engine)
- [x] Layer 4: Research Intelligence (OpenAlex & Semantic Scholar empirical paper search, abstract reconstruction, citations)
- [x] Persistent background collection scheduling via APScheduler
- [x] Audit trail and failed collection job recovery / error logging
- [x] Unified single-process production serving (FastAPI serving pre-built Vue static bundle)
- [x] Backwards compatibility with original Rankenberry SEO Rank Tracker routes and tables
- [x] Raspberry Pi Zero 2 W deployment configuration, service unit, and resource constraints guide

## Current Limitations & Future Enhancements
- [ ] Export functionality for full analytical reports (PDF / CSV)
- [ ] Automated headless browser rendering for deeper on-page pricing scraping (optional sidecar for x86_64 servers)
- [ ] Multi-user team role-based access control (RBAC)
- [ ] Additional scholarly graph connectors (CrossRef, PubMed, arXiv)
- [ ] Webhook notifications (Slack / Discord / Email) for sudden rank or competitor shifts
