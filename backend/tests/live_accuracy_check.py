"""Run a small, isolated live SERP audit; each case consumes provider credits."""
import json
import os
import sys
import uuid
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
os.environ["DATABASE_URL"] = f"sqlite:///{(root / ('accuracy-audit-' + uuid.uuid4().hex + '.db')).as_posix()}"
os.environ["DEMO_MODE"] = "false"
os.environ["SERP_PROVIDER"] = "scrapingdog"

from fastapi.testclient import TestClient
from app import app

cases = [
    ("Solar Energy", "Jaipur, India", ""),
    ("Solar Energy", "Delhi, India", "Waaree"),
    ("Restaurants & Dining", "Jaipur, India", ""),
    ("Healthcare & Clinics", "Mumbai, India", ""),
    ("Education & Coaching", "Delhi, India", ""),
    ("Hotels & Hospitality", "Jaipur, India", ""),
    ("Real Estate", "Pune, India", ""),
    ("Retail & E-Commerce", "Bengaluru, India", ""),
    ("Automobile", "Delhi, India", ""),
    ("Pet Grooming", "Mumbai, India", ""),
]

with TestClient(app) as client:
    for index, (industry, location, keyword) in enumerate(cases, 1):
        try:
            response = client.post("/api/discover", json={"industry": industry, "location": location,
                "search_terms": keyword or None, "max_queries": 1, "seed_demo_history": False})
            data = response.json()
            print(json.dumps({"case": index, "industry": industry, "location": location,
                "keyword": keyword, "status": response.status_code, "query": data.get("queries_executed"),
                "errors": data.get("errors", data.get("detail")), "results": [
                    {"name": b.get("name"), "domain": b.get("domain"), "category": b.get("category"),
                     "description": (b.get("description") or "")[:150]} for b in data.get("businesses", [])
                ]}, ensure_ascii=True), flush=True)
        except Exception as exc:
            print(json.dumps({"case": index, "error": type(exc).__name__}), flush=True)
