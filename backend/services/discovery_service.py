"""
MarketIQ Business Discovery Engine.
Industry + Location -> Search query generation -> SERP API -> Extraction
-> Business identification -> Deduplication -> Profiles & Snapshots.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from database import get_db_connection, utc_now_iso
from models import DiscoveryRequest, ManualBusinessCreate
from services.serp_provider import SerpProviderError, execute_serp_search

logger = logging.getLogger(__name__)

# Common aggregator / social domains excluded from business entity creation
AGGREGATOR_DOMAINS = {
    "youtube.com",
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "twitter.com",
    "x.com",
    "wikipedia.org",
    "reddit.com",
    "pinterest.com",
    "quora.com",
    "google.com", "google.co.in", "scribd.com", "indiamart.com", "justdial.com", "tradeindia.com",
    "exportersindia.com", "enfsolar.com", "daviddarling.info", "flipkart.com", "amazon.in", "amazon.com",
    "tripadvisor.com", "tripadvisor.in", "zomato.com", "eazydiner.com", "yelp.com", "latlong.net",
    "booking.com", "trivago.in", "99acres.com", "housing.com", "magicbricks.com", "wellfound.com", "practo.com",
    "naukri.com", "indeed.com", "builtin.com", "ambitionbox.com", "indialistingportal.com", "ibphub.com",
}

PRICE_REGEX = re.compile(
    r"(?:(?P<curr_sym>₹|Rs\.?|INR|\$|USD|£|GBP|S\$)\s*(?P<amount>[\d,]+(?:\.\d{1,2})?))",
    re.IGNORECASE,
)
RATING_REGEX = re.compile(r"(?P<rating>[1-5](?:\.\d{1,2})?)\s*(?:/\s*5|stars?|rating)", re.IGNORECASE)
REVIEWS_REGEX = re.compile(r"(?P<count>\d[\d,]*)\s*(?:customer\s+)?reviews?", re.IGNORECASE)


def normalize_domain(url_or_domain: Optional[str]) -> Optional[str]:
    if not url_or_domain:
        return None
    raw = url_or_domain.strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    host = (parsed.netloc or parsed.path).split(":")[0].lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host or None


def normalize_business_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def slugify(value: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return s or "custom"


def compute_visibility_score(rank: Optional[int]) -> float:
    """Compute 0-100 visibility score for a SERP rank position (1..100)."""
    if rank is None or rank < 1 or rank > 100:
        return 0.0
    if rank <= 10:
        return round(100.0 - (rank - 1) * 7.5, 2)  # Rank 1 = 100, Rank 10 = 32.5
    if rank <= 20:
        return round(30.0 - (rank - 11) * 2.0, 2)  # Rank 11 = 30, Rank 20 = 12
    return round(max(1.0, 10.0 - (rank - 21) * 0.1), 2)


def _get_or_create_industry(conn, industry_input: str) -> Dict[str, Any]:
    c = conn.cursor()
    raw = industry_input.strip()
    slug = slugify(raw)
    row = c.execute(
        "SELECT * FROM industries WHERE lower(slug) = lower(?) OR lower(name) = lower(?)",
        (slug, raw),
    ).fetchone()
    if row:
        return dict(row)

    now = utc_now_iso()
    default_kws = [f"best {raw}", f"{raw} services and pricing", f"top {raw} companies"]
    c.execute(
        """INSERT INTO industries (slug, name, description, default_keywords_json, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (slug, raw.title(), f"Custom industry: {raw}", json.dumps(default_kws), now),
    )
    ind_id = c.lastrowid
    return dict(c.execute("SELECT * FROM industries WHERE id = ?", (ind_id,)).fetchone())


def _get_or_create_location(conn, location_input: str) -> Dict[str, Any]:
    c = conn.cursor()
    raw = location_input.strip()
    city_part = raw.split(",")[0].strip()
    row = c.execute(
        "SELECT * FROM locations WHERE lower(name) = lower(?) OR lower(city) = lower(?)",
        (raw, city_part),
    ).fetchone()
    if row:
        return dict(row)

    parts = [p.strip() for p in raw.split(",") if p.strip()]
    city = parts[0]
    country = parts[-1] if len(parts) > 1 else "India"
    state = parts[1] if len(parts) > 2 else None
    country_upper = country.upper()
    if "UNITED STATES" in country_upper or country_upper == "US" or "USA" in country_upper:
        cc, gl = "US", "us"
    elif "UNITED KINGDOM" in country_upper or country_upper in {"UK", "GB"}:
        cc, gl = "GB", "uk"
    elif "SINGAPORE" in country_upper or country_upper == "SG":
        cc, gl = "SG", "sg"
    else:
        cc, gl = "IN", "in"

    full_name = raw if "," in raw else f"{city}, {country}"
    now = utc_now_iso()
    c.execute(
        """INSERT INTO locations (name, city, state, country, country_code, gl, hl, created_at)
           VALUES (?, ?, ?, ?, ?, ?, 'en', ?)""",
        (full_name, city, state, country, cc, gl, now),
    )
    loc_id = c.lastrowid
    return dict(c.execute("SELECT * FROM locations WHERE id = ?", (loc_id,)).fetchone())


