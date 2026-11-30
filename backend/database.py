"""
MarketIQ database layer.
Reuses and extends Rankenberry's SQLite schema with WAL mode, foreign keys,
and a PostgreSQL-ready relational design.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, List, Optional

from dateutil import parser
from fastapi import HTTPException

from config import settings
from services import fetch_search_volume

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = settings.sqlite_path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    target_path = db_path or settings.sqlite_path
    conn = sqlite3.connect(target_path, check_same_thread=False, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def db_session(db_path: Optional[str] = None):
    conn = get_db_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SEED_INDUSTRIES = [
    (
        "restaurants",
        "Restaurants & Dining",
        "Local dining, cafes, cloud kitchens, and hospitality food services.",
        ["best restaurants", "family dining menu prices", "top rated cafes"],
    ),
    (
        "hotels",
        "Hotels & Hospitality",
        "Boutique hotels, resorts, business stays, and guest accommodations.",
        ["best hotels", "boutique hotel room rates", "luxury resorts"],
    ),
    (
        "education",
        "Education & Coaching",
        "Universities, coaching institutes, test prep centers, and edtech academies.",
        ["best coaching institutes", "course fees and reviews", "top schools"],
    ),
    (
        "healthcare",
        "Healthcare & Clinics",
        "Hospitals, specialty clinics, diagnostics centers, and dental practices.",
        ["best hospitals and clinics", "consultation fees", "diagnostic center"],
    ),
    (
        "real-estate",
        "Real Estate",
        "Residential builders, property consultants, commercial leasing, and agencies.",
        ["top real estate developers", "property prices per sqft", "real estate agents"],
    ),
    (
        "retail",
        "Retail & E-Commerce",
        "Local retail stores, specialty boutiques, electronics, and omnichannel brands.",
        ["best retail stores", "product pricing comparison", "top shopping outlets"],
    ),
    (
        "fitness",
        "Fitness & Wellness",
        "Gyms, yoga studios, spas, and preventive wellness centers.",
        ["best gyms and fitness studios", "membership fees", "wellness centers"],
    ),
    (
        "legal-finance",
        "Legal & Financial Services",
        "Accounting firms, tax advisors, wealth managers, and law practices.",
        ["top accounting and tax firms", "advisory fees", "corporate law firms"],
    ),
]

SEED_LOCATIONS = [
    ("Jaipur, India", "Jaipur", "Rajasthan", "India", "IN", "in", "en", 26.9124, 75.7873),
    ("Delhi, India", "Delhi", "Delhi", "India", "IN", "in", "en", 28.6139, 77.2090),
    ("Mumbai, India", "Mumbai", "Maharashtra", "India", "IN", "in", "en", 19.0760, 72.8777),
    ("Bengaluru, India", "Bengaluru", "Karnataka", "India", "IN", "in", "en", 12.9716, 77.5946),
    ("Pune, India", "Pune", "Maharashtra", "India", "IN", "in", "en", 18.5204, 73.8567),
    ("Hyderabad, India", "Hyderabad", "Telangana", "India", "IN", "in", "en", 17.3850, 78.4867),
    ("New York, United States", "New York", "NY", "United States", "US", "us", "en", 40.7128, -74.0060),
    ("London, United Kingdom", "London", "England", "United Kingdom", "GB", "uk", "en", 51.5072, -0.1276),
    ("Austin, United States", "Austin", "TX", "United States", "US", "us", "en", 30.2672, -97.7431),
    ("Singapore", "Singapore", "Singapore", "Singapore", "SG", "sg", "en", 1.3521, 103.8198),
]

SEED_DATA_SOURCES = [
    ("spaceserp", "SpaceSERP Google Search API", "serp", "https://api.spaceserp.com/google/search", 0, "configured"),
    ("scrapingdog", "Scrapingdog Google Search API", "serp", "https://api.scrapingdog.com/google", 0, "configured"),
    ("serper", "Serper.dev Google Search API", "serp", "https://google.serper.dev/search", 0, "configured"),
    ("serpapi", "SerpApi Google Search", "serp", "https://serpapi.com/search.json", 0, "configured"),
    ("demo_serp", "MarketIQ Demo SERP Simulator", "serp_demo", "internal://demo-serp", 1, "active"),
    ("manual_entry", "Manual User Entry", "manual", "internal://manual", 0, "active"),
    ("openalex", "OpenAlex Scholarly Works API", "research", "https://api.openalex.org/works", 0, "active"),
    ("semantic_scholar", "Semantic Scholar Academic Graph", "research", "https://api.semanticscholar.org/graph/v1", 0, "active"),
    ("llm_external", "External LLM Provider", "ai", "external://llm", 0, "configured"),
    ("demo_rule_engine", "MarketIQ Deterministic Evidence Analyzer (Demo)", "ai_demo", "internal://demo-ai", 1, "active"),
]


def init_db(db_path: Optional[str] = None) -> None:
    """Initialize all legacy Rankenberry tables and MarketIQ tables idempotently."""
    conn = get_db_connection(db_path)
    c = conn.cursor()

    # ------------------------------------------------------------------
    # Legacy Rankenberry tables (preserved for backwards compatibility)
    # ------------------------------------------------------------------
    c.execute(
        """CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            email TEXT,
            created_at TEXT
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            domain TEXT NOT NULL,
            branded_terms TEXT,
            conversion_rate REAL,
            conversion_value REAL,
            active INTEGER DEFAULT 1,
            user_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER,
            keyword TEXT NOT NULL,
            active INTEGER DEFAULT 1,
            search_volume INTEGER DEFAULT 0,
            last_volume_update TEXT,
            FOREIGN KEY (project_id) REFERENCES projects (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS serp_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword_id INTEGER,
            date TEXT NOT NULL,
            rank INTEGER,
            full_data TEXT,
            search_volume INTEGER,
            FOREIGN KEY (keyword_id) REFERENCES keywords (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS keyword_tags (
            keyword_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (keyword_id, tag_id),
            FOREIGN KEY (keyword_id) REFERENCES keywords (id),
            FOREIGN KEY (tag_id) REFERENCES tags (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS scheduled_pulls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER,
            tag_id INTEGER,
            frequency TEXT NOT NULL,
            last_run TEXT,
            next_pull TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects (id),
            FOREIGN KEY (tag_id) REFERENCES tags (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS gsc_domains (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            domain TEXT NOT NULL,
            project_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (project_id) REFERENCES projects (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS gsc_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            keyword_id INTEGER,
            date TEXT NOT NULL,
            clicks INTEGER,
            impressions INTEGER,
            ctr REAL,
            position REAL,
            query TEXT,
            page TEXT,
            FOREIGN KEY (keyword_id) REFERENCES keywords (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS gsc_credentials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER UNIQUE,
            credentials TEXT,
            FOREIGN KEY (project_id) REFERENCES projects (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS ctr_cache (
            project_id INTEGER PRIMARY KEY,
            avg_ctr_per_position TEXT NOT NULL,
            last_updated TEXT NOT NULL,
            date_range_start TEXT NOT NULL,
            date_range_end TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects (id)
        )"""
    )

    # ------------------------------------------------------------------
    # MarketIQ Business Intelligence Tables
    # ------------------------------------------------------------------
    c.execute(
        """CREATE TABLE IF NOT EXISTS industries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            description TEXT,
            default_keywords_json TEXT DEFAULT '[]',
            created_at TEXT NOT NULL
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            state TEXT,
            country TEXT NOT NULL,
            country_code TEXT DEFAULT 'IN',
            gl TEXT DEFAULT 'in',
            hl TEXT DEFAULT 'en',
            latitude REAL,
            longitude REAL,
            created_at TEXT NOT NULL
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS data_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            source_type TEXT NOT NULL,
            provider_url TEXT,
            is_demo INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS collection_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_type TEXT NOT NULL,
            industry_id INTEGER,
            location_id INTEGER,
            business_id INTEGER,
            query_text TEXT,
            provider TEXT NOT NULL,
            is_demo INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            items_found INTEGER DEFAULT 0,
            deduplicated_count INTEGER DEFAULT 0,
            error_message TEXT,
            metadata_json TEXT DEFAULT '{}',
            started_at TEXT NOT NULL,
            completed_at TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (industry_id) REFERENCES industries (id),
            FOREIGN KEY (location_id) REFERENCES locations (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS businesses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            normalized_name TEXT NOT NULL,
            domain TEXT,
            normalized_domain TEXT,
            website_url TEXT,
            industry_id INTEGER NOT NULL,
            location_id INTEGER NOT NULL,
            address TEXT,
            phone TEXT,
            description TEXT,
            category TEXT,
            services_json TEXT DEFAULT '[]',
            products_json TEXT DEFAULT '[]',
            is_manual INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            data_source_id INTEGER,
            first_seen_at TEXT NOT NULL,
            last_collected_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (industry_id) REFERENCES industries (id),
            FOREIGN KEY (location_id) REFERENCES locations (id),
            FOREIGN KEY (data_source_id) REFERENCES data_sources (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS competitors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            competitor_business_id INTEGER NOT NULL,
            relationship_type TEXT DEFAULT 'serp_co_occurrence',
            overlap_score REAL DEFAULT 0.0,
            discovered_via_keyword TEXT,
            created_at TEXT NOT NULL,
            UNIQUE (business_id, competitor_business_id),
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE,
            FOREIGN KEY (competitor_business_id) REFERENCES businesses (id) ON DELETE CASCADE
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS business_keywords (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER,
            industry_id INTEGER NOT NULL,
            location_id INTEGER NOT NULL,
            keyword TEXT NOT NULL,
            intent TEXT DEFAULT 'commercial',
            active INTEGER NOT NULL DEFAULT 1,
            search_volume INTEGER,
            created_at TEXT NOT NULL,
            UNIQUE (business_id, industry_id, location_id, keyword),
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE,
            FOREIGN KEY (industry_id) REFERENCES industries (id),
            FOREIGN KEY (location_id) REFERENCES locations (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS serp_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            collection_job_id INTEGER,
            business_id INTEGER NOT NULL,
            keyword_id INTEGER,
            query TEXT NOT NULL,
            industry_id INTEGER NOT NULL,
            location_id INTEGER NOT NULL,
            rank_position INTEGER,
            visibility_score REAL,
            url TEXT,
            title TEXT,
            snippet TEXT,
            serp_features_json TEXT DEFAULT '{}',
            raw_results_json TEXT DEFAULT '{}',
            data_source_id INTEGER,
            is_demo INTEGER NOT NULL DEFAULT 0,
            observed_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (collection_job_id) REFERENCES collection_jobs (id),
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE,
            FOREIGN KEY (keyword_id) REFERENCES business_keywords (id) ON DELETE SET NULL,
            FOREIGN KEY (industry_id) REFERENCES industries (id),
            FOREIGN KEY (location_id) REFERENCES locations (id),
            FOREIGN KEY (data_source_id) REFERENCES data_sources (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS price_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            item_type TEXT DEFAULT 'service',
            price_amount REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'INR',
            price_unit TEXT,
            source_url TEXT,
            source_name TEXT NOT NULL,
            data_source_id INTEGER,
            is_demo INTEGER NOT NULL DEFAULT 0,
            is_reliable INTEGER NOT NULL DEFAULT 1,
            observed_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE,
            FOREIGN KEY (data_source_id) REFERENCES data_sources (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS review_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            rating REAL NOT NULL,
            review_count INTEGER,
            scale_max REAL NOT NULL DEFAULT 5.0,
            sentiment_summary TEXT,
            source_name TEXT NOT NULL,
            source_url TEXT,
            data_source_id INTEGER,
            is_demo INTEGER NOT NULL DEFAULT 0,
            observed_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE,
            FOREIGN KEY (data_source_id) REFERENCES data_sources (id)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS ai_analyses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            prompt_summary TEXT,
            is_demo INTEGER NOT NULL DEFAULT 0,
            verified_facts_json TEXT NOT NULL DEFAULT '[]',
            statistical_findings_json TEXT NOT NULL DEFAULT '[]',
            ai_interpretations_json TEXT NOT NULL DEFAULT '[]',
            uncertain_predictions_json TEXT NOT NULL DEFAULT '[]',
            recommendations_json TEXT NOT NULL DEFAULT '[]',
            competitor_comparison_json TEXT NOT NULL DEFAULT '{}',
            evidence_snapshot_ids_json TEXT NOT NULL DEFAULT '[]',
            raw_response TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS research_papers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id TEXT NOT NULL,
            source_api TEXT NOT NULL,
            title TEXT NOT NULL,
            authors_json TEXT NOT NULL DEFAULT '[]',
            publication_year INTEGER,
            venue TEXT,
            doi TEXT,
            url TEXT,
            abstract TEXT,
            citation_count INTEGER,
            concepts_json TEXT NOT NULL DEFAULT '[]',
            fetched_at TEXT NOT NULL,
            UNIQUE (external_id, source_api)
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS research_findings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_id INTEGER NOT NULL,
            paper_id INTEGER NOT NULL,
            relevance_score REAL NOT NULL DEFAULT 0.0,
            extracted_finding TEXT NOT NULL,
            marketiq_comparison TEXT NOT NULL,
            evidence_recommendation TEXT NOT NULL,
            citation_text TEXT NOT NULL,
            support_level TEXT NOT NULL DEFAULT 'contextual_alignment',
            created_at TEXT NOT NULL,
            FOREIGN KEY (business_id) REFERENCES businesses (id) ON DELETE CASCADE,
            FOREIGN KEY (paper_id) REFERENCES research_papers (id) ON DELETE CASCADE
        )"""
    )
    c.execute(
        """CREATE TABLE IF NOT EXISTS scheduled_marketiq_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            industry_id INTEGER NOT NULL,
            location_id INTEGER NOT NULL,
            search_terms TEXT,
            frequency TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            last_run TEXT,
            next_run TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (industry_id) REFERENCES industries (id),
            FOREIGN KEY (location_id) REFERENCES locations (id)
        )"""
    )

    # Indexes
    c.execute("CREATE INDEX IF NOT EXISTS idx_gsc_data_keyword_id_date ON gsc_data (keyword_id, date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_serp_data_keyword_id_date ON serp_data (keyword_id, date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_keywords_project_id ON keywords (project_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_projects_user_id ON projects (user_id)")

    c.execute("CREATE INDEX IF NOT EXISTS idx_businesses_industry_loc ON businesses (industry_id, location_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_businesses_norm_domain ON businesses (normalized_domain, industry_id, location_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_businesses_norm_name ON businesses (normalized_name, industry_id, location_id)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_biz_obs ON serp_snapshots (business_id, observed_at)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_prices_biz_obs ON price_observations (business_id, observed_at)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_reviews_biz_obs ON review_observations (business_id, observed_at)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_created ON collection_jobs (created_at DESC)")

    now = utc_now_iso()
    for slug, name, desc, kws in SEED_INDUSTRIES:
        c.execute(
            """INSERT OR IGNORE INTO industries (slug, name, description, default_keywords_json, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (slug, name, desc, json.dumps(kws), now),
        )
    for name, city, state, country, cc, gl, hl, lat, lon in SEED_LOCATIONS:
        c.execute(
            """INSERT OR IGNORE INTO locations (name, city, state, country, country_code, gl, hl, latitude, longitude, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, city, state, country, cc, gl, hl, lat, lon, now),
        )
    for code, name, stype, purl, is_demo, status in SEED_DATA_SOURCES:
        c.execute(
            """INSERT OR IGNORE INTO data_sources (code, name, source_type, provider_url, is_demo, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (code, name, stype, purl, is_demo, status, now),
        )

    # Seed default user for legacy Rankenberry compatibility if absent
    c.execute(
        "INSERT OR IGNORE INTO users (id, username, email, created_at) VALUES (1, 'default_user', 'admin@marketiq.local', ?)",
        (now,),
    )

    conn.commit()
    conn.close()


# ----------------------------------------------------------------------
# Legacy Rankenberry DB helpers (fixed to use DB_PATH consistently)
# ----------------------------------------------------------------------
def add_project(name, domain, branded_terms, conversion_rate, conversion_value, user_id):
    logging.info(f"Adding project to database: {name}, {domain}, user_id: {user_id}")
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO projects (name, domain, branded_terms, conversion_rate, conversion_value, user_id) VALUES (?, ?, ?, ?, ?, ?)",
            (name, domain, branded_terms, conversion_rate, conversion_value, user_id),
        )
        project_id = c.lastrowid
        conn.commit()
        return project_id
    finally:
        conn.close()


def add_keyword(project_id, keyword):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("INSERT INTO keywords (project_id, keyword, active) VALUES (?, ?, 1)", (project_id, keyword))
        keyword_id = c.lastrowid
        conn.commit()
        return keyword_id
    finally:
        conn.close()


def create_gsc_data_table():
    init_db()


def get_domain_by_id(domain_id: int) -> str:
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT domain FROM gsc_domains WHERE id = ?", (domain_id,))
        domain = c.fetchone()
        if domain:
            return f"https://{domain[0]}"
        raise HTTPException(status_code=404, detail="Domain not found")
    finally:
        conn.close()


def get_projects(user_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id, name, domain, COALESCE(active, 1) as active FROM projects WHERE user_id = ?", (user_id,))
        projects = c.fetchall()
        return [{"id": p[0], "name": p[1], "domain": p[2], "active": bool(p[3])} for p in projects]
    finally:
        conn.close()


async def get_keywords(project_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT * FROM keywords WHERE project_id = ?", (project_id,))
        keywords = c.fetchall()
        return [dict(kw) for kw in keywords]
    finally:
        conn.close()


def get_serp_data(keyword_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT * FROM serp_data WHERE keyword_id = ? ORDER BY date DESC", (keyword_id,))
        return c.fetchall()
    finally:
        conn.close()


def get_all_keywords():
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id, project_id, keyword, COALESCE(active, 1) as active FROM keywords")
        keywords = c.fetchall()
        return [{"id": k[0], "project_id": k[1], "keyword": k[2], "active": bool(k[3])} for k in keywords]
    finally:
        conn.close()


def delete_keyword_by_id(keyword_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM keywords WHERE id = ?", (keyword_id,))
        c.execute("DELETE FROM serp_data WHERE keyword_id = ?", (keyword_id,))
        conn.commit()
    finally:
        conn.close()


def delete_keywords_by_project(project_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM serp_data WHERE keyword_id IN (SELECT id FROM keywords WHERE project_id = ?)", (project_id,))
        c.execute("DELETE FROM keywords WHERE project_id = ?", (project_id,))
        conn.commit()
    finally:
        conn.close()


def add_gsc_domain(user_id, domain, project_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("INSERT INTO gsc_domains (user_id, domain, project_id) VALUES (?, ?, ?)", (user_id, domain, project_id))
        domain_id = c.lastrowid
        conn.commit()
        return domain_id
    finally:
        conn.close()


def get_gsc_domains(user_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id, domain FROM gsc_domains WHERE user_id = ?", (user_id,))
        domains = c.fetchall()
        return [{"id": d[0], "domain": d[1]} for d in domains]
    finally:
        conn.close()


def get_serp_data_within_date_range(project_id, start_date, end_date, tag_id=None):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        query = """
            SELECT s.date, s.rank, s.search_volume, p.domain, s.full_data
            FROM serp_data s
            JOIN keywords k ON s.keyword_id = k.id
            JOIN projects p ON k.project_id = p.id
            WHERE k.project_id = ? AND s.date BETWEEN ? AND ?
        """
        params = [project_id, start_date, end_date]
        if tag_id:
            query += " AND k.id IN (SELECT keyword_id FROM keyword_tags WHERE tag_id = ?)"
            params.append(tag_id)
        cursor.execute(query, tuple(params))
        data = cursor.fetchall()
        return [
            {
                "date": parser.parse(row["date"]).date().isoformat(),
                "rank": row["rank"],
                "search_volume": row["search_volume"],
                "domain": row["domain"],
                "full_data": row["full_data"],
            }
            for row in data
        ]
    finally:
        conn.close()


def get_gsc_credentials_from_db(project_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT credentials FROM gsc_credentials WHERE project_id = ?", (project_id,))
        result = c.fetchone()
        return result[0] if result else None
    finally:
        conn.close()


def update_gsc_credentials_in_db(project_id, credentials_json):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO gsc_credentials (project_id, credentials)
            VALUES (?, ?)
            ON CONFLICT(project_id) DO UPDATE SET credentials=excluded.credentials
            """,
            (project_id, credentials_json),
        )
        conn.commit()
    finally:
        conn.close()


def add_gsc_data(project_id, keyword, date, clicks, impressions, ctr, position):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id FROM keywords WHERE project_id = ? AND keyword = ?", (project_id, keyword))
        result = c.fetchone()
        if result:
            keyword_id = result[0]
        else:
            c.execute("INSERT INTO keywords (project_id, keyword) VALUES (?, ?)", (project_id, keyword))
            keyword_id = c.lastrowid
        c.execute(
            """INSERT OR REPLACE INTO gsc_data (keyword_id, date, clicks, impressions, ctr, position)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (keyword_id, date, clicks, impressions, ctr, position),
        )
        conn.commit()
    finally:
        conn.close()


def add_gsc_data_by_keyword_id(keyword_id, date, clicks, impressions, ctr, position, query, page):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO gsc_data (keyword_id, date, clicks, impressions, ctr, position, query, page)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (keyword_id, date, clicks, impressions, ctr, position, query, page),
        )
        conn.commit()
    finally:
        conn.close()


async def update_search_volume_if_needed(keyword):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT search_volume, last_volume_update FROM keywords WHERE id = ?", (keyword["id"],))
        result = c.fetchone()
        search_volume, last_update = result if result else (None, None)
        current_time = datetime.now()
        should_update = (
            search_volume is None
            or last_update is None
            or (current_time - datetime.fromisoformat(last_update)).days > 30
        )
        if should_update:
            search_volume = await fetch_search_volume(keyword["keyword"])
            c.execute(
                "UPDATE keywords SET search_volume = ?, last_volume_update = ? WHERE id = ?",
                (search_volume, current_time.strftime("%Y-%m-%d %H:%M:%S"), keyword["id"]),
            )
            conn.commit()
        keyword["search_volume"] = search_volume
    finally:
        conn.close()


def update_project_in_db(project_id, project_data):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """
            UPDATE projects
            SET name = ?, domain = ?, branded_terms = ?, conversion_rate = ?, conversion_value = ?
            WHERE id = ?
            """,
            (
                project_data["name"],
                project_data["domain"],
                project_data["branded_terms"],
                project_data["conversion_rate"],
                project_data["conversion_value"],
                project_id,
            ),
        )
        conn.commit()
        if c.rowcount > 0:
            return get_project_by_id(project_id)
        return None
    finally:
        conn.close()


def get_project_by_id(project_id):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("SELECT id, name, domain, branded_terms, conversion_rate, conversion_value, user_id FROM projects WHERE id = ?", (project_id,))
        row = c.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_ctr_cache(project_id: int) -> Optional[Dict]:
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            "SELECT avg_ctr_per_position, last_updated, date_range_start, date_range_end FROM ctr_cache WHERE project_id = ?",
            (project_id,),
        )
        cache_entry = c.fetchone()
        if cache_entry:
            parsed_last_updated = parser.parse(cache_entry["last_updated"])
            if parsed_last_updated.tzinfo is None:
                parsed_last_updated = parsed_last_updated.replace(tzinfo=timezone.utc)
            return {
                "avg_ctr_per_position": json.loads(cache_entry["avg_ctr_per_position"]),
                "last_updated": parsed_last_updated,
                "date_range_start": cache_entry["date_range_start"],
                "date_range_end": cache_entry["date_range_end"],
            }
        return None
    finally:
        conn.close()


def set_ctr_cache(project_id: int, avg_ctr_per_position: Dict, last_updated: datetime, start_date: str, end_date: str):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """
            REPLACE INTO ctr_cache (project_id, avg_ctr_per_position, last_updated, date_range_start, date_range_end)
            VALUES (?, ?, ?, ?, ?)
            """,
            (project_id, json.dumps(avg_ctr_per_position), last_updated.isoformat(), start_date, end_date),
        )
        conn.commit()
    finally:
        conn.close()


def get_gsc_data_by_project(project_id: int, start_date: str, end_date: str) -> List[Dict]:
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """
            SELECT k.keyword, s.date, s.clicks, s.impressions, s.ctr, s.position
            FROM gsc_data s
            JOIN keywords k ON s.keyword_id = k.id
            JOIN projects p ON k.project_id = p.id
            WHERE p.id = ? AND s.date BETWEEN ? AND ?
            """,
            (project_id, start_date, end_date),
        )
        return [dict(d) for d in c.fetchall()]
    finally:
        conn.close()


def get_gsc_data_by_domain(domain_id: int, start_date: str, end_date: str) -> List[Dict]:
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """
            SELECT k.keyword, s.date, s.clicks, s.impressions, s.ctr, s.position
            FROM gsc_data s
            JOIN keywords k ON s.keyword_id = k.id
            JOIN projects p ON k.project_id = p.id
            JOIN gsc_domains gd ON p.id = gd.project_id
            WHERE gd.id = ? AND s.date BETWEEN ? AND ?
            """,
            (domain_id, start_date, end_date),
        )
        return [dict(d) for d in c.fetchall()]
    finally:
        conn.close()
