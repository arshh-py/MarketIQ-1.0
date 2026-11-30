"""
MarketIQ – Evidence-Based Business Intelligence Platform (built on Rankenberry).
Licensed under GNU AGPL-3.0. Preserves original Rankenberry attribution and routes
while delivering multi-industry SERP discovery and four-layer intelligence.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
import os
import random
import secrets
import sqlite3
from asyncio import Semaphore
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import aiohttp
import numpy as np
import uvicorn
from apscheduler.jobstores.base import JobLookupError
from dateutil import parser
from fastapi import Body, FastAPI, HTTPException, Query, Request as FastAPIRequest
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from config import settings
from database import (
    add_gsc_data_by_keyword_id,
    add_gsc_domain,
    add_project,
    delete_keywords_by_project,
    get_ctr_cache,
    get_db_connection,
    get_gsc_credentials_from_db,
    get_gsc_data_by_domain,
    get_gsc_data_by_project,
    get_project_by_id,
    get_serp_data_within_date_range,
    init_db,
    set_ctr_cache,
    update_gsc_credentials_in_db,
    update_project_in_db,
    update_search_volume_if_needed,
)
from gsc_auth import create_auth_flow
from models import (
    GSCDomain,
    GSCDomainUpdate,
    Keyword,
    KeywordBase,
    KeywordHistoryEntry,
    Project,
    ProjectBase,
    ScheduledPull,
    SchedulePullRequest,
    SerpDataRequest,
    ShareOfVoiceRequest,
    ShareOfVoiceResponse,
    LineChartData,
    DonutChartData,
    Tag,
    TagCreate,
)
from routers import analytics_router, discovery_router, settings_jobs_router
from routers.product_places import router as product_places_router
from services import fetch_search_volume
from services.scheduler_service import scheduler, start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]
SPACESERP_API_KEY = settings.spaceserp_api_key
csrf_tokens: Dict[str, int] = {}

standard_ctr_curve = {
    1: 0.2688, 2: 0.1173, 3: 0.0708, 4: 0.0466, 5: 0.0329,
    6: 0.0235, 7: 0.0177, 8: 0.0135, 9: 0.0109, 10: 0.0088,
    11: 0.0072, 12: 0.007, 13: 0.0066, 14: 0.0063, 15: 0.0066,
    16: 0.0068, 17: 0.0075, 18: 0.008, 19: 0.0067, 20: 0.0069,
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    initialize_scheduled_pulls()
    logger.info("MarketIQ backend initialized (SQLite + APScheduler).")
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(
    title="MarketIQ – Evidence-Based Business Intelligence Platform",
    description="Multi-industry SERP discovery and 4-layer intelligence platform extending Rankenberry (AGPL-3.0).",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def demo_access_gate(request: FastAPIRequest, call_next):
    """Optional shared-password gate for single-instance public demos."""
    required = os.getenv("MARKETIQ_REQUIRE_AUTH", "false").strip().lower() in {"1", "true", "yes", "on"}
    if not required:
        return await call_next(request)
    password = os.getenv("MARKETIQ_ACCESS_PASSWORD", "")
    if not password:
        return Response("Demo access password is not configured", status_code=503)
    header = request.headers.get("authorization", "")
    try:
        scheme, encoded = header.split(" ", 1)
        decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
        username, supplied = decoded.split(":", 1)
        authorized = scheme.lower() == "basic" and secrets.compare_digest(username.encode(), b"marketiq") and secrets.compare_digest(supplied.encode(), password.encode())
    except (ValueError, UnicodeError, binascii.Error):
        authorized = False
    if not authorized:
        return Response("Authentication required", status_code=401, headers={"WWW-Authenticate": 'Basic realm="MarketIQ demo"'})
    return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register MarketIQ API routers
app.include_router(discovery_router)
app.include_router(analytics_router)
app.include_router(settings_jobs_router)
app.include_router(product_places_router)


# ----------------------------------------------------------------------
# Legacy Rankenberry helpers & endpoints (preserved and fixed)
# ----------------------------------------------------------------------
def extract_domain(url: str) -> str:
    parsed_url = urlparse(url)
    domain = parsed_url.netloc or parsed_url.path
    domain = domain.split(":")[0]
    return domain.lower().replace("www.", "")


def calculate_next_pull(frequency: str, start_time: Optional[datetime] = None) -> datetime:
    if start_time is None:
        start_time = datetime.now(timezone.utc)
    if frequency == "daily":
        return start_time + timedelta(days=1)
    if frequency == "weekly":
        return start_time + timedelta(weeks=1)
    if frequency == "monthly":
        next_month = start_time.month + 1
        next_year = start_time.year
        if next_month > 12:
            next_month = 1
            next_year += 1
        day = min(start_time.day, 28)
        return datetime(next_year, next_month, day, start_time.hour, start_time.minute, tzinfo=timezone.utc)
    if frequency == "test":
        return start_time + timedelta(minutes=1)
    raise ValueError(f"Invalid frequency: {frequency}")


async def perform_pull(pull_id: int):
    try:
        conn = get_db_connection()
        pull = conn.execute("SELECT * FROM scheduled_pulls WHERE id = ?", (pull_id,)).fetchone()
        if pull:
            await update_project_rankings(pull["project_id"], pull["tag_id"])
            current_time = datetime.now(timezone.utc)
            next_pull = calculate_next_pull(pull["frequency"], current_time)
            conn.execute(
                "UPDATE scheduled_pulls SET last_run = ?, next_pull = ? WHERE id = ?",
                (current_time.isoformat(), next_pull.isoformat(), pull_id),
            )
            conn.commit()
            scheduler.add_job(
                perform_pull,
                "date",
                run_date=next_pull,
                args=[pull_id],
                id=f"pull_{pull_id}",
                replace_existing=True,
            )
        conn.close()
    except Exception as exc:
        logger.error(f"Error in perform_pull for ID {pull_id}: {exc}")


def initialize_scheduled_pulls():
    conn = get_db_connection()
    try:
        scheduled_pulls = conn.execute("SELECT * FROM scheduled_pulls").fetchall()
        for pull in scheduled_pulls:
            next_pull = datetime.fromisoformat(pull["next_pull"])
            if next_pull.tzinfo is None:
                next_pull = next_pull.replace(tzinfo=timezone.utc)
            if next_pull < datetime.now(timezone.utc):
                next_pull = calculate_next_pull(pull["frequency"])
            scheduler.add_job(
                perform_pull,
                "date",
                run_date=next_pull,
                args=[pull["id"]],
                id=f"pull_{pull['id']}",
                replace_existing=True,
            )
    except Exception as exc:
        logger.warning(f"Could not initialize legacy scheduled pulls: {exc}")
    finally:
        conn.close()


async def fetch_with_retry(session, url, params, max_retries=3, base_delay=1):
    for attempt in range(max_retries):
        try:
            async with session.get(url, params=params) as response:
                if response.status == 403:
                    raise HTTPException(status_code=403, detail="SpaceSERP API concurrency limit reached")
                return await response.json()
        except HTTPException as exc:
            if exc.status_code == 403 and attempt < max_retries - 1:
                await asyncio.sleep(base_delay * (2**attempt) + random.uniform(0, 1))
            else:
                raise
        except Exception:
            if attempt < max_retries - 1:
                await asyncio.sleep(base_delay * (2**attempt) + random.uniform(0, 1))
            else:
                raise


async def fetch_serp_data(keyword: str):
    if not settings.spaceserp_api_key:
        return {"organic_results": [], "is_demo": True}
    url = "https://api.spaceserp.com/google/search"
    params = {
        "apiKey": settings.spaceserp_api_key,
        "q": keyword,
        "domain": "google.com",
        "gl": "us",
        "hl": "en",
        "resultFormat": "json",
        "device": "desktop",
        "pageSize": 100,
        "pageNumber": 1,
    }
    async with aiohttp.ClientSession() as session:
        return await fetch_with_retry(session, url, params)


def add_serp_data(keyword_id: int, serp_data: dict, search_volume: Optional[int]):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        row = c.execute(
            "SELECT domain FROM projects WHERE id = (SELECT project_id FROM keywords WHERE id = ?)",
            (keyword_id,),
        ).fetchone()
        if not row:
            return
        project_domain = extract_domain("http://" + row[0])
        rank = -1
        for item in serp_data.get("organic_results", []):
            if project_domain == extract_domain(item.get("link", "")):
                rank = item.get("position")
                break
        current_time = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        c.execute(
            "INSERT INTO serp_data (keyword_id, date, rank, full_data, search_volume) VALUES (?, ?, ?, ?, ?)",
            (keyword_id, current_time, rank, json.dumps(serp_data), search_volume),
        )
        conn.commit()
    finally:
        conn.close()


async def update_project_rankings(project_id: int, tag_id: Optional[int]):
    conn = get_db_connection()
    try:
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not project:
            return
        if tag_id:
            keywords = conn.execute(
                "SELECT * FROM keywords WHERE project_id = ? AND id IN (SELECT keyword_id FROM keyword_tags WHERE tag_id = ?)",
                (project_id, tag_id),
            ).fetchall()
        else:
            keywords = conn.execute("SELECT * FROM keywords WHERE project_id = ?", (project_id,)).fetchall()
    finally:
        conn.close()

    for kw in keywords:
        serp_data = await fetch_serp_data(kw["keyword"])
        vol = await fetch_search_volume(kw["keyword"])
        add_serp_data(kw["id"], serp_data, vol)


def get_avg_ctr_for_project_rank(project_id: int, rank: int) -> float:
    conn = get_db_connection()
    try:
        result = conn.execute("SELECT avg_ctr_per_position FROM ctr_cache WHERE project_id = ?", (project_id,)).fetchone()
        if result:
            avg_ctr_per_position = json.loads(result["avg_ctr_per_position"])
            return float(avg_ctr_per_position.get(str(rank), standard_ctr_curve.get(rank, 0.005)))
        return float(standard_ctr_curve.get(rank, 0.005))
    finally:
        conn.close()


@app.get("/api/projects")
async def get_projects_endpoint():
    conn = get_db_connection()
    try:
        projects = conn.execute("SELECT * FROM projects").fetchall()
        return [dict(project) for project in projects]
    finally:
        conn.close()


@app.post("/api/projects", response_model=Project)
async def create_project(project: ProjectBase):
    user_id = 1
    project_id = add_project(
        project.name,
        project.domain,
        project.branded_terms,
        project.conversion_rate,
        project.conversion_value,
        user_id,
    )
    return {"id": project_id, "user_id": user_id, **project.model_dump()}


@app.get("/api/projects/{project_id}", response_model=Project)
async def get_project(project_id: int):
    project = get_project_by_id(project_id)
    if project:
        for field in Project.model_fields:
            if field not in project:
                project[field] = None
        return Project(**project)
    raise HTTPException(status_code=404, detail="Project not found")


@app.put("/api/projects/{project_id}", response_model=Project)
async def update_project(project_id: int, project: ProjectBase):
    updated_project = update_project_in_db(project_id, project.model_dump())
    if updated_project:
        return updated_project
    raise HTTPException(status_code=404, detail="Project not found")


@app.put("/api/projects/{project_id}/toggle-status")
async def toggle_project_status(project_id: int):
    conn = get_db_connection()
    try:
        project = conn.execute("SELECT active FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        new_status = 0 if project["active"] else 1
        conn.execute("UPDATE projects SET active = ? WHERE id = ?", (new_status, project_id))
        conn.commit()
        updated = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return {"message": "Project status toggled successfully", "project": dict(updated)}
    finally:
        conn.close()


@app.delete("/api/projects/{project_id}")
async def delete_project(project_id: int):
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM serp_data WHERE keyword_id IN (SELECT id FROM keywords WHERE project_id = ?)", (project_id,))
        conn.execute("DELETE FROM keywords WHERE project_id = ?", (project_id,))
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return {"message": f"Project ID {project_id} deleted successfully"}
    finally:
        conn.close()


@app.get("/api/projects/{project_id}/keywords")
async def get_project_keywords(project_id: int, tag_id: Optional[int] = None):
    conn = get_db_connection()
    try:
        if tag_id:
            rows = conn.execute(
                """SELECT DISTINCT k.* FROM keywords k
                   JOIN keyword_tags kt ON k.id = kt.keyword_id
                   WHERE k.project_id = ? AND kt.tag_id = ?""",
                (project_id, tag_id),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM keywords WHERE project_id = ?", (project_id,)).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.post("/api/projects/{project_id}/keywords", response_model=Keyword)
async def create_keyword(project_id: int, keyword: KeywordBase):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            "INSERT INTO keywords (project_id, keyword, active, search_volume, last_volume_update) VALUES (?, ?, 1, NULL, NULL)",
            (project_id, keyword.keyword),
        )
        keyword_id = c.lastrowid
        conn.commit()
        return {"id": keyword_id, "project_id": project_id, **keyword.model_dump()}
    finally:
        conn.close()


@app.post("/api/keywords")
async def add_keywords(data: dict):
    project_id = data.get("project_id")
    keywords = data.get("keywords")
    if not project_id or not keywords:
        raise HTTPException(status_code=400, detail="Missing project_id or keywords")
    conn = get_db_connection()
    added_keywords = []
    try:
        c = conn.cursor()
        for kw in keywords:
            c.execute(
                "INSERT INTO keywords (project_id, keyword, active, search_volume, last_volume_update) VALUES (?, ?, 1, NULL, NULL)",
                (project_id, kw),
            )
            added_keywords.append({"id": c.lastrowid, "project_id": project_id, "keyword": kw, "active": True, "search_volume": 0})
        conn.commit()
        return added_keywords
    finally:
        conn.close()


@app.get("/api/keywords")
async def get_all_keywords_endpoint():
    conn = get_db_connection()
    try:
        return [dict(kw) for kw in conn.execute("SELECT * FROM keywords").fetchall()]
    finally:
        conn.close()


@app.delete("/api/keywords/{keyword_id}")
async def delete_keyword(keyword_id: int):
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM serp_data WHERE keyword_id = ?", (keyword_id,))
        c = conn.execute("DELETE FROM keywords WHERE id = ?", (keyword_id,))
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Keyword not found")
        conn.commit()
        return {"message": "Keyword and associated data deleted successfully"}
    finally:
        conn.close()


@app.put("/api/keywords/{keyword_id}/deactivate")
async def deactivate_keyword(keyword_id: int):
    conn = get_db_connection()
    try:
        c = conn.execute("UPDATE keywords SET active = 0 WHERE id = ?", (keyword_id,))
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Keyword not found")
        conn.commit()
        return {"message": "Keyword deactivated successfully"}
    finally:
        conn.close()


@app.put("/api/keywords/{keyword_id}/activate")
async def activate_keyword(keyword_id: int):
    conn = get_db_connection()
    try:
        c = conn.execute("UPDATE keywords SET active = 1 WHERE id = ?", (keyword_id,))
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Keyword not found")
        conn.commit()
        return {"message": "Keyword activated successfully"}
    finally:
        conn.close()


@app.get("/api/rankData")
def get_rank_data():
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT s.id, s.date, k.keyword, p.domain, s.rank, k.id as keyword_id,
                      p.id as project_id, s.search_volume, p.conversion_rate, p.conversion_value
               FROM serp_data s
               JOIN keywords k ON s.keyword_id = k.id
               JOIN projects p ON k.project_id = p.id"""
        ).fetchall()
        processed = []
        for item in rows:
            conv_rate = item["conversion_rate"] or 0.0
            conv_val = item["conversion_value"] or 0.0
            avg_ctr = get_avg_ctr_for_project_rank(item["project_id"], item["rank"])
            est_impact = (avg_ctr * item["search_volume"] * conv_rate * conv_val) if item["search_volume"] else 0.0
            processed.append(
                {
                    "id": item["id"],
                    "date": item["date"],
                    "keyword": item["keyword"],
                    "domain": item["domain"],
                    "rank": item["rank"],
                    "keyword_id": item["keyword_id"],
                    "project_id": item["project_id"],
                    "search_volume": item["search_volume"],
                    "estimated_business_impact": est_impact,
                    "gscDataForDate": {},
                    "dataSourceDate": None,
                }
            )
        return {"data": processed}
    finally:
        conn.close()


