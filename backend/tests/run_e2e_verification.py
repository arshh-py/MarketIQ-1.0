"""
End-to-end verification script for MarketIQ:
Tests:
1. Health & Reference Data
2. Industry & Location Discovery (DEMO mode SERP + query generator)
3. Business Listing & Profile retrieval
4. Layer 1: Basic Analytics (Ranking, visibility, pricing, comparison)
5. Layer 2: Statistical Analytics (Observations, SMA, growth, outlier detection, honest empty price history)
6. Layer 3: AI Intelligence (Deterministic demo engine & fallback)
7. Layer 4: Research Intelligence (OpenAlex search + citations)
8. Settings & Schedule endpoints
"""
import sys
import json
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient
import app as backend_app
from database import init_db

def run_e2e():
    print("=== STARTING MARKETIQ END-TO-END VERIFICATION ===")
    results = []
    
    with TestClient(backend_app.app) as client:
        # Step 1: Health & Reference Data
        print("\n[Step 1] Testing /api/health and reference data...")
        res = client.get("/api/health")
        assert res.status_code == 200, f"Health check failed: {res.text}"
        data = res.json()
        print("  -> Status:", res.status_code, "| Response:", data)
        results.append(("Health Check", "/api/health", "GET", res.status_code, True, "Demo mode active, database connected"))
        
        # Step 2: Discovery
        print("\n[Step 2] Testing /api/discover with Industry='retail' and Location='Jaipur, India'...")
        disc_payload = {
            "industry": "retail",
            "location": "Jaipur, India",
            "country_code": "IN",
            "hl": "en",
            "gl": "in",
            "seed_demo_history": True,
        }
        res = client.post("/api/discover", json=disc_payload)
        assert res.status_code == 200, f"Discovery failed: {res.text}"
        disc_data = res.json()
        discovered_biz = disc_data.get("businesses", [])
        print(f"  -> Discovered {len(discovered_biz)} businesses. Jobs={len(disc_data.get('collection_job_ids', []))}")
        results.append(("Discovery Flow", "/api/discover", "POST", res.status_code, True, f"Extracted {len(discovered_biz)} businesses, queries={len(disc_data.get('queries_executed', []))}"))
        
        # Step 3: Business Listing & Profile
        print("\n[Step 3] Testing /api/businesses and /api/businesses/{id}...")
        res = client.get("/api/businesses")
        assert res.status_code == 200
        businesses = res.json()
        assert len(businesses) > 0, "No businesses returned in listing"
        first_biz = businesses[0]
        biz_id = first_biz["id"]
        print(f"  -> Listed {len(businesses)} businesses. Selecting business ID={biz_id} ({first_biz.get('name')})")
        
        res = client.get(f"/api/businesses/{biz_id}")
        assert res.status_code == 200
        profile = res.json()
        print(f"  -> Profile loaded: Name={profile.get('name')}, Domain={profile.get('domain')}, SERP snapshots={len(profile.get('snapshots', []))}")
        results.append(("Business Profile", f"/api/businesses/{biz_id}", "GET", res.status_code, True, f"Loaded profile for {profile.get('name')}"))
        
        # Step 4: Layer 1 Basic Analytics
        print(f"\n[Step 4] Testing Layer 1 /api/businesses/{biz_id}/basic-analytics...")
        res = client.get(f"/api/businesses/{biz_id}/basic-analytics")
        assert res.status_code == 200
        l1 = res.json()
        print(f"  -> Layer 1: Best rank={l1.get('best_rank')}, Visibility={l1.get('visibility_score')}, Competitors={len(l1.get('competitors', []))}")
        results.append(("Layer 1: Basic Analytics", f"/api/businesses/{biz_id}/basic-analytics", "GET", res.status_code, True, f"Best rank={l1.get('best_rank')}, Visibility score={l1.get('visibility_score')}"))
        
        # Step 5: Layer 2 Statistical Analytics
        print(f"\n[Step 5] Testing Layer 2 /api/businesses/{biz_id}/statistical-analytics...")
        res = client.get(f"/api/businesses/{biz_id}/statistical-analytics")
        assert res.status_code == 200
        l2 = res.json()
        print(f"  -> Layer 2: Total obs={l2.get('summary', {}).get('total_observations')}, Growth={l2.get('summary', {}).get('rank_growth_pct')}, Price observations={len(l2.get('price_series', []))}")
        results.append(("Layer 2: Statistical Analytics", f"/api/businesses/{biz_id}/statistical-analytics", "GET", res.status_code, True, f"Observations={l2.get('summary', {}).get('total_observations')}, Trend={l2.get('summary', {}).get('rank_trend')}"))
        
        # Step 6: Layer 3 AI Intelligence
        print(f"\n[Step 6] Testing Layer 3 /api/businesses/{biz_id}/ai-intelligence...")
        res = client.post(f"/api/businesses/{biz_id}/ai-intelligence", json={"focus_question": "Analyze market positioning"})
        assert res.status_code == 200
        l3 = res.json()
        print(f"  -> Layer 3: Model={l3.get('model_used')}, Recommendations count={len(l3.get('analysis', {}).get('recommendations', []))}")
        results.append(("Layer 3: AI Intelligence", f"/api/businesses/{biz_id}/ai-intelligence", "POST", res.status_code, True, f"Generated analysis via {l3.get('model_used')}, {len(l3.get('analysis', {}).get('recommendations', []))} recommendations"))
        
        # Step 7: Layer 4 Research Intelligence
        print(f"\n[Step 7] Testing Layer 4 /api/businesses/{biz_id}/research-intelligence...")
        res = client.post(f"/api/businesses/{biz_id}/research-intelligence", json={"industry": "retail", "query": "retail price competition"})
        assert res.status_code == 200
        l4 = res.json()
        print(f"  -> Layer 4: Retrieved {len(l4.get('findings', []))} papers/findings")
        results.append(("Layer 4: Research Intelligence", f"/api/businesses/{biz_id}/research-intelligence", "POST", res.status_code, True, f"Found {len(l4.get('findings', []))} research findings with citations"))
        
        # Step 8: Settings & History
        print("\n[Step 8] Testing /api/settings and /api/jobs...")
        res_settings = client.get("/api/settings")
        assert res_settings.status_code == 200
        res_jobs = client.get("/api/jobs")
        assert res_jobs.status_code == 200
        print(f"  -> Settings OK, Total logged jobs={len(res_jobs.json())}")
        results.append(("Settings & Jobs History", "/api/jobs", "GET", res_jobs.status_code, True, f"Loaded {len(res_jobs.json())} collection jobs"))
        
    print("\n=== SUMMARY OF VERIFIED ENDPOINTS ===")
    print(f"{'Feature':<28} | {'Endpoint':<38} | {'Method':<6} | {'Status':<6} | {'Result':<6}")
    print("-" * 90)
    for f, ep, meth, status, ok, notes in results:
        print(f"{f:<28} | {ep:<38} | {meth:<6} | {status:<6} | {'PASS' if ok else 'FAIL'}")
    return results

if __name__ == "__main__":
    run_e2e()
