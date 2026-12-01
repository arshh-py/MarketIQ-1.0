"""
SERP provider abstraction for MarketIQ.
Supports:
- SpaceSERP (existing Rankenberry integration)
- Serper.dev
- SerpApi
- Clearly labelled DEMO MODE deterministic multi-industry SERP simulator
"""

from __future__ import annotations

import hashlib
import logging
import re
from urllib.parse import urlparse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from config import settings

logger = logging.getLogger(__name__)
# HTTPX's INFO request logs include query parameters, including API keys.
logging.getLogger("httpx").setLevel(logging.WARNING)


class SerpProviderError(Exception):
    """Raised when a configured live SERP API fails or returns invalid data."""


_DEMO_TEMPLATES: Dict[str, List[Dict[str, Any]]] = {
    "restaurants": [
        {
            "brand": "{city} Heritage Spice Kitchen",
            "slug": "heritagespice",
            "category": "Fine Dining & Regional Cuisine",
            "services": ["Dine-In", "Private Dining", "Catering", "Online Table Booking"],
            "products": ["Tasting Menu", "Signature Thali", "Chef Specials"],
            "price_text": "Average meal for two ₹1,450",
            "price_amount": 1450.0,
            "item_name": "Meal for two",
            "rating": 4.6,
            "reviews_count": 1240,
        },
        {
            "brand": "Saffron Courtyard Bistro {city}",
            "slug": "saffroncourtyard",
            "category": "Contemporary Bistro",
            "services": ["Rooftop Seating", "Takeaway", "Weekend Brunch"],
            "products": ["Artisan Bowls", "Craft Mocktails", "Wood-Fired Platters"],
            "price_text": "Combos starting at ₹890",
            "price_amount": 890.0,
            "item_name": "Signature lunch combo",
            "rating": 4.4,
            "reviews_count": 785,
        },
        {
            "brand": "Urban Tandoor & Grill {city}",
            "slug": "urbantandoorgrill",
            "category": "Casual Family Dining",
            "services": ["Family Dining", "Home Delivery", "Party Platters"],
            "products": ["Tandoor Platter", "Curries", "Biryani Bowls"],
            "price_text": "Family platter ₹1,150",
            "price_amount": 1150.0,
            "item_name": "Family dinner platter",
            "rating": 4.2,
            "reviews_count": 530,
        },
        {
            "brand": "Noor Mahal Terrace Cafe",
            "slug": "noormahalcafe",
            "category": "Specialty Cafe & Bakery",
            "services": ["Coffee Bar", "All-Day Breakfast", "Co-working Seating"],
            "products": ["Single-Origin Espresso", "Sourdough Sandwiches", "Pastries"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": 4.7,
            "reviews_count": 412,
        },
        {
            "brand": "{city} Spice Route Kitchen",
            "slug": "spiceroutekitchen",
            "category": "Modern Regional Restaurant",
            "services": ["Delivery", "Corporate Lunches", "Chef Tasting"],
            "products": ["Executive Lunch Box", "Regional Buffet"],
            "price_text": "Buffet ₹1,650 per person",
            "price_amount": 1650.0,
            "item_name": "Dinner buffet",
            "rating": None,
            "reviews_count": None,
        },
    ],
    "hotels": [
        {
            "brand": "{city} Haveli Grand Suites",
            "slug": "haveligrandsuites",
            "category": "Boutique Heritage Hotel",
            "services": ["Luxury Stays", "Airport Transfer", "Spa & Pool", "Banquet Hall"],
            "products": ["Deluxe Room", "Heritage Suite", "Breakfast Package"],
            "price_text": "Rooms from ₹6,800/night",
            "price_amount": 6800.0,
            "item_name": "Deluxe room per night",
            "rating": 4.7,
            "reviews_count": 960,
        },
        {
            "brand": "Meridian Business Hotel {city}",
            "slug": "meridianhotel",
            "category": "Business & Conference Hotel",
            "services": ["Conference Rooms", "24h Check-in", "Executive Lounge"],
            "products": ["Executive King", "Corporate Stay Plan"],
            "price_text": "Standard room ₹4,500/night",
            "price_amount": 4500.0,
            "item_name": "Standard room per night",
            "rating": 4.3,
            "reviews_count": 1180,
        },
        {
            "brand": "Aravalli Retreat & Resort {city}",
            "slug": "aravalliretreat",
            "category": "Resort & Wellness Stay",
            "services": ["Wellness Retreat", "Destination Weddings", "Poolside Dining"],
            "products": ["Garden Villa", "Weekend Wellness Package"],
            "price_text": "Villas at ₹9,200/night",
            "price_amount": 9200.0,
            "item_name": "Garden villa per night",
            "rating": 4.8,
            "reviews_count": 640,
        },
        {
            "brand": "StayWell Urban Inn {city}",
            "slug": "staywellinn",
            "category": "Mid-Scale City Hotel",
            "services": ["Free Wi-Fi", "Breakfast Included", "Co-working Lobby"],
            "products": ["Smart Twin Room", "Long-Stay Weekly Rate"],
            "price_text": "Nightly rate ₹3,200",
            "price_amount": 3200.0,
            "item_name": "Smart room per night",
            "rating": 4.1,
            "reviews_count": 490,
        },
        {
            "brand": "Crown Courtyard Residency",
            "slug": "crowncourtyard",
            "category": "Boutique Hotel",
            "services": ["Concierge", "Rooftop Dining"],
            "products": ["Superior Suite"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": None,
            "reviews_count": None,
        },
    ],
    "education": [
        {
            "brand": "Apex Scholar Academy {city}",
            "slug": "apexscholar",
            "category": "Competitive Exam & STEM Coaching",
            "services": ["Classroom Batches", "1-on-1 Mentoring", "Mock Test Series"],
            "products": ["Annual Foundation Program", "Crash Course"],
            "price_text": "Annual tuition ₹48,000",
            "price_amount": 48000.0,
            "item_name": "Annual foundation program",
            "rating": 4.6,
            "reviews_count": 820,
        },
        {
            "brand": "{city} Career Bridge Institute",
            "slug": "careerbridgeinst",
            "category": "Professional Upskilling & Test Prep",
            "services": ["Hybrid Classes", "Placement Prep", "Doubt Clinics"],
            "products": ["6-Month Cohort", "Weekend Bootcamp"],
            "price_text": "Cohort fee ₹32,500",
            "price_amount": 32500.0,
            "item_name": "6-month cohort fee",
            "rating": 4.4,
            "reviews_count": 540,
        },
        {
            "brand": "BrightPath Global School {city}",
            "slug": "brightpathschool",
            "category": "K-12 & International Curriculum",
            "services": ["STEM Labs", "Counseling", "Sports Academy"],
            "products": ["K-12 Academic Year", "Summer STEM Camp"],
            "price_text": "Term fee ₹65,000",
            "price_amount": 65000.0,
            "item_name": "Academic term tuition",
            "rating": 4.5,
            "reviews_count": 390,
        },
        {
            "brand": "SkillForge Tech Labs {city}",
            "slug": "skillforgelabs",
            "category": "Data & Software Training",
            "services": ["Project Labs", "Certification Prep", "Career Coaching"],
            "products": ["Full-Stack Track", "Applied AI Certificate"],
            "price_text": "Certificate course ₹28,000",
            "price_amount": 28000.0,
            "item_name": "Certificate course fee",
            "rating": 4.7,
            "reviews_count": 310,
        },
        {
            "brand": "Vidya Setu Learning Center",
            "slug": "vidyasetu",
            "category": "Tutoring & Study Center",
            "services": ["Small Group Tutoring", "Library Access"],
            "products": ["Monthly Coaching Plan"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": None,
            "reviews_count": None,
        },
    ],
    "healthcare": [
        {
            "brand": "MedCare Multispecialty Clinic {city}",
            "slug": "medcareclinic",
            "category": "Multispecialty Outpatient Clinic",
            "services": ["OPD Consultations", "Preventive Health Checkups", "Telemedicine"],
            "products": ["Specialist Consultation", "Comprehensive Health Panel"],
            "price_text": "Consultation fee ₹800",
            "price_amount": 800.0,
            "item_name": "Specialist consultation",
            "rating": 4.6,
            "reviews_count": 1420,
        },
        {
            "brand": "{city} Precision Diagnostics & Lab",
            "slug": "precisiondiag",
            "category": "Diagnostic Imaging & Pathology",
            "services": ["Home Sample Collection", "Digital Reports", "MRI & CT"],
            "products": ["Full Body Checkup", "Thyroid & Lipid Panel"],
            "price_text": "Full body package ₹2,400",
            "price_amount": 2400.0,
            "item_name": "Full body diagnostic package",
            "rating": 4.5,
            "reviews_count": 910,
        },
        {
            "brand": "Aura Dental & Implant Studio {city}",
            "slug": "auradental",
            "category": "Dental & Orthodontic Care",
            "services": ["Root Canal", "Clear Aligners", "Preventive Cleaning"],
            "products": ["Dental Checkup & Scaling", "Aligner Plan"],
            "price_text": "Checkup & cleaning ₹1,200",
            "price_amount": 1200.0,
            "item_name": "Dental checkup and scaling",
            "rating": 4.8,
            "reviews_count": 620,
        },
        {
            "brand": "Lifeline Heart & Ortho Center {city}",
            "slug": "lifelineortho",
            "category": "Specialty Hospital",
            "services": ["24x7 Emergency", "Orthopedics", "Cardiology"],
            "products": ["Cardiac Screening", "Physiotherapy Session"],
            "price_text": "OPD visit ₹1,000",
            "price_amount": 1000.0,
            "item_name": "OPD specialist visit",
            "rating": 4.3,
            "reviews_count": 780,
        },
        {
            "brand": "Swasthya Holistic Care {city}",
            "slug": "swasthyacare",
            "category": "Primary Care & Physiotherapy",
            "services": ["Family Medicine", "Rehab Therapy"],
            "products": ["Wellness Consultation"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": None,
            "reviews_count": None,
        },
    ],
    "real-estate": [
        {
            "brand": "Skyline Estates & Builders {city}",
            "slug": "skylineestates",
            "category": "Residential & Commercial Developer",
            "services": ["Project Advisory", "Site Visits", "Home Loan Desk"],
            "products": ["3 BHK Residences", "Commercial Retail Units"],
            "price_text": "Avg ₹6,400 per sq ft",
            "price_amount": 6400.0,
            "item_name": "Residential rate per sq ft",
            "rating": 4.4,
            "reviews_count": 340,
        },
        {
            "brand": "{city} Prime Realty Advisors",
            "slug": "primerealtyadvisors",
            "category": "Property Brokerage & Advisory",
            "services": ["Verified Listings", "Legal Due Diligence", "Rental Management"],
            "products": ["Luxury Apartments", "Managed Office Space"],
            "price_text": "Avg ₹7,200 per sq ft",
            "price_amount": 7200.0,
            "item_name": "Prime apartment rate per sq ft",
            "rating": 4.5,
            "reviews_count": 295,
        },
        {
            "brand": "GreenField Urban Homes {city}",
            "slug": "greenfieldhomes",
            "category": "Township Developer",
            "services": ["Gated Townships", "Villa Plots", "EV-Ready Parking"],
            "products": ["2 BHK Smart Home", "Villa Plot"],
            "price_text": "Avg ₹5,100 per sq ft",
            "price_amount": 5100.0,
            "item_name": "Township rate per sq ft",
            "rating": 4.2,
            "reviews_count": 410,
        },
        {
            "brand": "MetroSquare Commercial Spaces",
            "slug": "metrosquare",
            "category": "Commercial Leasing",
            "services": ["Co-working Fitouts", "Retail Leasing"],
            "products": ["Grade-A Office Floor"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": 4.1,
            "reviews_count": 150,
        },
    ],
    "retail": [
        {
            "brand": "{city} Craft & Home Collective",
            "slug": "crafthomecollective",
            "category": "Home Decor & Lifestyle Retail",
            "services": ["In-Store Pickup", "Custom Interior Styling", "Same-Day Delivery"],
            "products": ["Handloom Bedding", "Ceramic Tableware", "Accent Lighting"],
            "price_text": "Decor sets from ₹2,200",
            "price_amount": 2200.0,
            "item_name": "Signature tableware set",
            "rating": 4.6,
            "reviews_count": 520,
        },
        {
            "brand": "ElectroHub Retail {city}",
            "slug": "electrohubretail",
            "category": "Consumer Electronics Store",
            "services": ["Price Match", "Extended Warranty", "Express Setup"],
            "products": ["Laptops", "Smart Appliances", "Audio Gear"],
            "price_text": "Smart home starter ₹3,499",
            "price_amount": 3499.0,
            "item_name": "Smart home starter kit",
            "rating": 4.3,
            "reviews_count": 1105,
        },
        {
            "brand": "Vastra Loom Emporium {city}",
            "slug": "vastraloom",
            "category": "Apparel & Ethnic Retail",
            "services": ["Custom Tailoring", "Omnichannel Returns"],
            "products": ["Handcrafted Kurtas", "Festive Collection"],
            "price_text": "Apparel range ₹2,800",
            "price_amount": 2800.0,
            "item_name": "Signature apparel piece",
            "rating": 4.7,
            "reviews_count": 690,
        },
        {
            "brand": "FreshBasket Local Mart {city}",
            "slug": "freshbasketmart",
            "category": "Organic Grocery & Gourmet",
            "services": ["Subscription Boxes", "30-Min Local Delivery"],
            "products": ["Organic Produce Box", "Artisan Pantry"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": None,
            "reviews_count": None,
        },
    ],
}


def _generic_templates(industry_name: str) -> List[Dict[str, Any]]:
    clean = re.sub(r"[^a-z0-9]+", "", industry_name.lower())[:14] or "biz"
    return [
        {
            "brand": f"{{city}} Premier {industry_name} Partners",
            "slug": f"{clean}premier",
            "category": industry_name,
            "services": ["Consultation", "Custom Packages", "Client Support"],
            "products": ["Standard Plan", "Enterprise Plan"],
            "price_text": "Packages starting at ₹3,500",
            "price_amount": 3500.0,
            "item_name": "Standard service package",
            "rating": 4.5,
            "reviews_count": 320,
        },
        {
            "brand": f"Vanguard {industry_name} Group {{city}}",
            "slug": f"vanguard{clean}",
            "category": industry_name,
            "services": ["Managed Services", "Audit & Strategy"],
            "products": ["Growth Package"],
            "price_text": "Retainer ₹5,200",
            "price_amount": 5200.0,
            "item_name": "Monthly service retainer",
            "rating": 4.3,
            "reviews_count": 215,
        },
        {
            "brand": f"LocalEdge {industry_name} Studio",
            "slug": f"localedge{clean}",
            "category": industry_name,
            "services": ["On-Site Assessment", "Digital Delivery"],
            "products": ["Starter Kit"],
            "price_text": "Starter plan ₹2,750",
            "price_amount": 2750.0,
            "item_name": "Starter service plan",
            "rating": 4.6,
            "reviews_count": 178,
        },
        {
            "brand": f"Summit {industry_name} Solutions {{city}}",
            "slug": f"summit{clean}",
            "category": industry_name,
            "services": ["Advisory", "Implementation"],
            "products": ["Custom Engagement"],
            "price_text": None,
            "price_amount": None,
            "item_name": None,
            "rating": None,
            "reviews_count": None,
        },
    ]


def _currency_for_country(country_code: str) -> tuple[str, str]:
    cc = (country_code or "IN").upper()
    if cc == "US":
        return ("USD", "$")
    if cc == "GB":
        return ("GBP", "£")
    if cc == "SG":
        return ("SGD", "S$")
    return ("INR", "₹")


def _convert_demo_price(amount_inr: Optional[float], country_code: str) -> Optional[float]:
    if amount_inr is None:
        return None
    cc = (country_code or "IN").upper()
    if cc == "US":
        return round(max(12.0, amount_inr / 42.0), 2)
    if cc == "GB":
        return round(max(10.0, amount_inr / 52.0), 2)
    if cc == "SG":
        return round(max(15.0, amount_inr / 35.0), 2)
    return round(amount_inr, 2)


def generate_demo_serp(
    query: str,
    industry_slug: str,
    industry_name: str,
    city: str,
    country_code: str = "IN",
) -> Dict[str, Any]:
    """
    Generate deterministic, clearly-labelled DEMO MODE SERP results.
    Never masquerades as live API output.
    """
    templates = _DEMO_TEMPLATES.get(industry_slug) or _generic_templates(industry_name)
    city_slug = re.sub(r"[^a-z0-9]+", "", city.lower()) or "local"
    tld = "in" if (country_code or "IN").upper() == "IN" else "com"
    currency, symbol = _currency_for_country(country_code)

    # Deterministic permutation based on query hash so different queries yield slightly varied ranks
    digest = hashlib.sha256(f"{query}|{city}|{industry_slug}".encode("utf-8")).hexdigest()
    seed_int = int(digest[:8], 16)
    ordered = list(templates)
    shift = seed_int % len(ordered)
    ordered = ordered[shift:] + ordered[:shift]

    organic_results: List[Dict[str, Any]] = []
    for idx, item in enumerate(ordered, start=1):
        brand_name = item["brand"].format(city=city)
        domain = f"{item['slug']}-{city_slug}.{tld}"
        url = f"https://{domain}/"
        converted_price = _convert_demo_price(item["price_amount"], country_code)
        price_snippet = (
            f" Transparent pricing: {symbol}{converted_price:,.0f} ({item['item_name']})."
            if converted_price is not None and item["item_name"]
            else ""
        )
        rating_snippet = (
            f" Rated {item['rating']}/5 from {item['reviews_count']} customer reviews."
            if item["rating"] is not None
            else ""
        )
        description = (
            f"{brand_name} in {city} offers {', '.join(item['services'][:3])}."
            f"{price_snippet}{rating_snippet} [DEMO MODE SAMPLE DATA]"
        )
        organic_results.append(
            {
                "position": idx,
                "title": f"{brand_name} | {item['category']} in {city}",
                "link": url,
                "domain": domain,
                "description": description,
                "business_name": brand_name,
                "category": item["category"],
                "services": item["services"],
                "products": item["products"],
                "observed_price": (
                    {
                        "amount": converted_price,
                        "currency": currency,
                        "item_name": item["item_name"],
                    }
                    if converted_price is not None
                    else None
                ),
                "rating": item["rating"],
                "reviews_count": item["reviews_count"],
                "is_demo": True,
            }
        )

    return {
        "provider": "demo_serp",
        "is_demo": True,
        "query": query,
        "location": city,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "organic_results": organic_results,
        "search_metadata": {
            "status": "DemoSimulated",
            "note": "DEMO MODE: Sample SERP data generated because no live SERP API key is configured or DEMO_MODE=true.",
        },
    }


async def _fetch_spaceserp(query: str, gl: str, hl: str, location_name: Optional[str]) -> Dict[str, Any]:
    url = "https://api.spaceserp.com/google/search"
    params: Dict[str, Any] = {
        "apiKey": settings.spaceserp_api_key,
        "q": query,
        "domain": "google.co.in" if gl == "in" else "google.com",
        "gl": gl or "in",
        "hl": hl or "en",
        "resultFormat": "json",
        "device": "desktop",
        "pageSize": 20,
        "pageNumber": 1,
    }
    if location_name:
        params["location"] = location_name

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        resp = await client.get(url, params=params)
    if resp.status_code != 200:
        raise SerpProviderError(f"SpaceSERP API returned HTTP {resp.status_code}: {resp.text[:250]}")
    try:
        payload = resp.json()
    except Exception as exc:
        raise SerpProviderError(f"SpaceSERP API returned invalid JSON: {exc}") from exc

    if not isinstance(payload, dict) or "organic_results" not in payload:
        raise SerpProviderError("SpaceSERP API response missing 'organic_results'")

    return {
        "provider": "spaceserp",
        "is_demo": False,
        "query": query,
        "location": location_name or gl,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "organic_results": payload.get("organic_results", []),
        "search_metadata": payload.get("search_metadata", {}),
    }


async def _fetch_scrapingdog(query: str, gl: str, hl: str, location_name: Optional[str]) -> Dict[str, Any]:
    """Fetch Google organic results from Scrapingdog without leaking credentials.

    Scrapingdog has used a few response shapes over time, so the normalization is
    deliberately conservative: only fields present in the provider response are
    stored and no local result is substituted when a live request fails.
    """
    params: Dict[str, Any] = {
        "api_key": settings.scrapingdog_api_key,
        "query": query,
        "country": (gl or "in").upper(),
        "language": hl or "en",
        "results": 20,
    }
    if location_name:
        params["location"] = location_name
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.get("https://api.scrapingdog.com/google", params=params)
    except httpx.TimeoutException as exc:
        raise SerpProviderError("Scrapingdog request timed out") from exc
    except httpx.HTTPError as exc:
        raise SerpProviderError("Scrapingdog request failed; check network connectivity") from exc
    if resp.status_code != 200:
        # Never include request parameters: they contain the API key.
        if resp.status_code in {401, 403}:
            message = "Scrapingdog rejected the API key or request"
        elif resp.status_code == 429:
            message = "Scrapingdog rate limit reached"
        else:
            message = f"Scrapingdog API returned HTTP {resp.status_code}"
        raise SerpProviderError(message)
    try:
        payload = resp.json()
    except Exception as exc:
        raise SerpProviderError("Scrapingdog API returned invalid JSON") from exc

    raw_results = next((payload.get(key) for key in ("organic_results", "organic", "results")
                        if isinstance(payload, dict) and isinstance(payload.get(key), list)), None)
    if not isinstance(raw_results, list):
        raise SerpProviderError("Scrapingdog response did not include organic search results")
    organic_results = []
    for index, item in enumerate(raw_results, start=1):
        if not isinstance(item, dict):
            continue
        link = item.get("link") or item.get("url") or item.get("href") or ""
        displayed = item.get("displayed_link") or ""
        if urlparse(link).hostname in {"www.google.com", "google.com"}:
            candidate = displayed.split(" › ")[0].strip()
            if candidate.startswith(("https://", "http://")):
                link = candidate
        title = item.get("title") or item.get("name") or ""
        if not link and not title:
            continue
        organic_results.append({
            "position": item.get("position") or item.get("rank") or index,
            "title": title,
            "link": link,
            "description": item.get("description") or item.get("snippet") or item.get("snippet_text") or "",
            "rating": item.get("rating"),
            "reviews_count": item.get("reviews_count") or item.get("rating_count"),
            "is_demo": False,
        })
    local_results = []
    for item in payload.get("local_results", []):
        if not isinstance(item, dict) or not item.get("title"):
            continue
        try:
            rating = float(item["rating"]) if item.get("rating") is not None else None
        except (TypeError, ValueError):
            rating = None
        reviews = str(item.get("reviews") or "").replace(",", "")
        local_results.append({"business_name": item["title"], "title": item["title"],
                              "description": item.get("description") or "", "address": item.get("address"),
                              "rating": rating if rating is not None and 0 <= rating <= 5 else None,
                              "reviews_count": int(reviews) if reviews.isdigit() else None,
                              "category": item.get("type"), "result_type": "local", "is_demo": False})
    return {
        "provider": "scrapingdog",
        "is_demo": False,
        "query": query,
        "location": location_name or gl,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "organic_results": organic_results,
        "local_results": local_results,
        "search_metadata": payload.get("search_metadata", {}) if isinstance(payload, dict) else {},
    }


async def _fetch_serper(query: str, gl: str, hl: str, location_name: Optional[str]) -> Dict[str, Any]:
    url = "https://google.serper.dev/search"
    headers = {"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"}
    body: Dict[str, Any] = {"q": query, "gl": gl or "in", "hl": hl or "en", "num": 20}
    if location_name:
        body["location"] = location_name

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        resp = await client.post(url, headers=headers, json=body)
    if resp.status_code != 200:
        raise SerpProviderError(f"Serper API returned HTTP {resp.status_code}: {resp.text[:250]}")
    try:
        payload = resp.json()
    except Exception as exc:
        raise SerpProviderError(f"Serper API returned invalid JSON: {exc}") from exc

    if not isinstance(payload, dict) or "organic" not in payload:
        raise SerpProviderError("Serper API response missing 'organic' results")

    organic_results = []
    for idx, item in enumerate(payload.get("organic", []), start=1):
        organic_results.append(
            {
                "position": item.get("position", idx),
                "title": item.get("title", ""),
                "link": item.get("link", ""),
                "description": item.get("snippet", ""),
                "rating": item.get("rating"),
                "reviews_count": item.get("ratingCount"),
                "is_demo": False,
            }
        )

    return {
        "provider": "serper",
        "is_demo": False,
        "query": query,
        "location": location_name or gl,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "organic_results": organic_results,
        "search_metadata": payload.get("searchParameters", {}),
    }


async def _fetch_serpapi(query: str, gl: str, hl: str, location_name: Optional[str]) -> Dict[str, Any]:
    url = "https://serpapi.com/search.json"
    params: Dict[str, Any] = {
        "api_key": settings.serpapi_key,
        "engine": "google",
        "q": query,
        "gl": gl or "in",
        "hl": hl or "en",
        "num": 20,
    }
    if location_name:
        params["location"] = location_name

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        resp = await client.get(url, params=params)
    if resp.status_code != 200:
        raise SerpProviderError(f"SerpApi returned HTTP {resp.status_code}: {resp.text[:250]}")
    try:
        payload = resp.json()
    except Exception as exc:
        raise SerpProviderError(f"SerpApi returned invalid JSON: {exc}") from exc

    if not isinstance(payload, dict) or "organic_results" not in payload:
        raise SerpProviderError("SerpApi response missing 'organic_results'")

    organic_results = []
    for idx, item in enumerate(payload.get("organic_results", []), start=1):
        rich = item.get("rich_snippet", {}).get("top", {}).get("detected_extensions", {})
        organic_results.append(
            {
                "position": item.get("position", idx),
                "title": item.get("title", ""),
                "link": item.get("link", ""),
                "description": item.get("snippet", ""),
                "rating": rich.get("rating"),
                "reviews_count": rich.get("reviews"),
                "is_demo": False,
            }
        )

    return {
        "provider": "serpapi",
        "is_demo": False,
        "query": query,
        "location": location_name or gl,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "organic_results": organic_results,
        "search_metadata": payload.get("search_metadata", {}),
    }


async def execute_serp_search(
    query: str,
    industry_slug: str = "general",
    industry_name: str = "Business",
    city: str = "Jaipur",
    country_code: str = "IN",
    gl: str = "in",
    hl: str = "en",
    location_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute a SERP query using the configured provider or clearly-labelled DEMO MODE.
    """
    if settings.is_serp_demo and not settings.force_demo_mode and settings.serp_provider != "demo":
        raise SerpProviderError(f"{settings.serp_provider} API key is missing; configure it before live discovery")
    if settings.is_serp_demo:
        logger.info(f"Running SERP search in DEMO MODE for query='{query}'")
        return generate_demo_serp(
            query=query,
            industry_slug=industry_slug,
            industry_name=industry_name,
            city=city,
            country_code=country_code,
        )

    provider = settings.serp_provider
    if provider == "spaceserp":
        return await _fetch_spaceserp(query, gl, hl, location_name)
    if provider == "scrapingdog":
        return await _fetch_scrapingdog(query, gl, hl, location_name)
    if provider == "serper":
        return await _fetch_serper(query, gl, hl, location_name)
    if provider == "serpapi":
        return await _fetch_serpapi(query, gl, hl, location_name)

    raise SerpProviderError(f"Unsupported SERP provider: {provider}")
