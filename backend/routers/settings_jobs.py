"""API settings, connectivity checks, data sources, scheduled discovery, and collection history."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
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


def _device_status():
    """Expose only telemetry this process can honestly observe on its host."""
    storage = shutil.disk_usage(".")
    service_running = bool(getattr(scheduler, "running", False) and not getattr(scheduler, "state", 0) == 2)
    try:
        board_model = Path('/proc/device-tree/model').read_text(errors='replace').strip('\x00\n ')
    except OSError:
        board_model = ''
    is_pi = 'raspberry pi' in board_model.lower()
    with get_db_connection() as conn:
        last_collection = conn.execute("SELECT MAX(completed_at) FROM collection_jobs WHERE status = 'completed' AND is_demo = 0 AND job_type IN ('discovery', 'snapshot_refresh')").fetchone()[0]
    return {
        "device_name": board_model if is_pi else "Local Development Device",
        "mode": "raspberry_pi" if is_pi else "local_development",
        "connection_status": "Online",
        "last_heartbeat": utc_now_iso(),
        "last_successful_collection": last_collection,
        "cpu_usage": None,
        "ram_usage": None,
        "storage": {"total_bytes": storage.total, "used_bytes": storage.used, "free_bytes": storage.free},
        "collection_service_running": service_running,
        "collection_service_label": "MarketIQ collection scheduler",
        "telemetry_note": "CPU and RAM require an installed host telemetry agent; unavailable values are not estimated.",
    }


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


@router.get("/device")
async def get_device_status():
    return _device_status()


@router.post("/device/collection-service")
async def set_collection_service(payload: dict):
    """Pause/resume scheduled collection only; this does not control Pi power."""
    enabled = payload.get("enabled")
    if not isinstance(enabled, bool):
        raise HTTPException(status_code=422, detail="'enabled' must be a boolean")
    if enabled:
        scheduler.resume()
    else:
        scheduler.pause()
    status = _device_status()
    status["message"] = "Collection scheduler resumed" if enabled else "Collection scheduler paused"
    return status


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
