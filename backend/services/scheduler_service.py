"""
APScheduler job manager for MarketIQ scheduled discovery and legacy Rankenberry pulls.
Initialized safely inside FastAPI lifespan (never at import time).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from database import get_db_connection, utc_now_iso
from models import DiscoveryRequest
from services.discovery_service import discover_businesses

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


def calculate_next_run(frequency: str, from_time: Optional[datetime] = None) -> datetime:
    base = from_time or datetime.now(timezone.utc)
    if frequency == "daily":
        return base + timedelta(days=1)
    if frequency == "weekly":
        return base + timedelta(weeks=1)
    if frequency == "monthly":
        return base + timedelta(days=30)
    if frequency == "test":
        return base + timedelta(minutes=1)
    raise ValueError(f"Unsupported schedule frequency: {frequency}")


async def run_scheduled_marketiq_job(job_id: int) -> None:
    conn = get_db_connection()
    try:
        row = conn.execute(
            """SELECT sj.*, i.slug as industry_slug, l.name as location_name
               FROM scheduled_marketiq_jobs sj
               JOIN industries i ON sj.industry_id = i.id
               JOIN locations l ON sj.location_id = l.id
               WHERE sj.id = ? AND sj.active = 1""",
            (job_id,),
        ).fetchone()
        if not row:
            return
        req = DiscoveryRequest(
            industry=row["industry_slug"],
            location=row["location_name"],
            search_terms=row["search_terms"],
            max_queries=2,
            seed_demo_history=False,
        )
    finally:
        conn.close()

    try:
        await discover_businesses(req)
        now = datetime.now(timezone.utc)
        next_run = calculate_next_run(row["frequency"], now)
        with get_db_connection() as upd:
            upd.execute(
                "UPDATE scheduled_marketiq_jobs SET last_run = ?, next_run = ? WHERE id = ?",
                (now.isoformat(), next_run.isoformat(), job_id),
            )
            upd.commit()
        scheduler.add_job(
            run_scheduled_marketiq_job,
            "date",
            run_date=next_run,
            args=[job_id],
            id=f"marketiq_job_{job_id}",
            replace_existing=True,
        )
    except Exception as exc:
        logger.error(f"Scheduled MarketIQ job {job_id} failed: {exc}")


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.start()
        conn = get_db_connection()
        try:
            rows = conn.execute("SELECT id, frequency, next_run FROM scheduled_marketiq_jobs WHERE active = 1").fetchall()
            now = datetime.now(timezone.utc)
            for row in rows:
                next_dt = datetime.fromisoformat(row["next_run"])
                if next_dt.tzinfo is None:
                    next_dt = next_dt.replace(tzinfo=timezone.utc)
                if next_dt < now:
                    next_dt = calculate_next_run(row["frequency"], now)
                scheduler.add_job(
                    run_scheduled_marketiq_job,
                    "date",
                    run_date=next_dt,
                    args=[row["id"]],
                    id=f"marketiq_job_{row['id']}",
                    replace_existing=True,
                )
        except Exception as exc:
            logger.warning(f"Could not restore MarketIQ scheduled jobs: {exc}")
        finally:
            conn.close()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