@app.get("/api/serp-data/{serp_data_id}")
async def get_full_serp_data(serp_data_id: int):
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM serp_data WHERE id = ?", (serp_data_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="SERP data not found")
        return {
            "id": row["id"],
            "keyword_id": row["keyword_id"],
            "date": row["date"],
            "rank": row["rank"],
            "full_data": json.loads(row["full_data"] or "{}"),
        }
    finally:
        conn.close()


@app.post("/api/fetch-serp-data/{project_id}")
async def fetch_serp_data_endpoint(project_id: int, request: SerpDataRequest = Body(None)):
    tag_id = request.tag_id if request else None
    keywords = await get_project_keywords(project_id, tag_id)
    active_keywords = [kw for kw in keywords if kw["active"]]
    sem = Semaphore(3)

    async def _run(kw):
        async with sem:
            serp_data = await fetch_serp_data(kw["keyword"])
            await update_search_volume_if_needed(kw)
            add_serp_data(kw["id"], serp_data, kw.get("search_volume"))

    await asyncio.gather(*[_run(k) for k in active_keywords])
    return {"message": f"SERP data fetched for {len(active_keywords)} keywords"}


@app.post("/api/fetch-serp-data-single/{keyword_id}")
async def fetch_single_serp(keyword_id: int):
    conn = get_db_connection()
    try:
        kw = conn.execute("SELECT * FROM keywords WHERE id = ?", (keyword_id,)).fetchone()
    finally:
        conn.close()
    if not kw:
        raise HTTPException(status_code=404, detail="Keyword not found")
    kw_dict = dict(kw)
    serp_data = await fetch_serp_data(kw_dict["keyword"])
    await update_search_volume_if_needed(kw_dict)
    add_serp_data(keyword_id, serp_data, kw_dict.get("search_volume"))
    return {"message": f"SERP data fetched for keyword ID {keyword_id}"}


