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
import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import httpx
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app as backend_app  # noqa: E402
from services.research_service import reconstruct_openalex_abstract  # noqa: E402
from services.ai_intelligence import _scrapingdog_assistant_text, _call_external_llm, AIProviderError  # noqa: E402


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


def test_public_demo_gate_fails_closed_and_accepts_correct_password(client, monkeypatch):
    monkeypatch.setenv("MARKETIQ_REQUIRE_AUTH", "true")
    monkeypatch.delenv("MARKETIQ_ACCESS_PASSWORD", raising=False)
    assert client.get("/api/health").status_code == 503
    monkeypatch.setenv("MARKETIQ_ACCESS_PASSWORD", "test-secret")
    assert client.get("/api/health").status_code == 401
    assert client.get("/api/health", auth=("marketiq", "wrong")).status_code == 401
    assert client.get("/api/health", auth=("marketiq", "test-secret")).status_code == 200


def test_product_places_maps_valid_coordinates_and_never_exposes_provider_secrets(client, monkeypatch):
    monkeypatch.setenv("SCRAPINGDOG_API_KEY", "private-test-key")
    payload = {"search_results": [
        {"title": "Example Hotel", "address": "Jaipur", "type": "Hotel", "gps_coordinates": {"latitude": 26.9, "longitude": 75.8}, "place_id": "example-id", "photos_link": "https://provider.example/?api_key=private-test-key"},
        {"title": "Example Hotel", "address": "Jaipur", "gps_coordinates": {"latitude": 26.9, "longitude": 75.8}, "place_id": "example-id"},
        {"title": "Missing Coordinates", "gps_coordinates": {}},
        {"title": "Invalid Coordinates", "gps_coordinates": {"latitude": 91, "longitude": 75}},
    ]}
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=httpx.Response(200, json=payload))) as fetch:
        response = client.post("/api/product-places", json={"product": "solar panels", "location": "Jaipur", "place_type": "hotels", "country": "IN"})
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "hotels in Jaipur"
    assert len(data["places"]) == 1
    assert data["places"][0]["latitude"] == 26.9
    assert "google.com/maps/search/" in data["places"][0]["maps_url"]
    assert "private-test-key" not in response.text
    assert "demand" in data["note"].lower()
    assert fetch.await_args.kwargs["params"]["query"] == "hotels in Jaipur"


def test_product_places_reports_provider_errors_without_key(client, monkeypatch):
    monkeypatch.setenv("SCRAPINGDOG_API_KEY", "private-test-key")
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=httpx.Response(429))):
        response = client.post("/api/product-places", json={"product": "solar", "location": "Jaipur"})
    assert response.status_code == 502
    assert "429" in response.json()["detail"]
    assert "private-test-key" not in response.text


def test_scrapingdog_ai_extracts_assistant_response():
    payload = {"conversation": [{"role": "user", "content": "question"},
                                {"role": "assistant", "content": [{"type": "paragraph", "text": "Result"}, {"type": "numbered_list", "items": ["One", "Two"]}]}]}
    assert _scrapingdog_assistant_text(payload) == "Result\nOne\nTwo"
    with pytest.raises(AIProviderError):
        _scrapingdog_assistant_text({"conversation": [{"role": "user", "content": "only prompt"}]})


def test_scrapingdog_ai_uses_evidence_and_rejects_empty_answer(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "scrapingdog")
    monkeypatch.setenv("SCRAPINGDOG_API_KEY", "test-key")
    ctx = {"serp_rankings": [{"title": "Example evidence"}], "prices": [], "reviews": [], "competitor_comparison": [], "outliers": []}
    response = httpx.Response(200, json={"text_blocks": [{"snippet": "Evidence based"}], "references": [{"title": "Source", "link": "https://example.com"}]})
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=response)) as request:
        result = asyncio.run(_call_external_llm(ctx))
    assert result["parsed"]["ai_interpretations"][0]["interpretation"] == "Evidence based"
    assert result["parsed"]["ai_interpretations"][0]["sources"][0]["url"] == "https://example.com"
    assert "Example evidence" in request.await_args.kwargs["json"]["query"]
    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=httpx.Response(200, json={"text_blocks": []}))):
        with pytest.raises(AIProviderError, match="no answer"):
            asyncio.run(_call_external_llm(ctx))


def test_solar_discovery_excludes_list_pages_and_old_installers(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Example Solar | Solar Panel Manufacturer", "link": "https://examplesolar.com/", "description": "Example Solar manufactures solar panels", "position": 1},
        {"title": "Top 10 Solar Panel Manufacturers", "link": "https://directory.example/list", "description": "Solar manufacturers", "position": 2},
        {"title": "Local Solar Installer", "link": "https://installer.example/", "description": "Solar panel installation", "position": 3},
    ]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        result = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "max_queries": 1})
    assert result.status_code == 200
    assert [b["domain"] for b in result.json()["businesses"]] == ["examplesolar.com"]
    assert "manufactur" in result.json()["queries_executed"][0]