def _get_data_source_id(conn, code: str) -> Optional[int]:
    row = conn.execute("SELECT id FROM data_sources WHERE code = ?", (code,)).fetchone()
    return row["id"] if row else None


def generate_discovery_queries(
    industry: Dict[str, Any],
    location: Dict[str, Any],
    search_terms: Optional[str],
    max_queries: int = 3,
) -> List[str]:
    city = location["city"]
    ind_name = industry["name"].split("&")[0].strip().lower()
    queries: List[str] = []

    if "solar" in ind_name:
        terms = search_terms.strip() if search_terms and search_terms.strip() else ""
        country = location.get("country") or "India"
        queries = [f"{terms} {suffix} {country}".strip() for suffix in (
            "solar panel manufacturer official", "solar module brand manufacturer", "photovoltaic manufacturer",
            "solar panel company manufacturer", "solar manufacturer official website",
        )]
        # Short official-site searches return brand homepages that longer,
        # manufacturer-heavy queries often bury beneath directories.
        if terms:
            queries.insert(0, f"{terms} solar official website")
        return queries[:max_queries]

    terms = search_terms.strip() if search_terms and search_terms.strip() else ""
    subject = f"{terms} {ind_name}".strip()

    try:
        defaults = json.loads(industry.get("default_keywords_json") or "[]")
    except Exception:
        defaults = []

    first = f"{terms} {defaults[0]}".strip() if defaults else subject
    queries.extend([f"{first} {city}", f"{subject} brands {city}", f"{subject} companies {city}"])

    for kw in defaults:
        if terms:
            kw = f"{terms} {kw}"
        candidate = f"{kw} {city}".strip()
        if candidate.lower() not in {q.lower() for q in queries}:
            queries.append(candidate)
        if len(queries) >= max_queries:
            break

    queries.extend([f"{subject} services {city}", f"{subject} providers {city}"])

    return queries[:max_queries]


