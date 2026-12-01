"""MarketIQ Business Discovery & Business Profile API routes."""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from database import get_db_connection, utc_now_iso
from models import (
    CollectSnapshotRequest,
    DiscoveryRequest,
    ManualBusinessCreate,
    PriceObservationCreate,
    ReviewObservationCreate,
)
from services.discovery_service import (
    add_manual_business,
    collect_business_snapshot,
    discover_businesses,
    get_business_by_id,
    get_businesses,
)
from services.serp_provider import SerpProviderError

router = APIRouter(prefix="/api", tags=["discovery"])
logger = logging.getLogger(__name__)


@router.get("/industries")
async def list_industries():
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT * FROM industries ORDER BY id ASC").fetchall()
        return [
            {
                "id": r["id"],
                "slug": r["slug"],
                "name": r["name"],
                "description": r["description"],
                "default_keywords": json.loads(r["default_keywords_json"] or "[]"),
            }
            for r in rows
        ]
    finally:
        conn.close()


@router.get("/locations")
async def list_locations():
    conn = get_db_connection()
    try:
        rows = conn.execute("SELECT * FROM locations ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.post("/discover")
async def run_discovery(request: DiscoveryRequest):
    try:
        result = await discover_businesses(request)
        if result["errors"] and not result["collection_job_ids"]:
            raise HTTPException(status_code=502, detail="; ".join(result["errors"]))
        return result
    except HTTPException:
        raise
    except SerpProviderError as exc:
        logger.error(f"Discovery SERP error: {exc}")
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        logger.exception("Unexpected error during business discovery")
        raise HTTPException(status_code=500, detail=f"Discovery failed: {exc}")


@router.get("/businesses")
async def list_businesses(
    industry_id: Optional[int] = Query(None),
    location_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    return get_businesses(industry_id=industry_id, location_id=location_id, search=search, limit=limit)


@router.post("/businesses", status_code=201)
async def create_manual_business(payload: ManualBusinessCreate):
    try:
        biz, deduplicated = add_manual_business(payload)
        return {"business": biz, "deduplicated": deduplicated}
    except Exception as exc:
        logger.exception("Failed to add manual business")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/businesses/{business_id}")
async def get_business_profile(business_id: int):
    biz = get_business_by_id(business_id)
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    return biz


@router.delete("/businesses/{business_id}")
async def delete_business(business_id: int):
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute("DELETE FROM businesses WHERE id = ?", (business_id,))
        if c.rowcount == 0:
            raise HTTPException(status_code=404, detail="Business not found")
        conn.commit()
        return {"message": f"Business {business_id} deleted"}
    finally:
        conn.close()


@router.post("/businesses/{business_id}/collect-snapshot")
async def collect_snapshot(business_id: int, payload: CollectSnapshotRequest = CollectSnapshotRequest()):
    try:
        return await collect_business_snapshot(business_id, payload.keyword)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SerpProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/businesses/{business_id}/prices", status_code=201)
async def add_price_observation(business_id: int, payload: PriceObservationCreate):
    biz = get_business_by_id(business_id)
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    now = utc_now_iso()
    obs_at = payload.observed_at or now
    conn = get_db_connection()
    try:
        c = conn.cursor()
        ds_row = c.execute("SELECT id FROM data_sources WHERE code = 'manual_entry'").fetchone()
        ds_id = ds_row["id"] if ds_row else None
        c.execute(
            """INSERT INTO price_observations
               (business_id, item_name, item_type, price_amount, currency, price_unit,
                source_url, source_name, data_source_id, is_demo, is_reliable, observed_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)""",
            (
                business_id,
                payload.item_name,
                payload.item_type,
                payload.price_amount,
                payload.currency,
                payload.price_unit,
                payload.source_url,
                payload.source_name,
                ds_id,
                1 if payload.is_reliable else 0,
                obs_at,
                now,
            ),
        )
        obs_id = c.lastrowid
        conn.commit()
        row = c.execute("SELECT * FROM price_observations WHERE id = ?", (obs_id,)).fetchone()
        return dict(row)
    finally:
        conn.close()


@router.post("/businesses/{business_id}/reviews", status_code=201)
async def add_review_observation(business_id: int, payload: ReviewObservationCreate):
    biz = get_business_by_id(business_id)
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found")
    now = utc_now_iso()
    obs_at = payload.observed_at or now
    conn = get_db_connection()
    try:
        c = conn.cursor()
        ds_row = c.execute("SELECT id FROM data_sources WHERE code = 'manual_entry'").fetchone()
        ds_id = ds_row["id"] if ds_row else None
        c.execute(
            """INSERT INTO review_observations
               (business_id, rating, review_count, scale_max, sentiment_summary,
                source_name, source_url, data_source_id, is_demo, observed_at, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
            (
                business_id,
                payload.rating,
                payload.review_count,
                payload.scale_max,
                payload.sentiment_summary,
                payload.source_name,
                payload.source_url,
                ds_id,
                obs_at,
                now,
            ),
        )
        obs_id = c.lastrowid
        conn.commit()
        row = c.execute("SELECT * FROM review_observations WHERE id = ?", (obs_id,)).fetchone()
        return dict(row)
    finally:
        conn.close()