def test_solar_custom_keyword_filters_unrelated_manufacturers(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Example Solar | TOPCon Solar Panel Manufacturer", "link": "https://examplesolar.com/", "description": "Example Solar manufactures TOPCon solar panels", "position": 1},
        {"title": "Other Solar | Solar Panel Manufacturer", "link": "https://othersolar.com/", "description": "Other Solar manufactures solar panels", "position": 2},
    ]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        result = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "search_terms": "TOPCon", "max_queries": 1})
    assert result.status_code == 200
    assert [b["domain"] for b in result.json()["businesses"]] == ["examplesolar.com"]
    assert "TOPCon" in result.json()["queries_executed"][0]


def test_brand_search_excludes_reseller_mentions(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Waaree Solar Panel Manufacturer", "link": "https://waaree.example/", "description": "Waaree manufactures solar panels", "position": 1},
        {"title": "Waaree Solar Panel Manufacturer and Products", "link": "https://reseller.example/", "description": "Waaree solar panel manufacturer products sold here", "position": 2},
    ]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        result = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "search_terms": "Waaree", "max_queries": 1})
    assert result.status_code == 200
    assert [b["domain"] for b in result.json()["businesses"]] == ["waaree.example"]


def test_brand_search_accepts_official_site_without_brand_in_page_title(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Solar panels for your home", "link": "https://acme-solar.example/products", "description": "Solar panels by Acme", "position": 1},
        {"title": "Acme solar products", "link": "https://reseller.example", "description": "Acme solar panels sold here", "position": 2},
    ]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        result = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "search_terms": "Acme", "max_queries": 1})
    assert result.status_code == 200
    assert [b["domain"] for b in result.json()["businesses"]] == ["acme-solar.example"]
    assert result.json()["queries_executed"] == ["Acme solar official website"]


def test_specific_general_search_keeps_organic_when_local_pack_is_unrelated(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False,
               "local_results": [{"title": "Other Cafe", "business_name": "Other Cafe", "result_type": "local"}],
               "organic_results": [{"title": "Acme Cafe", "link": "https://acmecafe.example", "description": "Acme Cafe", "position": 1}]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        result = client.post("/api/discover", json={"industry": "restaurants", "location": "Jaipur", "search_terms": "Acme", "max_queries": 1})
    assert result.status_code == 200
    assert [b["name"] for b in result.json()["businesses"]] == ["Acme Cafe"]


def test_local_search_keeps_places_and_excludes_directories(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False,
               "local_results": [{"business_name": "Example Cafe", "title": "Example Cafe", "address": "Jaipur", "rating": 4.5, "reviews_count": 100, "result_type": "local"}],
               "organic_results": [{"title": "Best Restaurants in Jaipur - Directory", "link": "https://zomato.com/", "position": 1}]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        response = client.post("/api/discover", json={"industry": "restaurants", "location": "Jaipur", "max_queries": 1})
    assert response.status_code == 200
    brands = response.json()["businesses"]
    assert [b["name"] for b in brands] == ["Example Cafe"]
    assert brands[0]["latest_rank"] is None
    assert brands[0]["latest_visibility"] is None
    assert brands[0]["latest_rating"] == 4.5
    basic = client.get(f"/api/businesses/{brands[0]['id']}/basic-analytics").json()
    assert basic["metrics"]["top_10_rate_pct"] is None


def test_repeated_discovery_records_brand_missing_from_results(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    found = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Example Solar | Solar Panel Manufacturer", "link": "https://examplesolar.com/", "description": "Example Solar manufactures solar panels", "position": 1},
    ]}
    missing = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Another Solar Manufacturer", "link": "https://another.example/", "description": "Another solar manufacturer", "position": 1},
    ]}
    request = {"industry": "Solar Energy", "location": "Jaipur", "max_queries": 1}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(side_effect=[found, missing])):
        first = client.post("/api/discover", json=request).json()
        second = client.post("/api/discover", json=request).json()
    brand_id = first["businesses"][0]["id"]
    assert brand_id not in [b["id"] for b in second["businesses"]]
    basic = client.get(f"/api/businesses/{brand_id}/basic-analytics").json()
    assert basic["serp_rankings"][0]["rank_position"] is None
    assert basic["serp_rankings"][0]["visibility_score"] == 0