def _extract_price_from_text(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    m = PRICE_REGEX.search(text)
    if not m:
        return None
    sym = m.group("curr_sym").upper()
    amount_str = m.group("amount").replace(",", "")
    try:
        amount = float(amount_str)
    except ValueError:
        return None
    if amount <= 0:
        return None
    currency = "INR"
    if sym in {"$", "USD"}:
        currency = "USD"
    elif sym in {"£", "GBP"}:
        currency = "GBP"
    elif sym in {"S$"}:
        currency = "SGD"
    return {"amount": amount, "currency": currency, "item_name": "Publicly listed rate"}


def _extract_rating_from_text(text: str) -> Tuple[Optional[float], Optional[int]]:
    if not text:
        return (None, None)
    rm = RATING_REGEX.search(text)
    rating = float(rm.group("rating")) if rm else None
    if rating is not None and (rating < 0 or rating > 5):
        rating = None
    cm = REVIEWS_REGEX.search(text)
    count = int(cm.group("count").replace(",", "")) if cm else None
    return (rating, count)


def _extract_business_name(title: str, domain: Optional[str]) -> str:
    if title:
        for sep in [" | ", " - ", " — ", " : "]:
            if sep in title:
                candidate = title.split(sep)[0].strip()
                if len(candidate) >= 3:
                    return candidate[:120]
        return title.strip()[:120]
    if domain:
        return domain.split(".")[0].replace("-", " ").title()
    return "Unnamed Business"


def _find_duplicate_business(
    conn,
    normalized_domain: Optional[str],
    normalized_name: str,
    industry_id: int,
    location_id: int,
) -> Optional[Dict[str, Any]]:
    c = conn.cursor()
    if normalized_domain:
        row = c.execute(
            """SELECT * FROM businesses
               WHERE normalized_domain = ? AND industry_id = ? AND location_id = ?""",
            (normalized_domain, industry_id, location_id),
        ).fetchone()
        if row:
            return dict(row)
    row = c.execute(
        """SELECT * FROM businesses
           WHERE normalized_name = ? AND industry_id = ? AND location_id = ?""",
        (normalized_name, industry_id, location_id),
    ).fetchone()
    return dict(row) if row else None


def _seed_demo_history_for_business(
    conn,
    business_id: int,
    keyword_id: Optional[int],
    query: str,
    industry_id: int,
    location_id: int,
    base_rank: int,
    url: Optional[str],
    title: Optional[str],
    data_source_id: Optional[int],
    price_info: Optional[Dict[str, Any]],
) -> None:
    """
    Create a coherent 10-point historical demo observation series ONLY in DEMO MODE
    so Layer 2 charts & statistics are immediately demonstrable. Every row is explicitly
    flagged is_demo=1. Never called for live API collections.
    """
    c = conn.cursor()
    existing_count = c.execute(
        "SELECT COUNT(*) FROM serp_snapshots WHERE business_id = ?", (business_id,)
    ).fetchone()[0]
    if existing_count > 1:
        return

    now = datetime.now(timezone.utc)
    # Deterministic micro-variations so trends and occasional outliers exist in demo data
    offsets = [3, 3, 2, 2, 1, 2, 1, 0, -1, 0]
    for idx, days_ago in enumerate(range(18, 0, -2)):
        ts = (now - timedelta(days=days_ago)).isoformat()
        hist_rank = max(1, min(30, (base_rank or 5) + offsets[idx]))
        if idx == 4 and base_rank <= 5:
            hist_rank = base_rank + 6  # Intentional observable ranking dip outlier for Layer 2 demo
        vis = compute_visibility_score(hist_rank)
        c.execute(
            """INSERT INTO serp_snapshots
               (collection_job_id, business_id, keyword_id, query, industry_id, location_id,
                rank_position, visibility_score, url, title, snippet, serp_features_json,
                raw_results_json, data_source_id, is_demo, observed_at, created_at)
               VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', '{}', ?, 1, ?, ?)""",
            (
                business_id,
                keyword_id,
                query,
                industry_id,
                location_id,
                hist_rank,
                vis,
                url,
                title,
                f"Historical demo snapshot ({days_ago}d ago) for {query}",
                data_source_id,
                ts,
                ts,
            ),
        )

    if price_info and price_info.get("amount"):
        base_amt = float(price_info["amount"])
        for days_ago, factor in [(18, 0.94), (10, 0.97)]:
            ts = (now - timedelta(days=days_ago)).isoformat()
            c.execute(
                """INSERT INTO price_observations
                   (business_id, item_name, item_type, price_amount, currency, price_unit,
                    source_url, source_name, data_source_id, is_demo, is_reliable, observed_at, created_at)
                   VALUES (?, ?, 'service', ?, ?, NULL, ?, 'MarketIQ Demo Historical Price Seed', ?, 1, 1, ?, ?)""",
                (
                    business_id,
                    price_info.get("item_name") or "Standard offering",
                    round(base_amt * factor, 2),
                    price_info.get("currency", "INR"),
                    url,
                    data_source_id,
                    ts,
                    ts,
                ),
            )


async def discover_businesses(request: DiscoveryRequest) -> Dict[str, Any]:
    """Run end-to-end SERP discovery, extraction, deduplication, and persistence."""
    conn = get_db_connection()
    try:
        industry = _get_or_create_industry(conn, request.industry)
        location = _get_or_create_location(conn, request.location)
        queries = generate_discovery_queries(industry, location, request.search_terms, request.max_queries)
        conn.commit()
    finally:
        conn.close()

    started_at = utc_now_iso()
    discovered_ids: List[int] = []
    created_count = 0
    deduplicated_count = 0
    snapshot_count = 0
    job_ids: List[int] = []
    errors: List[str] = []
    used_demo = False
    used_provider = "demo_serp"

    for query in queries:
        try:
            serp_res = await execute_serp_search(
                query=query,
                industry_slug=industry["slug"],
                industry_name=industry["name"],
                city=location["city"],
                country_code=location["country_code"],
                gl=location["gl"],
                hl=location["hl"],
                location_name=location["name"],
            )
        except SerpProviderError as exc:
            err_msg = str(exc)
            errors.append(f"Query '{query}': {err_msg}")
            with get_db_connection() as err_conn:
                err_conn.execute(
                    """INSERT INTO collection_jobs
                       (job_type, industry_id, location_id, query_text, provider, is_demo, status,
                        items_found, deduplicated_count, error_message, started_at, completed_at, created_at)
                       VALUES ('discovery', ?, ?, ?, ?, 0, 'failed', 0, 0, ?, ?, ?, ?)""",
                    (
                        industry["id"],
                        location["id"],
                        query,
                        "live_serp",
                        err_msg,
                        started_at,
                        utc_now_iso(),
                        utc_now_iso(),
                    ),
                )
                err_conn.commit()
            continue

        used_provider = serp_res["provider"]
        is_demo = 1 if serp_res.get("is_demo") else 0
        if is_demo:
            used_demo = True

        conn = get_db_connection()
        try:
            c = conn.cursor()
            ds_id = _get_data_source_id(conn, used_provider)
            now = utc_now_iso()
            c.execute(
                """INSERT INTO collection_jobs
                   (job_type, industry_id, location_id, query_text, provider, is_demo, status,
                    items_found, deduplicated_count, started_at, created_at)
                   VALUES ('discovery', ?, ?, ?, ?, ?, 'running', 0, 0, ?, ?)""",
                (industry["id"], location["id"], query, used_provider, is_demo, started_at, now),
            )
            job_id = c.lastrowid
            job_ids.append(job_id)

            query_biz_ids: List[int] = []
            q_created = 0
            q_dedup = 0

            items = list(serp_res.get("organic_results", []))
            if "solar" not in industry["name"].lower() and serp_res.get("local_results"):
                # Local listings identify individual places; generic organic
                # articles and directories often describe many businesses.
                items = list(serp_res["local_results"])
                if request.search_terms:
                    # Local packs can contain unrelated places. Keep organic
                    # brand pages available when a specific term was supplied.
                    items += list(serp_res.get("organic_results", []))
            for item in items:
                link = item.get("link") or ""
                is_local = item.get("result_type") == "local"
                domain = normalize_domain(item.get("domain") or link)
                if domain and any(domain == agg or domain.endswith("." + agg) for agg in AGGREGATOR_DOMAINS):
                    continue
                if domain and re.match(r"^(?:dev|staging|stage|uat|test)\.", domain):
                    continue
                if not is_local and re.search(r"\b(top\s*\d+|best\s*\d+|list of|recommendations|best restaurants|best hotels|directory)\b", item.get("title", ""), re.I):
                    continue
                if not is_local and "solar" not in industry["name"].lower() and re.search(
                    r"\b(restaurants|cafes|hotels|clinics|hospitals|schools|businesses|places to eat)\s+(?:in|near|and)|\b(?:food lover.?s guide|travel guide|most beautiful|best places to eat)\b",
                    item.get("title", ""), re.I,
                ):
                    continue

                raw_name = item.get("business_name") or _extract_business_name(item.get("title", ""), domain)
                norm_name = normalize_business_name(raw_name)
                if not norm_name:
                    continue

                services = item.get("services") or []
                products = item.get("products") or []
                category = item.get("category") or industry["name"]
                snippet = item.get("description") or ""
                if request.search_terms and "solar" not in industry["name"].lower() and not is_demo:
                    terms = [w for w in re.findall(r"[a-z0-9]+", request.search_terms.lower()) if len(w) > 2]
                    evidence = (item.get("title", "") + " " + snippet + " " + (domain or "")).lower()
                    if terms and not all(word in evidence for word in terms):
                        continue
                    if not is_local and terms:
                        # Articles and delivery sites frequently mention a
                        # brand but aren't the brand's own website.
                        compact_domain = re.sub(r"[^a-z0-9]", "", domain or "")
                        if not all(word in compact_domain for word in terms):
                            continue
                if "solar" in industry["name"].lower() and not is_demo:
                    evidence = (item.get("title", "") + " " + snippet + " " + (domain or "")).lower()
                    title = item.get("title", "")
                    if not domain or not re.search(r"\b(solar|photovoltaic)\b", evidence):
                        continue
                    if re.search(r"\b(association|industry body|industry association)\b", evidence):
                        continue
                    brand_words = []
                    if request.search_terms:
                        focus = [w for w in re.findall(r"[a-z0-9]+", request.search_terms.lower())
                                 if len(w) > 2 and w not in {"solar", "panel", "panels", "brand", "brands", "india", "manufacturer", "manufacturers"}]
                        technologies = {"topcon", "perc", "monocrystalline", "polycrystalline", "bifacial", "heterojunction", "rooftop", "photovoltaic", "module", "modules", "cells", "watt", "wattage"}
                        brand_words = [word for word in focus if word not in technologies and not word.isdigit()]
                        product_words = [word for word in focus if word not in brand_words]
                        domain_parts = domain.lower().split(".")
                        suffix_parts = 3 if len(domain_parts) >= 3 and domain_parts[-2] in {"co", "com", "org", "net"} and len(domain_parts[-1]) == 2 else 2
                        domain_compact = re.sub(r"[^a-z0-9]", "", ".".join(domain_parts[-suffix_parts:]))
                        if brand_words and not all(word in domain_compact for word in brand_words):
                            continue
                        if product_words and not all(re.search(r"\b" + re.escape(word) + r"\b", evidence) for word in product_words):
                            continue
                    if re.search(r"\b(top\s*\d+|best\s*\d+|list of|companies in india|manufacturers in india\s*\d|ranked by|\d{4}\s*guide|dealers? in|installers? in)\b", title, re.I):
                        continue
                    if re.search(r"\b(installer|installation|dealer|distributor|supplier)\b", evidence) and not re.search(r"\bmanufactur\w*\b", evidence):
                        continue
                    domain_name = domain.split('.')[0].replace('-', '')
                    title_compact = re.sub(r'[^a-z0-9]', '', title.lower())
                    if not re.search(r"\b(manufactur\w*|produces? solar|solar module production)\b", evidence) and domain_name not in title_compact and not brand_words:
                        continue
                    category = "Solar manufacturer candidate"
                    parts = re.split(r'\s+(?:\||[-–—:])\s+', title)
                    branded = [p.strip() for p in parts if domain_name in re.sub(r'[^a-z0-9]', '', p.lower())]
                    raw_name = (min(branded, key=len) if branded else domain.split('.')[0].replace('-', ' ').title())[:120]
                    norm_name = normalize_business_name(raw_name)
                rank = item.get("position")

                existing = _find_duplicate_business(conn, domain, norm_name, industry["id"], location["id"])
                if existing:
                    biz_id = existing["id"]
                    q_dedup += 1
                    deduplicated_count += 1
                    # Enrich missing fields without overwriting manual curated values
                    existing_services = json.loads(existing.get("services_json") or "[]")
                    merged_services = list(dict.fromkeys(existing_services + services))
                    existing_products = json.loads(existing.get("products_json") or "[]")
                    merged_products = list(dict.fromkeys(existing_products + products))
                    c.execute(
                        """UPDATE businesses
                           SET last_collected_at = ?,
                               updated_at = ?,
                               website_url = COALESCE(website_url, ?),
                               description = COALESCE(description, ?),
                               category = CASE WHEN ? = 'Solar manufacturer candidate' THEN ? ELSE category END,
                               services_json = ?,
                               products_json = ?
                           WHERE id = ?""",
                        (
                            now,
                            now,
                            link or None,
                            snippet or None,
                            category, category,
                            json.dumps(merged_services),
                            json.dumps(merged_products),
                            biz_id,
                        ),
                    )
                else:
                    q_created += 1
                    created_count += 1
                    c.execute(
                        """INSERT INTO businesses
                           (name, normalized_name, domain, normalized_domain, website_url, address,
                            industry_id, location_id, description, category, services_json, products_json,
                            is_manual, is_demo, data_source_id, first_seen_at, last_collected_at,
                            created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)""",
                        (
                            raw_name,
                            norm_name,
                            domain,
                            domain,
                            link or (f"https://{domain}/" if domain else None),
                            item.get("address"),
                            industry["id"],
                            location["id"],
                            snippet or None,
                            category,
                            json.dumps(services),
                            json.dumps(products),
                            is_demo,
                            ds_id,
                            now,
                            now,
                            now,
                            now,
                        ),
                    )
                    biz_id = c.lastrowid

                if biz_id not in discovered_ids:
                    discovered_ids.append(biz_id)
                if biz_id not in query_biz_ids:
                    query_biz_ids.append(biz_id)

                # Upsert tracked keyword
                if not is_local:
                    c.execute(
                        """INSERT OR IGNORE INTO business_keywords
                           (business_id, industry_id, location_id, keyword, intent, active, created_at)
                           VALUES (?, ?, ?, ?, 'discovery', 1, ?)""",
                        (biz_id, industry["id"], location["id"], query, now),
                    )
                kw_row = c.execute(
                    """SELECT id FROM business_keywords
                       WHERE business_id = ? AND industry_id = ? AND location_id = ? AND keyword = ?""",
                    (biz_id, industry["id"], location["id"], query),
                ).fetchone() if not is_local else None
                keyword_id = kw_row["id"] if kw_row else None

                vis_score = None if is_local else compute_visibility_score(rank)
                c.execute(
                    """INSERT INTO serp_snapshots
                       (collection_job_id, business_id, keyword_id, query, industry_id, location_id,
                        rank_position, visibility_score, url, title, snippet, serp_features_json,
                        raw_results_json, data_source_id, is_demo, observed_at, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        job_id,
                        biz_id,
                        keyword_id,
                        query,
                        industry["id"],
                        location["id"],
                        rank,
                        vis_score,
                        link,
                        item.get("title"),
                        snippet,
                        json.dumps({"organic_count": len(serp_res.get("organic_results", [])), "result_type": "local" if is_local else "organic"}),
                        json.dumps(item),
                        ds_id,
                        is_demo,
                        serp_res.get("collected_at") or now,
                        now,
                    ),
                )
                snapshot_count += 1

                # Extract observed price ONLY when genuinely present
                # Generic search snippets do not establish the product, unit or
                # whether a quoted price belongs to this brand.
                price_info = item.get("observed_price") if is_demo else None
                if price_info and price_info.get("amount"):
                    c.execute(
                        """INSERT INTO price_observations
                           (business_id, item_name, item_type, price_amount, currency,
                            source_url, source_name, data_source_id, is_demo, is_reliable, observed_at, created_at)
                           VALUES (?, ?, 'service', ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                        (
                            biz_id,
                            price_info.get("item_name") or "Listed service",
                            float(price_info["amount"]),
                            price_info.get("currency", "INR"),
                            link or None,
                            "Demo SERP Snippet" if is_demo else f"SERP ({used_provider})",
                            ds_id,
                            is_demo,
                            serp_res.get("collected_at") or now,
                            now,
                        ),
                    )

                # Extract rating/reviews ONLY when genuinely present
                rating = item.get("rating")
                reviews_count = item.get("reviews_count")
                if rating is None:
                    rating, parsed_reviews = _extract_rating_from_text(snippet)
                    if reviews_count is None:
                        reviews_count = parsed_reviews
                if rating is not None:
                    c.execute(
                        """INSERT INTO review_observations
                           (business_id, rating, review_count, scale_max, source_name,
                            source_url, data_source_id, is_demo, observed_at, created_at)
                           VALUES (?, ?, ?, 5.0, ?, ?, ?, ?, ?, ?)""",
                        (
                            biz_id,
                            float(rating),
                            int(reviews_count) if reviews_count is not None else None,
                            "Demo SERP Snippet" if is_demo else f"SERP ({used_provider})",
                            link or None,
                            ds_id,
                            is_demo,
                            serp_res.get("collected_at") or now,
                            now,
                        ),
                    )

                if is_demo and request.seed_demo_history:
                    _seed_demo_history_for_business(
                        conn=conn,
                        business_id=biz_id,
                        keyword_id=keyword_id,
                        query=query,
                        industry_id=industry["id"],
                        location_id=location["id"],
                        base_rank=rank or 5,
                        url=link,
                        title=item.get("title"),
                        data_source_id=ds_id,
                        price_info=price_info,
                    )

            # A tracked brand missing from this successful result page is an
            # observation too. Without it, old ranks look current forever.
            tracked = c.execute(
                """SELECT bk.id AS keyword_id, bk.business_id, b.normalized_domain FROM business_keywords bk
                   JOIN businesses b ON b.id = bk.business_id
                   WHERE bk.industry_id = ? AND bk.location_id = ? AND bk.keyword = ? AND bk.active = 1""",
                (industry["id"], location["id"], query),
            ).fetchall()
            for previous in tracked:
                if previous["business_id"] in query_biz_ids:
                    continue
                # Classification may reject a changed title even though the
                # previously tracked domain still appears in the SERP.
                present = next((item for item in serp_res.get("organic_results", [])
                                if previous["normalized_domain"] and normalize_domain(item.get("domain") or item.get("link")) == previous["normalized_domain"]), None)
                position = present.get("position") if present else None
                c.execute(
                    """INSERT INTO serp_snapshots
                       (collection_job_id, business_id, keyword_id, query, industry_id, location_id,
                        rank_position, visibility_score, url, title, snippet, serp_features_json, raw_results_json,
                        data_source_id, is_demo, observed_at, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (job_id, previous["business_id"], previous["keyword_id"], query, industry["id"],
                     location["id"], position, compute_visibility_score(position), present.get("link") if present else None,
                     present.get("title") if present else None, present.get("description") if present else "Not found in returned organic results",
                     json.dumps({"organic_count": len(serp_res.get("organic_results", []))}), json.dumps(present or {}),
                     ds_id, is_demo, serp_res.get("collected_at") or now, now),
                )
                snapshot_count += 1

            # Record competitor co-occurrence relationships
            for i, b1 in enumerate(query_biz_ids):
                for b2 in query_biz_ids[i + 1 :]:
                    for pair in ((b1, b2), (b2, b1)):
                        c.execute(
                            """INSERT INTO competitors
                               (business_id, competitor_business_id, relationship_type, overlap_score, discovered_via_keyword, created_at)
                               VALUES (?, ?, 'serp_co_occurrence', 1.0, ?, ?)
                               ON CONFLICT(business_id, competitor_business_id) DO UPDATE SET
                               overlap_score = MIN(10.0, competitors.overlap_score + 0.5)""",
                            (pair[0], pair[1], query, now),
                        )

            c.execute(
                """UPDATE collection_jobs
                   SET status = 'completed', items_found = ?, deduplicated_count = ?, completed_at = ?
                   WHERE id = ?""",
                (len(query_biz_ids), q_dedup, utc_now_iso(), job_id),
            )
            conn.commit()
        finally:
            conn.close()

    businesses = get_businesses(industry_id=industry["id"], location_id=location["id"],
                                business_ids=discovered_ids, limit=max(len(discovered_ids), 1))
    return {
        "industry": industry,
        "location": location,
        "queries_executed": queries,
        "provider": used_provider,
        "is_demo": used_demo,
        "collection_job_ids": job_ids,
        "new_businesses_created": created_count,
        "deduplicated_matches": deduplicated_count,
        "snapshots_recorded": snapshot_count,
        "errors": errors,
        "businesses": [b for b in businesses if b["id"] in discovered_ids],
    }


def add_manual_business(payload: ManualBusinessCreate) -> Tuple[Dict[str, Any], bool]:
    """Create or deduplicate a manually entered business."""
    conn = get_db_connection()
    try:
        industry = _get_or_create_industry(conn, payload.industry)
        location = _get_or_create_location(conn, payload.location)
        domain = normalize_domain(payload.website_url)
        norm_name = normalize_business_name(payload.name)
        existing = _find_duplicate_business(conn, domain, norm_name, industry["id"], location["id"])
        now = utc_now_iso()
        ds_id = _get_data_source_id(conn, "manual_entry")
        c = conn.cursor()

        if existing:
            biz_id = existing["id"]
            c.execute(
                """UPDATE businesses
                   SET website_url = COALESCE(?, website_url),
                       description = COALESCE(?, description),
                       category = COALESCE(?, category),
                       address = COALESCE(?, address),
                       phone = COALESCE(?, phone),
                       updated_at = ?
                   WHERE id = ?""",
                (
                    payload.website_url,
                    payload.description,
                    payload.category,
                    payload.address,
                    payload.phone,
                    now,
                    biz_id,
                ),
            )
            conn.commit()
            return (get_business_by_id(biz_id), True)

        c.execute(
            """INSERT INTO businesses
               (name, normalized_name, domain, normalized_domain, website_url,
                industry_id, location_id, address, phone, description, category,
                services_json, products_json, is_manual, is_demo, data_source_id,
                first_seen_at, last_collected_at, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?, ?, ?, ?)""",
            (
                payload.name.strip(),
                norm_name,
                domain,
                domain,
                payload.website_url,
                industry["id"],
                location["id"],
                payload.address,
                payload.phone,
                payload.description,
                payload.category or industry["name"],
                json.dumps(payload.services),
                json.dumps(payload.products),
                ds_id,
                now,
                now,
                now,
                now,
            ),
        )
        biz_id = c.lastrowid

        if payload.initial_price_amount is not None:
            c.execute(
                """INSERT INTO price_observations
                   (business_id, item_name, item_type, price_amount, currency, source_url,
                    source_name, data_source_id, is_demo, is_reliable, observed_at, created_at)
                   VALUES (?, ?, 'service', ?, ?, ?, 'Manual Entry', ?, 0, 1, ?, ?)""",
                (
                    biz_id,
                    payload.initial_price_item or "Primary offering",
                    payload.initial_price_amount,
                    payload.initial_price_currency,
                    payload.website_url,
                    ds_id,
                    now,
                    now,
                ),
            )

        if payload.initial_rating is not None:
            c.execute(
                """INSERT INTO review_observations
                   (business_id, rating, review_count, scale_max, source_name, source_url,
                    data_source_id, is_demo, observed_at, created_at)
                   VALUES (?, ?, ?, 5.0, 'Manual Entry', ?, ?, 0, ?, ?)""",
                (
                    biz_id,
                    payload.initial_rating,
                    payload.initial_review_count,
                    payload.website_url,
                    ds_id,
                    now,
                    now,
                ),
            )

        c.execute(
            """INSERT INTO collection_jobs
               (job_type, industry_id, location_id, business_id, query_text, provider, is_demo,
                status, items_found, deduplicated_count, started_at, completed_at, created_at)
               VALUES ('manual_business', ?, ?, ?, ?, 'manual_entry', 0, 'completed', 1, 0, ?, ?, ?)""",
            (industry["id"], location["id"], biz_id, payload.name.strip(), now, now, now),
        )
        conn.commit()
        return (get_business_by_id(biz_id), False)
    finally:
        conn.close()


def _hydrate_business_row(conn, row) -> Dict[str, Any]:
    b = dict(row)
    b["services"] = json.loads(b.pop("services_json", "[]") or "[]")
    b["products"] = json.loads(b.pop("products_json", "[]") or "[]")
    b["is_manual"] = bool(b.get("is_manual"))
    b["is_demo"] = bool(b.get("is_demo"))

    latest_snap = conn.execute(
        """SELECT rank_position, visibility_score, observed_at, query, is_demo
           FROM serp_snapshots WHERE business_id = ?
           ORDER BY observed_at DESC, id DESC LIMIT 1""",
        (b["id"],),
    ).fetchone()
    b["latest_rank"] = latest_snap["rank_position"] if latest_snap else None
    b["latest_visibility"] = latest_snap["visibility_score"] if latest_snap else None
    b["latest_snapshot_at"] = latest_snap["observed_at"] if latest_snap else None
    b["latest_query"] = latest_snap["query"] if latest_snap else None

    avg_price_row = conn.execute(
        """SELECT AVG(price_amount) as avg_price, COUNT(*) as cnt, MAX(currency) as currency
           FROM price_observations WHERE business_id = ?""",
        (b["id"],),
    ).fetchone()
    b["average_price"] = round(avg_price_row["avg_price"], 2) if avg_price_row and avg_price_row["avg_price"] is not None else None
    if "solar" in (b.get("industry_name") or "").lower():
        b["average_price"] = None
    b["price_currency"] = avg_price_row["currency"] if avg_price_row else None

    latest_rev = conn.execute(
        """SELECT rating, review_count, observed_at
           FROM review_observations WHERE business_id = ?
           ORDER BY observed_at DESC, id DESC LIMIT 1""",
        (b["id"],),
    ).fetchone()
    b["latest_rating"] = latest_rev["rating"] if latest_rev else None
    b["latest_review_count"] = latest_rev["review_count"] if latest_rev else None
    return b


def get_businesses(
    industry_id: Optional[int] = None,
    location_id: Optional[int] = None,
    search: Optional[str] = None,
    limit: int = 100,
    business_ids: Optional[List[int]] = None,
) -> List[Dict[str, Any]]:
    if business_ids is not None and not business_ids:
        return []
    conn = get_db_connection()
    try:
        query = """
            SELECT b.*,
                   i.name as industry_name, i.slug as industry_slug,
                   l.name as location_name, l.city as city, l.country_code as country_code,
                   ds.name as data_source_name, ds.code as data_source_code
            FROM businesses b
            JOIN industries i ON b.industry_id = i.id
            JOIN locations l ON b.location_id = l.id
            LEFT JOIN data_sources ds ON b.data_source_id = ds.id
            WHERE 1=1
        """
        params: List[Any] = []
        if business_ids is not None:
            query += " AND b.id IN (" + ",".join("?" for _ in business_ids) + ")"
            params.extend(business_ids)
        if industry_id:
            query += " AND b.industry_id = ?"
            params.append(industry_id)
        if location_id:
            query += " AND b.location_id = ?"
            params.append(location_id)
        if search:
            like = f"%{search.strip()}%"
            query += " AND (b.name LIKE ? OR b.domain LIKE ? OR b.category LIKE ? OR i.name LIKE ? OR l.city LIKE ?)"
            params.extend([like, like, like, like, like])
        query += " AND (lower(i.name) NOT LIKE '%solar%' OR b.category = 'Solar manufacturer candidate' OR b.is_manual = 1 OR b.is_demo = 1)"
        query += " AND (b.is_manual = 1 OR b.normalized_domain IS NULL OR b.normalized_domain NOT IN ('flipkart.com', 'amazon.in', 'amazon.com', 'exportersindia.com', 'enfsolar.com'))"
        query += " ORDER BY b.last_collected_at DESC, b.id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, tuple(params)).fetchall()
        return [_hydrate_business_row(conn, r) for r in rows]
    finally:
        conn.close()


def get_business_by_id(business_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        row = conn.execute(
            """
            SELECT b.*,
                   i.name as industry_name, i.slug as industry_slug,
                   l.name as location_name, l.city as city, l.country as country, l.country_code as country_code,
                   l.gl as gl, l.hl as hl,
                   ds.name as data_source_name, ds.code as data_source_code
            FROM businesses b
            JOIN industries i ON b.industry_id = i.id
            JOIN locations l ON b.location_id = l.id
            LEFT JOIN data_sources ds ON b.data_source_id = ds.id
            WHERE b.id = ?
            """,
            (business_id,),
        ).fetchone()
        if not row:
            return None
        biz = _hydrate_business_row(conn, row)
        comp_rows = conn.execute(
            """
            SELECT c.relationship_type, c.overlap_score, c.discovered_via_keyword,
                   cb.id, cb.name, cb.domain, cb.website_url, cb.is_demo
            FROM competitors c
            JOIN businesses cb ON c.competitor_business_id = cb.id
            WHERE c.business_id = ?
            ORDER BY c.overlap_score DESC, cb.id ASC
            """,
            (business_id,),
        ).fetchall()
        biz["competitors"] = [dict(r) for r in comp_rows]
        return biz
    finally:
        conn.close()


async def collect_business_snapshot(business_id: int, keyword_override: Optional[str] = None) -> Dict[str, Any]:
    """Collect a fresh SERP snapshot for an individual business (for Layer 2 longitudinal tracking)."""
    biz = get_business_by_id(business_id)
    if not biz:
        raise ValueError("Business not found")

    with get_db_connection() as lookup:
        previous = lookup.execute(
            "SELECT query FROM serp_snapshots WHERE business_id = ? ORDER BY observed_at DESC, id DESC LIMIT 1",
            (business_id,),
        ).fetchone()
    query = ((keyword_override or "").strip() or (previous["query"] if previous else None)
             or f"best {biz['industry_name'].split('&')[0].strip()} in {biz['city']}")
    serp_res = await execute_serp_search(
        query=query,
        industry_slug=biz["industry_slug"],
        industry_name=biz["industry_name"],
        city=biz["city"],
        country_code=biz["country_code"],
        gl=biz["gl"],
        hl=biz["hl"],
        location_name=biz["location_name"],
    )

    is_demo = 1 if serp_res.get("is_demo") else 0
    provider = serp_res["provider"]
    now = utc_now_iso()
    conn = get_db_connection()
    try:
        c = conn.cursor()
        ds_id = _get_data_source_id(conn, provider)
        matched_item = None
        for item in serp_res.get("organic_results", []):
            item_domain = normalize_domain(item.get("domain") or item.get("link"))
            item_name = normalize_business_name(item.get("business_name") or item.get("title", ""))
            if (biz["normalized_domain"] and item_domain == biz["normalized_domain"]) or (
                item_name == biz["normalized_name"]
            ):
                matched_item = item
                break

        rank = matched_item.get("position") if matched_item else None
        vis = compute_visibility_score(rank)

        c.execute(
            """INSERT INTO collection_jobs
               (job_type, industry_id, location_id, business_id, query_text, provider, is_demo,
                status, items_found, deduplicated_count, started_at, completed_at, created_at)
               VALUES ('snapshot_refresh', ?, ?, ?, ?, ?, ?, 'completed', ?, 0, ?, ?, ?)""",
            (biz["industry_id"], biz["location_id"], business_id, query, provider, is_demo, int(bool(matched_item)), now, now, now),
        )
        job_id = c.lastrowid

        c.execute(
            """INSERT INTO serp_snapshots
               (collection_job_id, business_id, keyword_id, query, industry_id, location_id,
                rank_position, visibility_score, url, title, snippet, serp_features_json,
                raw_results_json, data_source_id, is_demo, observed_at, created_at)
               VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, '{}', ?, ?, ?, ?, ?)""",
            (
                job_id,
                business_id,
                query,
                biz["industry_id"],
                biz["location_id"],
                rank,
                vis,
                matched_item.get("link") if matched_item else biz["website_url"],
                matched_item.get("title") if matched_item else biz["name"],
                matched_item.get("description") if matched_item else "Business not found in top SERP page",
                json.dumps(matched_item or {}),
                ds_id,
                is_demo,
                serp_res.get("collected_at") or now,
                now,
            ),
        )
        snap_id = c.lastrowid
        c.execute("UPDATE businesses SET last_collected_at = ?, updated_at = ? WHERE id = ?", (now, now, business_id))
        conn.commit()
        return {
            "snapshot_id": snap_id,
            "collection_job_id": job_id,
            "business_id": business_id,
            "query": query,
            "rank_position": rank,
            "visibility_score": vis,
            "provider": provider,
            "is_demo": bool(is_demo),
            "observed_at": serp_res.get("collected_at") or now,
        }
    finally:
        conn.close()
