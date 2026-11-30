"""
Layer 1: Basic Business Analytics.
Computes transparent, fact-based metrics from stored observations.
Never fabricates missing prices, ratings, or rankings.
"""

from __future__ import annotations

import json
import statistics
from typing import Any, Dict, List, Optional

from database import get_db_connection
from services.discovery_service import get_business_by_id


def get_basic_analytics(business_id: int) -> Optional[Dict[str, Any]]:
    biz = get_business_by_id(business_id)
    if not biz:
        return None

    conn = get_db_connection()
    try:
        # Latest SERP snapshot per query
        snaps = conn.execute(
            """
            SELECT s.id, s.query, s.rank_position, s.visibility_score, s.url, s.title, s.snippet,
                   s.is_demo, s.observed_at, COALESCE(ds.name, 'Unknown') as source_name
            FROM serp_snapshots s
            LEFT JOIN data_sources ds ON s.data_source_id = ds.id
            WHERE s.business_id = ?
            ORDER BY s.observed_at DESC, s.id DESC
            """,
            (business_id,),
        ).fetchall()

        latest_by_query: Dict[str, Dict[str, Any]] = {}
        for row in snaps:
            q = row["query"]
            if q not in latest_by_query:
                latest_by_query[q] = dict(row)

        serp_rankings = list(latest_by_query.values())
        ranked_positions = [r["rank_position"] for r in serp_rankings if r["rank_position"] is not None and r["rank_position"] > 0]
        vis_scores = [r["visibility_score"] for r in serp_rankings if r["visibility_score"] is not None]

        best_rank = min(ranked_positions) if ranked_positions else None
        avg_rank = round(statistics.mean(ranked_positions), 2) if ranked_positions else None
        avg_visibility = round(statistics.mean(vis_scores), 2) if vis_scores else None
        top_10_count = sum(1 for r in ranked_positions if r <= 10)
        evaluated_rankings = [r for r in serp_rankings if r["visibility_score"] is not None]
        top_10_rate = round((top_10_count / len(evaluated_rankings)) * 100, 1) if evaluated_rankings else None

        # Price observations for this business
        price_rows = conn.execute(
            """
            SELECT id, item_name, item_type, price_amount, currency, price_unit,
                   source_url, source_name, is_demo, is_reliable, observed_at
            FROM price_observations
            WHERE business_id = ?
            ORDER BY observed_at DESC, id DESC
            """,
            (business_id,),
        ).fetchall()
        prices = [dict(r) for r in price_rows]
        # Unlike like-for-like product offers, observations may cover different
        # models, quantities and dates. Do not average them into a market price.
        solar_brand = "solar" in biz["industry_name"].lower()
        biz_avg_price = None if solar_brand or not prices else round(statistics.mean([p["price_amount"] for p in prices]), 2)
        primary_currency = prices[0]["currency"] if prices and not solar_brand else None

        # Market peer prices in same industry & location (excluding this business)
        peer_price_rows = conn.execute(
            """
            SELECT p.price_amount, p.currency, b.id as business_id, b.name as business_name
            FROM price_observations p
            JOIN businesses b ON p.business_id = b.id
            WHERE b.industry_id = ? AND b.location_id = ? AND b.id != ?
            """,
            (biz["industry_id"], biz["location_id"], business_id),
        ).fetchall()
        peer_amounts = [r["price_amount"] for r in peer_price_rows if (not primary_currency or r["currency"] == primary_currency)]
        market_avg_price = round(statistics.mean(peer_amounts), 2) if peer_amounts and not solar_brand else None

        price_difference = None
        percentage_difference = None
        if biz_avg_price is not None and market_avg_price is not None and market_avg_price != 0:
            price_difference = round(biz_avg_price - market_avg_price, 2)
            percentage_difference = round((price_difference / market_avg_price) * 100, 2)

        # Review observations
        review_rows = conn.execute(
            """
            SELECT id, rating, review_count, scale_max, sentiment_summary, source_name,
                   source_url, is_demo, observed_at
            FROM review_observations
            WHERE business_id = ?
            ORDER BY observed_at DESC, id DESC
            """,
            (business_id,),
        ).fetchall()
        reviews = [dict(r) for r in review_rows]
        latest_review = reviews[0] if reviews else None

        # Peer / competitor comparison in same industry + location
        comp_rows = conn.execute(
            """
            SELECT b.id, b.name, b.domain, b.website_url, b.is_demo,
                   (SELECT AVG(s.rank_position) FROM serp_snapshots s WHERE s.business_id = b.id AND s.rank_position > 0) as avg_rank,
                   (SELECT AVG(s.visibility_score) FROM serp_snapshots s WHERE s.business_id = b.id) as avg_visibility,
                   (SELECT AVG(p.price_amount) FROM price_observations p WHERE p.business_id = b.id) as avg_price,
                   (SELECT MAX(p.currency) FROM price_observations p WHERE p.business_id = b.id) as currency,
                   (SELECT r.rating FROM review_observations r WHERE r.business_id = b.id ORDER BY r.observed_at DESC LIMIT 1) as latest_rating,
                   (SELECT r.review_count FROM review_observations r WHERE r.business_id = b.id ORDER BY r.observed_at DESC LIMIT 1) as latest_review_count
            FROM businesses b
            WHERE b.industry_id = ? AND b.location_id = ? AND b.id != ?
              AND (? = 0 OR b.category = 'Solar manufacturer candidate')
            ORDER BY COALESCE(avg_visibility, 0) DESC, b.id ASC
            LIMIT 10
            """,
            (biz["industry_id"], biz["location_id"], business_id, int(solar_brand)),
        ).fetchall()

        comparison_query = serp_rankings[0]["query"] if solar_brand and serp_rankings else None
        competitor_comparison: List[Dict[str, Any]] = []
        for row in comp_rows:
            peer_rank = row["avg_rank"]
            peer_visibility = row["avg_visibility"]
            if solar_brand:
                peer_snapshot = conn.execute(
                    """SELECT rank_position, visibility_score FROM serp_snapshots
                       WHERE business_id = ? AND query = ? ORDER BY observed_at DESC, id DESC LIMIT 1""",
                    (row["id"], comparison_query),
                ).fetchone() if comparison_query else None
                peer_rank = peer_snapshot["rank_position"] if peer_snapshot else None
                peer_visibility = peer_snapshot["visibility_score"] if peer_snapshot else None
            comp_avg_price = round(row["avg_price"], 2) if row["avg_price"] is not None and not solar_brand else None
            diff_vs_comp = None
            pct_vs_comp = None
            if biz_avg_price is not None and comp_avg_price is not None and comp_avg_price != 0:
                diff_vs_comp = round(biz_avg_price - comp_avg_price, 2)
                pct_vs_comp = round((diff_vs_comp / comp_avg_price) * 100, 2)
            competitor_comparison.append(
                {
                    "business_id": row["id"],
                    "name": row["name"],
                    "domain": row["domain"],
                    "website_url": row["website_url"],
                    "is_demo": bool(row["is_demo"]),
                    "average_rank": round(peer_rank, 2) if peer_rank is not None else None,
                    "average_visibility": round(peer_visibility, 2) if peer_visibility is not None else None,
                    "average_price": comp_avg_price,
                    "currency": row["currency"],
                    "rating": row["latest_rating"],
                    "review_count": row["latest_review_count"],
                    "price_diff_from_target": diff_vs_comp,
                    "price_pct_diff_from_target": pct_vs_comp,
                }
            )

        data_gaps: List[str] = []
        if not serp_rankings:
            data_gaps.append("No SERP snapshots recorded yet for this business.")
        if not prices:
            data_gaps.append("No publicly observable prices recorded yet; price metrics are omitted rather than estimated.")
        elif solar_brand:
            data_gaps.append("Prices are listed individually; different products and units are not directly comparable.")
        if not reviews:
            data_gaps.append("No review/rating observations recorded yet; ratings are omitted rather than estimated.")

        return {
            "business": {
                "id": biz["id"],
                "name": biz["name"],
                "domain": biz["domain"],
                "website_url": biz["website_url"],
                "industry_name": biz["industry_name"],
                "location_name": biz["location_name"],
                "country_code": biz["country_code"],
                "category": biz["category"],
                "description": biz["description"],
                "services": biz["services"],
                "products": biz["products"],
                "is_demo": biz["is_demo"],
                "is_manual": biz["is_manual"],
                "data_source_name": biz.get("data_source_name"),
                "first_seen_at": biz["first_seen_at"],
                "last_collected_at": biz["last_collected_at"],
            },
            "serp_rankings": serp_rankings,
            "comparison_query": comparison_query,
            "comparison_target_visibility": serp_rankings[0]["visibility_score"] if comparison_query else avg_visibility,
            "metrics": {
                "tracked_queries_count": len(serp_rankings),
                "ranked_queries_count": len(ranked_positions),
                "best_rank": best_rank,
                "average_rank": avg_rank,
                "average_visibility": avg_visibility,
                "top_10_rate_pct": top_10_rate,
                "average_price": biz_avg_price,
                "currency": primary_currency,
                "market_average_price": market_avg_price,
                "price_difference_vs_market": price_difference,
                "percentage_difference_vs_market": percentage_difference,
                "latest_rating": latest_review["rating"] if latest_review else None,
                "latest_review_count": latest_review["review_count"] if latest_review else None,
            },
            "prices": prices,
            "reviews": reviews,
            "competitor_comparison": competitor_comparison,
            "data_gaps": data_gaps,
        }
    finally:
        conn.close()