@app.post("/api/tags", response_model=Tag)
async def create_tag(tag: TagCreate):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("INSERT INTO tags (name) VALUES (?)", (tag.name,))
        tag_id = c.lastrowid
        conn.commit()
        return {"id": tag_id, "name": tag.name}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Tag already exists")
    finally:
        conn.close()


@app.get("/api/tags", response_model=List[Tag])
async def get_all_tags():
    conn = get_db_connection()
    try:
        return [{"id": t["id"], "name": t["name"]} for t in conn.execute("SELECT * FROM tags").fetchall()]
    finally:
        conn.close()


@app.delete("/api/tags/{tag_id}")
async def delete_tag(tag_id: int):
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM keyword_tags WHERE tag_id = ?", (tag_id,))
        conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        conn.commit()
        return {"message": "Tag deleted successfully"}
    finally:
        conn.close()


@app.post("/api/keywords/{keyword_id}/tags/{tag_id}")
async def add_tag_to_keyword(keyword_id: int, tag_id: int):
    conn = get_db_connection()
    try:
        conn.execute("INSERT INTO keyword_tags (keyword_id, tag_id) VALUES (?, ?)", (keyword_id, tag_id))
        conn.commit()
        return {"message": "Tag added to keyword successfully"}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Tag already added to this keyword")
    finally:
        conn.close()


