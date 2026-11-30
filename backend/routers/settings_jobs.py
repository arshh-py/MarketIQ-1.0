"""API settings, connectivity checks, data sources, scheduled discovery, and collection history."""

from __future__ import annotations

import logging
from typing import Optional

import httpx
from fastapi import APIRouter, HTTPException, Query

from config import settings
from database import get_db_connection, utc_now_iso
from models import ScheduledMarketIQJobCreate
from services.discovery_service import _get_or_create_industry, _get_or_create_location
from services.scheduler_service import calculate_next_run, run_scheduled_marketiq_job, scheduler

router = APIRouter(prefix="/api", tags=["settings-and-jobs"])
logger = logging.getLogger(__name__)


@router.get("/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.app_name,
        "demo_mode": settings.is_serp_demo,
        "timestamp": utc_now_iso(),
    }


@router.get("/settings")
async def get_settings_summary():
    return settings.public_summary()


@router.post("/settings/test-connectivity")
async def test_connectivity():
    results = {
        "serp": {
            "provider": settings.serp_provider,
            "is_demo": settings.is_serp_demo,
            "status": "demo_mode" if settings.is_serp_demo else "configured",
        },
        "llm": {
            "provider": settings.llm_provider,
            "is_demo": settings.is_llm_demo,
            "status": "demo_mode" if settings.is_llm_demo else "configured",
        },
        "openalex": {"status": "unknown"},
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get("https://api.openalex.org/works", params={"search": "local seo", "per-page": 1})
        results["openalex"] = {
            "status": "reachable" if resp.status_code == 200 else f"http_{resp.status_code}",
            "http_status": resp.status_code,
        }
    except Exception as exc:
        results["openalex"] = {"status": "unreachable", "error": str(exc)}
    return results


@router.get("/data-sources")
async def list_data_sources():
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT * FROM data_sources ORDER BY id ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["is_demo"] = bool(d["is_demo"])
            out.append(d)
        return out
    finally:
        conn.close()


@router.get("/jobs")
async def list_collection_jobs(
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    conn = get_db_connection()
    try:
        sql = """
            SELECT cj.*, i.name as industry_name, l.name as location_name, b.name as business_name
            FROM collection_jobs cj
            LEFT JOIN industries i ON cj.industry_id = i.id
            LEFT JOIN locations l ON cj.location_id = l.id
            LEFT JOIN businesses b ON cj.business_id = b.id
            WHERE 1=1
        """
        params = []
        if status:
            sql += " AND cj.status = ?"
            params.append(status)
        sql += " ORDER BY cj.created_at DESC, cj.id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, tuple(params)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["is_demo"] = bool(d["is_demo"])
            out.append(d)
        return out
    finally:
        conn.close()


@router.get("/marketiq-schedules")
async def list_marketiq_schedules():
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """SELECT sj.*, i.name as industry_name, l.name as location_name
               FROM scheduled_marketiq_jobs sj
               JOIN industries i ON sj.industry_id = i.id
               JOIN locations l ON sj.location_id = l.id
               ORDER BY sj.id DESC"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/marketiq-schedules", status_code=201)
async def create_marketiq_schedule(payload: ScheduledMarketIQJobCreate):
    conn = get_db_connection()
    try:
        industry = _get_or_create_industry(conn, payload.industry)
        location = _get_or_create_location(conn, payload.location)
        now = utc_now_iso()
        next_run = calculate_next_run(payload.frequency)
        c = conn.cursor()
        c.execute(
            """INSERT INTO scheduled_marketiq_jobs
               (industry_id, location_id, search_terms, frequency, active, next_run, created_at)
               VALUES (?, ?, ?, ?, 1, ?, ?)""",
            (industry["id"], location["id"], payload.search_terms, payload.frequency, next_run.isoformat(), now),
        )
        job_id = c.lastrowid
        conn.commit()
        scheduler.add_job(
            run_scheduled_marketiq_job,
            "date",
            run_date=next_run,
            args=[job_id],
            id=f"marketiq_job_{job_id}",
            replace_existing=True,
        )
        row = conn.execute(
            """SELECT sj.*, i.name as industry_name, l.name as location_name
               FROM scheduled_marketiq_jobs sj
               JOIN industries i ON sj.industry_id = i.id
               JOIN locations l ON sj.location_id = l.id
               WHERE sj.id = ?""",
            (job_id,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.delete("/marketiq-schedules/{schedule_id}")
async def delete_marketiq_schedule(schedule_id: int):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM scheduled_marketiq_jobs WHERE id = ?", (schedule_id,))
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Schedule not found")
        conn.commit()
        try:
            scheduler.remove_job(f"marketiq_job_{schedule_id}")
        except Exception:
            pass
        return {"message": "Schedule deleted"}
    finally:
        conn.close()