def test_brand_snapshot_refresh_reuses_tracked_query(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    found = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": "Example Solar | Solar Panel Manufacturer", "link": "https://examplesolar.com/", "description": "Example Solar manufactures solar panels", "position": 2},
    ]}
    fetch = AsyncMock(return_value=found)
    with patch("services.discovery_service.execute_serp_search", new=fetch):
        first = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "max_queries": 1}).json()
        brand_id = first["businesses"][0]["id"]
        refreshed = client.post(f"/api/businesses/{brand_id}/collect-snapshot", json={})
    assert refreshed.status_code == 200
    assert refreshed.json()["query"] == first["queries_executed"][0]
    assert refreshed.json()["rank_position"] == 2
    assert fetch.await_args.kwargs["query"] == first["queries_executed"][0]


def test_five_hour_schedule_records_success_and_retries_failures(client):
    from database import get_db_connection
    from services.scheduler_service import run_scheduled_marketiq_job
    created = client.post("/api/marketiq-schedules", json={
        "industry": "Solar Energy", "location": "Jaipur", "frequency": "five_hours"
    })
    assert created.status_code == 201
    job_id = created.json()["id"]
    with patch("services.scheduler_service.discover_businesses", new=AsyncMock(return_value={"errors": []})), patch("services.scheduler_service.scheduler.add_job") as next_job:
        asyncio.run(run_scheduled_marketiq_job(job_id))
        assert next_job.called
    with get_db_connection() as conn:
        success = conn.execute("SELECT last_run, next_run FROM scheduled_marketiq_jobs WHERE id = ?", (job_id,)).fetchone()
    assert success["last_run"]
    with patch("services.scheduler_service.discover_businesses", new=AsyncMock(return_value={"errors": ["provider unavailable"]})), patch("services.scheduler_service.scheduler.add_job") as next_job:
        asyncio.run(run_scheduled_marketiq_job(job_id))
        assert next_job.called
    with get_db_connection() as conn:
        failure = conn.execute("SELECT last_run FROM scheduled_marketiq_jobs WHERE id = ?", (job_id,)).fetchone()
    assert failure["last_run"] == success["last_run"]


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

    # An unconfigured AI provider must not fabricate an analysis.
    ai_res = client.post(f"/api/businesses/{bid}/ai-intelligence", json={"focus_question": "Pricing power"})
    assert ai_res.status_code == 502
    assert "unavailable" in ai_res.json()["detail"].lower()

    # Persisted in GET
    hist = client.get(f"/api/businesses/{bid}/ai-intelligence").json()
    assert len(hist["analyses"]) == 0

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

    with patch("services.research_service._search_openalex", new=AsyncMock(side_effect=ResearchProviderError("OpenAlex timeout"))), patch("services.research_service._search_crossref", new=AsyncMock(side_effect=ResearchProviderError("Crossref unavailable"))):
        err_res = client.post(f"/api/businesses/{bid}/research-intelligence", json={})
        assert err_res.status_code == 502

    fallback_paper = {**mock_papers[0], "external_id": "10.1000/fallback", "source_api": "crossref"}
    with patch("services.research_service._search_openalex", new=AsyncMock(side_effect=ResearchProviderError("OpenAlex HTTP 429"))), patch("services.research_service._search_crossref", new=AsyncMock(return_value=[fallback_paper])):
        response = client.post(f"/api/businesses/{bid}/research-intelligence", json={})
    assert response.status_code == 200
    assert response.json()["provider"] == "crossref"
    assert response.json()["findings"][0]["source_api"] == "crossref"
    assert "Crossref" in response.json()["warning"]

    with patch("services.research_service._search_openalex", new=AsyncMock(return_value=[])):
        empty = client.post(f"/api/businesses/{bid}/research-intelligence", json={}).json()
    assert empty["papers_found"] == 0
    assert len(empty["findings"]) == 1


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


def test_partial_discovery_failure_preserves_successful_empty_search(client, monkeypatch):
    from services.serp_provider import SerpProviderError
    monkeypatch.setenv("DEMO_MODE", "false")
    empty = {"provider": "scrapingdog", "is_demo": False, "organic_results": []}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(side_effect=[SerpProviderError("provider temporarily unavailable"), empty])):
        response = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "max_queries": 2})
    assert response.status_code == 200
    assert response.json()["businesses"] == []
    assert len(response.json()["collection_job_ids"]) == 1
    assert "provider temporarily unavailable" in response.json()["errors"][0]


def test_discovery_returns_all_matches_even_above_listing_limit(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    payload = {"provider": "scrapingdog", "is_demo": False, "organic_results": [
        {"title": f"Solar Brand {i} Manufacturer", "link": f"https://solarbrand{i}.example", "description": "Solar panel manufacturer", "position": i + 1}
        for i in range(101)
    ]}
    with patch("services.discovery_service.execute_serp_search", new=AsyncMock(return_value=payload)):
        response = client.post("/api/discover", json={"industry": "Solar Energy", "location": "Jaipur", "max_queries": 1})
    assert response.status_code == 200
    assert len(response.json()["businesses"]) == 101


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