@app.delete("/api/keywords/{keyword_id}/tags/{tag_id}")
async def remove_tag_from_keyword(keyword_id: int, tag_id: int):
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM keyword_tags WHERE keyword_id = ? AND tag_id = ?", (keyword_id, tag_id))
        conn.commit()
        return {"message": "Tag removed from keyword successfully"}
    finally:
        conn.close()


@app.post("/api/keywords/bulk-tag")
async def bulk_tag_keywords(data: dict):
    keyword_ids = data.get("keyword_ids", [])
    tag_id = data.get("tag_id")
    if not keyword_ids or not tag_id:
        raise HTTPException(status_code=400, detail="Missing keyword_ids or tag_id")
    conn = get_db_connection()
    try:
        for kid in keyword_ids:
            conn.execute("INSERT OR IGNORE INTO keyword_tags (keyword_id, tag_id) VALUES (?, ?)", (kid, tag_id))
        conn.commit()
        return {"message": "Tags added to keywords successfully"}
    finally:
        conn.close()


@app.get("/api/keywords/{keyword_id}/tags", response_model=List[Tag])
async def get_keyword_tags(keyword_id: int):
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT t.id, t.name FROM tags t JOIN keyword_tags kt ON t.id = kt.tag_id WHERE kt.keyword_id = ?",
            (keyword_id,),
        ).fetchall()
        return [{"id": r["id"], "name": r["name"]} for r in rows]
    finally:
        conn.close()


