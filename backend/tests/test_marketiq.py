"""
Comprehensive automated test suite for MarketIQ – Evidence-Based Business Intelligence Platform.
Covers:
- Database schema & persistence
- Multi-industry & multi-location business discovery
- Deduplication (SERP + manual)
- Layer 1 (Basic Analytics + missing data honesty)
- Layer 2 (Statistical Analytics: SMA, growth/decline, outliers, date filtering, no synthetic price history)
- Layer 3 (AI Intelligence: DEMO analyzer + mocked live LLM + invalid JSON error handling)
- Layer 4 (Research Intelligence: OpenAlex abstract reconstruction, mocked API, error handling, no fabrication)
- DEMO MODE & invalid SERP API response handling
- Settings, jobs, schedules, and legacy Rankenberry compatibility
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app as backend_app  # noqa: E402
from services.research_service import reconstruct_openalex_abstract  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_marketiq.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{test_db.as_posix()}")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.delenv("SPACESERP_API_KEY", raising=False)
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with TestClient(backend_app.app) as c:
        yield c


def test_health_and_seeded_reference_data(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["demo_mode"] is True

    industries = client.get("/api/industries").json()
    locations = client.get("/api/locations").json()
    assert len(industries) >= 8
    assert len(locations) >= 10
    assert any(i["slug"] == "restaurants" for i in industries)
    assert any(l["city"] == "Jaipur" for l in locations)


def test_multi_industry_discovery_and_deduplication(client):
    # First discovery run: Restaurants in Jaipur (DEMO MODE)
    r1 = client.post(
        "/api/discover",
        json={"industry": "restaurants", "location": "Jaipur, India", "max_queries": 2},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["is_demo"] is True
    assert d1["new_businesses_created"] >= 4
    assert len(d1["businesses"]) >= 4

    # Re-run exact same discovery: should deduplicate existing businesses instead of duplicating rows
    r2 = client.post(
        "/api/discover",
        json={"industry": "restaurants", "location": "Jaipur, India", "max_queries": 2},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["new_businesses_created"] == 0
    assert d2["deduplicated_matches"] >= len(d1["businesses"])

    # Second industry & custom city: Healthcare in Delhi + Custom industry in Pune
    r3 = client.post(
        "/api/discover",
        json={"industry": "healthcare", "location": "Delhi, India", "max_queries": 1},
    )
    assert r3.status_code == 200
    assert r3.json()["new_businesses_created"] >= 4

    r4 = client.post(
        "/api/discover",
        json={"industry": "Solar Energy", "location": "Pune, India", "max_queries": 1},
    )
    assert r4.status_code == 200
    assert r4.json()["industry"]["name"] == "Solar Energy"


def test_manual_business_creation_and_missing_data_honesty(client):
    # Add a manual business WITHOUT price or review observations
    create_res = client.post(
        "/api/businesses",
        json={
            "name": "Honest Missing Data Cafe",
            "industry": "restaurants",
            "location": "Jaipur, India",
            "website_url": "https://honestcafe.in",
            "services": ["Coffee", "Brunch"],
        },
    )
    assert create_res.status_code == 201
    biz = create_res.json()["business"]
    assert create_res.json()["deduplicated"] is False
    assert biz["is_manual"] is True
    assert biz["is_demo"] is False

    # Layer 1 must NOT invent prices, ratings, or rankings
    l1 = client.get(f"/api/businesses/{biz['id']}/basic-analytics")
    assert l1.status_code == 200
    body = l1.json()
    assert body["metrics"]["average_price"] is None
    assert body["metrics"]["latest_rating"] is None
    assert body["metrics"]["best_rank"] is None
    assert len(body["data_gaps"]) == 3

    # Duplicate manual add with same domain deduplicates cleanly
    dup_res = client.post(
        "/api/businesses",
        json={
            "name": "Honest Missing Data Cafe Pvt Ltd",
            "industry": "restaurants",
            "location": "Jaipur, India",
            "website_url": "https://www.honestcafe.in/menu",
        },
    )
    assert dup_res.status_code == 201
    assert dup_res.json()["deduplicated"] is True
    assert dup_res.json()["business"]["id"] == biz["id"]


def test_layer1_calculations_and_layer2_statistics(client):
    disc = client.post(
        "/api/discover",
        json={"industry": "hotels", "location": "Mumbai, India", "max_queries": 2, "seed_demo_history": True},
    )
    assert disc.status_code == 200
    businesses = disc.json()["businesses"]
    # Pick a business with observed prices
    priced_biz = next(b for b in businesses if b["average_price"] is not None)

    l1 = client.get(f"/api/businesses/{priced_biz['id']}/basic-analytics").json()
    m = l1["metrics"]
    assert m["average_price"] is not None
    assert m["market_average_price"] is not None
    expected_diff = round(m["average_price"] - m["market_average_price"], 2)
    assert m["price_difference_vs_market"] == pytest.approx(expected_diff, abs=0.02)
    assert len(l1["competitor_comparison"]) >= 1

    # Layer 2 statistical analytics
    l2 = client.get(f"/api/businesses/{priced_biz['id']}/statistical-analytics").json()
    assert l2["snapshot_count"] >= 10
    assert l2["summary"]["visibility_growth_pct"] is not None
    assert any(pt["rank_sma3"] is not None for pt in l2["series"])
    assert l2["price_history"]["available"] is True

    # Date filter returning empty window behaves cleanly
    l2_empty = client.get(
        f"/api/businesses/{priced_biz['id']}/statistical-analytics",
        params={"start_date": "1999-01-01", "end_date": "1999-12-31"},
    ).json()
    assert l2_empty["snapshot_count"] == 0
    assert l2_empty["price_history"]["available"] is False


def test_layer2_never_fabricates_price_history(client):
    res = client.post(
        "/api/businesses",
        json={
            "name": "Single Price Biz",
            "industry": "retail",
            "location": "Jaipur, India",
            "initial_price_amount": 1500.0,
            "initial_price_currency": "INR",
        },
    )
    bid = res.json()["business"]["id"]
    l2 = client.get(f"/api/businesses/{bid}/statistical-analytics").json()
    assert l2["price_history"]["available"] is False
    assert l2["price_history"]["reliable_observations_count"] == 1
    assert "does not generate synthetic price history" in l2["price_history"]["note"]


def test_layer3_ai_demo_and_error_handling(client, monkeypatch):
    disc = client.post(
        "/api/discover",
        json={"industry": "education", "location": "Bengaluru, India", "max_queries": 1},
    )
    bid = disc.json()["businesses"][0]["id"]

    # Demo AI analysis
    ai_res = client.post(f"/api/businesses/{bid}/ai-intelligence", json={"focus_question": "Pricing power"})
    assert ai_res.status_code == 200
    ai_data = ai_res.json()
    assert ai_data["is_demo"] is True
    assert ai_data["provider"] == "demo_rule_engine"
    assert len(ai_data["verified_facts"]) >= 1
    assert len(ai_data["statistical_findings"]) >= 1
    assert len(ai_data["ai_interpretations"]) >= 1
    assert len(ai_data["uncertain_predictions"]) >= 1
    assert len(ai_data["recommendations"]) >= 1

    # Persisted in GET
    hist = client.get(f"/api/businesses/{bid}/ai-intelligence").json()
    assert len(hist["analyses"]) == 1

    # Invalid external LLM response returns clean 502 error
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-invalid")
    with patch("services.ai_intelligence._call_external_llm", new=AsyncMock(side_effect=backend_app.HTTPException(status_code=502, detail="Bad LLM JSON") if False else __import__("services.ai_intelligence", fromlist=["AIProviderError"]).AIProviderError("Invalid LLM JSON"))):
        bad_ai = client.post(f"/api/businesses/{bid}/ai-intelligence", json={})
        assert bad_ai.status_code == 502


def test_layer4_research_openalex_reconstruction_and_error_handling(client):
    abstract = reconstruct_openalex_abstract({"Local": [0], "search": [1], "improves": [2], "visibility.": [3]})
    assert abstract == "Local search improves visibility."

    disc = client.post(
        "/api/discover",
        json={"industry": "healthcare", "location": "Jaipur, India", "max_queries": 1},
    )
    bid = disc.json()["businesses"][0]["id"]

    mock_papers = [
        {
            "external_id": "https://openalex.org/W12345",
            "source_api": "openalex",
            "title": "Online Customer Reviews and Local Clinic Discovery",
            "authors": ["A. Sharma", "B. Patel"],
            "publication_year": 2024,
            "venue": "Journal of Healthcare Marketing",
            "doi": "https://doi.org/10.1000/test123",
            "url": "https://doi.org/10.1000/test123",
            "abstract": "Online customer ratings significantly influence patient clinic selection and search visibility.",
            "citation_count": 18,
            "concepts": ["Healthcare", "Reviews"],
        }
    ]
    with patch("services.research_service._search_openalex", new=AsyncMock(return_value=mock_papers)):
        res = client.post(f"/api/businesses/{bid}/research-intelligence", json={"max_papers": 3})
        assert res.status_code == 200
        body = res.json()
        assert body["papers_found"] == 1
        finding = body["findings"][0]
        assert finding["title"] == "Online Customer Reviews and Local Clinic Discovery"
        assert finding["support_level"] != "proves_local_trend"
        assert "does not prove a local market trend" in finding["marketiq_comparison"]

    # Simulated research API failure returns 502 and never fabricates papers
    from services.research_service import ResearchProviderError

    with patch("services.research_service._search_openalex", new=AsyncMock(side_effect=ResearchProviderError("OpenAlex timeout"))):
        err_res = client.post(f"/api/businesses/{bid}/research-intelligence", json={})
        assert err_res.status_code == 502


def test_invalid_live_serp_api_response_logs_failed_job(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("SERP_PROVIDER", "spaceserp")
    monkeypatch.setenv("SPACESERP_API_KEY", "bad-key")

    from services.serp_provider import SerpProviderError

    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(side_effect=SerpProviderError("Invalid JSON from SpaceSERP"))):
        res = client.post(
            "/api/discover",
            json={"industry": "restaurants", "location": "Jaipur, India", "max_queries": 1},
        )
        assert res.status_code == 502

    jobs = client.get("/api/jobs", params={"status": "failed"}).json()
    assert len(jobs) >= 1
    assert "Invalid JSON from SpaceSERP" in jobs[0]["error_message"]


def test_settings_schedules_and_legacy_rankenberry_compatibility(client):
    settings_res = client.get("/api/settings")
    assert settings_res.status_code == 200
    assert "serp" in settings_res.json()

    sched = client.post(
        "/api/marketiq-schedules",
        json={"industry": "retail", "location": "Delhi, India", "frequency": "weekly"},
    )
    assert sched.status_code == 201
    sid = sched.json()["id"]
    assert client.delete(f"/api/marketiq-schedules/{sid}").status_code == 200

    # Legacy Rankenberry route check
    proj = client.post(
        "/api/projects",
        json={"name": "Legacy Test", "domain": "example.com", "conversion_rate": 2.0, "conversion_value": 100.0},
    )
    assert proj.status_code == 200
    pid = proj.json()["id"]
    assert client.get("/api/projects").status_code == 200
    assert client.delete(f"/api/projects/{pid}").status_code == 200
