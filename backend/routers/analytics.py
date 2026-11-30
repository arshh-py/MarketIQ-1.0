"""MarketIQ Four-Layer Analytical Endpoints & Dashboard Overview."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from config import settings
from database import get_db_connection
from models import AIAnalysisRequest, ResearchDiscoveryRequest
from services.ai_intelligence import (
    AIProviderError,
    generate_ai_intelligence,
    get_ai_analyses_for_business,
)
from services.analytics_basic import get_basic_analytics
from services.analytics_stats import get_statistical_analytics
from services.research_service import (
    ResearchProviderError,
    discover_research_for_business,
    get_research_for_business,
)

router = APIRouter(prefix="/api", tags=["analytics"])
logger = logging.getLogger(__name__)


@router.get("/dashboard/overview")
async def dashboard_overview():
    conn = get_db_connection()
    try:
        total_businesses = conn.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
        demo_businesses = conn.execute("SELECT COUNT(*) FROM businesses WHERE is_demo = 1").fetchone()[0]
        live_businesses = total_businesses - demo_businesses
        total_snapshots = conn.execute("SELECT COUNT(*) FROM serp_snapshots").fetchone()[0]
        total_prices = conn.execute("SELECT COUNT(*) FROM price_observations").fetchone()[0]
        total_ai = conn.execute("SELECT COUNT(*) FROM ai_analyses").fetchone()[0]
        total_papers = conn.execute("SELECT COUNT(*) FROM research_papers").fetchone()[0]
        total_jobs = conn.execute("SELECT COUNT(*) FROM collection_jobs").fetchone()[0]

        by_industry = [
            dict(r)
            for r in conn.execute(
                """SELECT i.id, i.name, i.slug, COUNT(b.id) as business_count
                   FROM industries i
                   LEFT JOIN businesses b ON b.industry_id = i.id
                   GROUP BY i.id
                   ORDER BY business_count DESC, i.id ASC"""
            ).fetchall()
        ]
        by_location = [
            dict(r)
            for r in conn.execute(
                """SELECT l.id, l.name, l.city, l.country_code, COUNT(b.id) as business_count
                   FROM locations l
                   LEFT JOIN businesses b ON b.location_id = l.id
                   GROUP BY l.id
                   ORDER BY business_count DESC, l.id ASC"""
            ).fetchall()
        ]
        recent_jobs = [
            dict(r)
            for r in conn.execute(
                """SELECT cj.*, i.name as industry_name, l.name as location_name
                   FROM collection_jobs cj
                   LEFT JOIN industries i ON cj.industry_id = i.id
                   LEFT JOIN locations l ON cj.location_id = l.id
                   ORDER BY cj.created_at DESC, cj.id DESC
                   LIMIT 8"""
            ).fetchall()
        ]
        for j in recent_jobs:
            j["is_demo"] = bool(j["is_demo"])

        return {
            "mode": settings.public_summary(),
            "kpis": {
                "total_businesses": total_businesses,
                "live_businesses": live_businesses,
                "demo_businesses": demo_businesses,
                "total_snapshots": total_snapshots,
                "total_price_observations": total_prices,
                "total_ai_analyses": total_ai,
                "total_research_papers": total_papers,
                "total_collection_jobs": total_jobs,
            },
            "industries_breakdown": by_industry,
            "locations_breakdown": by_location,
            "recent_jobs": recent_jobs,
        }
    finally:
        conn.close()


@router.get("/businesses/{business_id}/basic-analytics")
async def layer1_basic_analytics(business_id: int):
    res = get_basic_analytics(business_id)
    if not res:
        raise HTTPException(status_code=404, detail="Business not found")
    return res


@router.get("/businesses/{business_id}/statistical-analytics")
async def layer2_statistical_analytics(
    business_id: int,
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    query: Optional[str] = Query(None),
):
    res = get_statistical_analytics(
        business_id=business_id,
        start_date=start_date,
        end_date=end_date,
        query_filter=query,
    )
    if not res:
        raise HTTPException(status_code=404, detail="Business not found")
    return res


@router.get("/businesses/{business_id}/ai-intelligence")
async def layer3_get_ai_intelligence(business_id: int):
    if not get_basic_analytics(business_id):
        raise HTTPException(status_code=404, detail="Business not found")
    return {
        "business_id": business_id,
        "analyses": get_ai_analyses_for_business(business_id),
    }


@router.post("/businesses/{business_id}/ai-intelligence")
async def layer3_generate_ai_intelligence(
    business_id: int,
    payload: AIAnalysisRequest = AIAnalysisRequest(),
):
    try:
        analysis = await generate_ai_intelligence(
            business_id=business_id,
            focus_question=payload.focus_question,
        )
        return analysis
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except AIProviderError as exc:
        logger.error(f"AI intelligence error for business {business_id}: {exc}")
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        logger.exception("Unexpected AI intelligence error")
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/businesses/{business_id}/research-intelligence")
async def layer4_get_research_intelligence(business_id: int):
    if not get_basic_analytics(business_id):
        raise HTTPException(status_code=404, detail="Business not found")
    return {
        "business_id": business_id,
        "findings": get_research_for_business(business_id),
    }


@router.post("/businesses/{business_id}/research-intelligence")
async def layer4_discover_research(
    business_id: int,
    payload: ResearchDiscoveryRequest = ResearchDiscoveryRequest(),
):
    try:
        return await discover_research_for_business(
            business_id=business_id,
            query=payload.query,
            max_papers=payload.max_papers,
            provider_override=payload.provider,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ResearchProviderError as exc:
        logger.error(f"Research API error for business {business_id}: {exc}")
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        logger.exception("Unexpected research error")
        raise HTTPException(status_code=500, detail=f"Research lookup failed: {exc}")