@app.get("/api/keyword-history/{keyword_id}", response_model=List[KeywordHistoryEntry])
async def get_keyword_history(keyword_id: int):
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT date, rank, search_volume FROM serp_data WHERE keyword_id = ? ORDER BY date DESC",
            (keyword_id,),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="No history found for this keyword")
        return [KeywordHistoryEntry(date=r["date"], rank=r["rank"], search_volume=r["search_volume"]) for r in rows]
    finally:
        conn.close()


@app.post("/api/share-of-voice/{project_id}", response_model=ShareOfVoiceResponse)
async def get_share_of_voice(project_id: int, request: ShareOfVoiceRequest):
    serp_data = get_serp_data_within_date_range(
        project_id, request.date_range.start, request.date_range.end, request.tag_id
    )
    if not serp_data:
        raise HTTPException(status_code=404, detail="No SERP data found for the given criteria.")
    daily_sov = defaultdict(lambda: defaultdict(float))
    total_search_volume = defaultdict(float)
    all_domains = set()
    for entry in serp_data:
        date = parser.parse(entry["date"]).date().isoformat()
        rank = entry["rank"]
        sv = entry["search_volume"] or 0
        if rank and 1 <= rank <= 10:
            full_data = json.loads(entry["full_data"] or "{}")
            for result in full_data.get("organic_results", [])[:10]:
                domain = result.get("domain")
                if domain:
                    all_domains.add(domain)
                    pos = result.get("position")
                    if pos and 1 <= pos <= 10:
                        daily_sov[date][domain] += ((11 - pos) / 55) * sv
            total_search_volume[date] += sv
    if not daily_sov:
        raise HTTPException(status_code=404, detail="No Share of Voice data available.")
    for date in daily_sov:
        if total_search_volume[date] > 0:
            for dom in daily_sov[date]:
                daily_sov[date][dom] = (daily_sov[date][dom] / total_search_volume[date]) * 100
    line_chart_data = [
        LineChartData(
            name=dom,
            dates=sorted(daily_sov.keys()),
            shares=[daily_sov[d].get(dom, 0.0) for d in sorted(daily_sov.keys())],
        )
        for dom in all_domains
    ]
    most_recent = max(daily_sov.keys())
    donut_chart_data = [DonutChartData(name=dom, share=daily_sov[most_recent].get(dom, 0.0)) for dom in all_domains]
    return ShareOfVoiceResponse(lineChartData=line_chart_data, donutChartData=donut_chart_data)


@app.post("/api/schedule-rank-pull", response_model=ScheduledPull)
async def schedule_rank_pull(pull: SchedulePullRequest):
    conn = get_db_connection()
    try:
        project = conn.execute("SELECT name FROM projects WHERE id = ?", (pull.project_id,)).fetchone()
        if not project:
            raise HTTPException(status_code=422, detail="Invalid project_id")
        if pull.tag_id is not None:
            tag = conn.execute("SELECT name FROM tags WHERE id = ?", (pull.tag_id,)).fetchone()
            if not tag:
                raise HTTPException(status_code=422, detail="Invalid tag_id")
        next_pull = calculate_next_pull(pull.frequency)
        c = conn.cursor()
        c.execute(
            "INSERT INTO scheduled_pulls (project_id, tag_id, frequency, next_pull) VALUES (?, ?, ?, ?)",
            (pull.project_id, pull.tag_id, pull.frequency, next_pull.isoformat()),
        )
        pull_id = c.lastrowid
        conn.commit()
        row = conn.execute(
            """SELECT sp.id, sp.project_id, p.name as project_name, sp.tag_id, t.name as tag_name,
                      sp.frequency, sp.last_run, sp.next_pull
               FROM scheduled_pulls sp
               LEFT JOIN projects p ON sp.project_id = p.id
               LEFT JOIN tags t ON sp.tag_id = t.id
               WHERE sp.id = ?""",
            (pull_id,),
        ).fetchone()
        scheduler.add_job(perform_pull, "date", run_date=next_pull, args=[pull_id], id=f"pull_{pull_id}", replace_existing=True)
        return ScheduledPull(**dict(row))
    finally:
        conn.close()


@app.get("/api/scheduled-pulls")
async def get_scheduled_pulls():
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT sp.id, sp.project_id, p.name as project_name, sp.tag_id, t.name as tag_name,
                      sp.frequency, sp.last_run, sp.next_pull
               FROM scheduled_pulls sp
               LEFT JOIN projects p ON sp.project_id = p.id
               LEFT JOIN tags t ON sp.tag_id = t.id"""
        ).fetchall()
        return [ScheduledPull(**dict(r)) for r in rows]
    finally:
        conn.close()


@app.delete("/api/scheduled-pulls/{pull_id}")
async def delete_scheduled_pull(pull_id: int):
    conn = get_db_connection()
    try:
        c = conn.execute("DELETE FROM scheduled_pulls WHERE id = ?", (pull_id,))
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Scheduled pull not found")
        conn.commit()
        try:
            scheduler.remove_job(f"pull_{pull_id}")
        except JobLookupError:
            pass
        return {"message": "Scheduled pull deleted successfully"}
    finally:
        conn.close()


# Optional static frontend serving (useful for low-RAM single-process Raspberry Pi deployment)
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "rankenberry-frontent" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="static-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found")
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))


if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=int(os.getenv("PORT", "5001")), reload=True)
