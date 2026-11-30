"""
Layer 2: Statistical Analytics.
Computes historical ranking trends, visibility trends, moving averages,
growth/decline percentages, Z-score & IQR outlier detection, and reliable
historical price trends without fabricating missing data.
"""

from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional

from database import get_db_connection
from services.discovery_service import get_business_by_id


def _moving_average(values: List[Optional[float]], window: int) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    for i in range(len(values)):
        if values[i] is None:
            out.append(None)
            continue
        window_slice = [v for v in values[max(0, i - window + 1) : i + 1] if v is not None]
        if len(window_slice) < min(window, 2):
            out.append(None)
        else:
            out.append(round(statistics.mean(window_slice), 2))
    return out


def _detect_outliers(
    series: List[Dict[str, Any]],
    value_key: str,
    metric_label: str,
) -> List[Dict[str, Any]]:
    numeric_points = [p for p in series if p.get(value_key) is not None]
    if len(numeric_points) < 4:
        return []

    vals = [float(p[value_key]) for p in numeric_points]
    mean_val = statistics.mean(vals)
    stdev_val = statistics.pstdev(vals)
    sorted_vals = sorted(vals)
    n = len(sorted_vals)
    q1 = sorted_vals[n // 4]
    q3 = sorted_vals[(3 * n) // 4]
    iqr = q3 - q1
    lower_fence = q1 - 1.5 * iqr
    upper_fence = q3 + 1.5 * iqr

    outliers: List[Dict[str, Any]] = []
    for p in numeric_points:
        v = float(p[value_key])
        z_score = round((v - mean_val) / stdev_val, 2) if stdev_val > 0 else 0.0
        is_z_outlier = abs(z_score) >= 1.5
        is_iqr_outlier = iqr > 0 and (v < lower_fence or v > upper_fence)
        if is_z_outlier or is_iqr_outlier:
            direction = "above_baseline" if v > mean_val else "below_baseline"
            outliers.append(
                {
                    "observed_at": p["observed_at"],
                    "metric": metric_label,
                    "value": v,
                    "baseline_mean": round(mean_val, 2),
                    "z_score": z_score,
                    "direction": direction,
                    "method": "z_score_and_iqr" if (is_z_outlier and is_iqr_outlier) else ("z_score" if is_z_outlier else "iqr"),
                    "query": p.get("query"),
                }
            )
    return outliers


def _pct_change(old_val: Optional[float], new_val: Optional[float]) -> Optional[float]:
    if old_val is None or new_val is None or old_val == 0:
        return None
    return round(((new_val - old_val) / abs(old_val)) * 100, 2)


def get_statistical_analytics(
    business_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    query_filter: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    biz = get_business_by_id(business_id)
    if not biz:
        return None

    conn = get_db_connection()
    try:
        sql = """
            SELECT s.id, s.query, s.rank_position, s.visibility_score, s.is_demo,
                   s.observed_at, COALESCE(ds.name, 'Unknown') as source_name
            FROM serp_snapshots s
            LEFT JOIN data_sources ds ON s.data_source_id = ds.id
            WHERE s.business_id = ?
        """
        params: List[Any] = [business_id]
        if start_date:
            sql += " AND substr(s.observed_at, 1, 10) >= ?"
            params.append(start_date[:10])
        if end_date:
            sql += " AND substr(s.observed_at, 1, 10) <= ?"
            params.append(end_date[:10])
        if query_filter:
            sql += " AND s.query = ?"
            params.append(query_filter)
        sql += " ORDER BY s.observed_at ASC, s.id ASC"

        rows = [dict(r) for r in conn.execute(sql, tuple(params)).fetchall()]

        # Distinct queries available for filter dropdown
        q_rows = conn.execute(
            "SELECT DISTINCT query FROM serp_snapshots WHERE business_id = ? ORDER BY query ASC",
            (business_id,),
        ).fetchall()
        available_queries = [r["query"] for r in q_rows]

        # Positions from different searches are not a time series. Default to
        # one query so moving averages and growth compare like with like.
        query_counts = {q: sum(1 for row in rows if row["query"] == q) for q in available_queries}
        effective_query = query_filter or (max(query_counts, key=query_counts.get) if query_counts else None)
        if effective_query and not query_filter:
            rows = [r for r in rows if r["query"] == effective_query]

        ranks: List[Optional[float]] = [float(r["rank_position"]) if r["rank_position"] and r["rank_position"] > 0 else None for r in rows]
        visibilities: List[Optional[float]] = [float(r["visibility_score"]) if r["visibility_score"] is not None else None for r in rows]

        rank_sma3 = _moving_average(ranks, 3)
        rank_sma7 = _moving_average(ranks, 7)
        vis_sma3 = _moving_average(visibilities, 3)
        vis_sma7 = _moving_average(visibilities, 7)

        series: List[Dict[str, Any]] = []
        for idx, r in enumerate(rows):
            series.append(
                {
                    "snapshot_id": r["id"],
                    "date": r["observed_at"][:10],
                    "observed_at": r["observed_at"],
                    "query": r["query"],
                    "rank_position": r["rank_position"],
                    "visibility_score": r["visibility_score"],
                    "rank_sma3": rank_sma3[idx],
                    "rank_sma7": rank_sma7[idx],
                    "visibility_sma3": vis_sma3[idx],
                    "visibility_sma7": vis_sma7[idx],
                    "source_name": r["source_name"],
                    "is_demo": bool(r["is_demo"]),
                }
            )

        valid_vis = [v for v in visibilities if v is not None]
        valid_ranks = [rk for rk in ranks if rk is not None]

        visibility_growth_pct = None
        rank_improvement_pct = None
        period_comparison = None
        if len(valid_vis) >= 2:
            mid = len(valid_vis) // 2
            first_half_vis = statistics.mean(valid_vis[:mid])
            second_half_vis = statistics.mean(valid_vis[mid:])
            visibility_growth_pct = _pct_change(first_half_vis, second_half_vis)
            period_comparison = {
                "earliest_visibility": valid_vis[0],
                "latest_visibility": valid_vis[-1],
                "first_half_avg_visibility": round(first_half_vis, 2),
                "second_half_avg_visibility": round(second_half_vis, 2),
                "visibility_point_delta": round(valid_vis[-1] - valid_vis[0], 2),
            }

        if len(valid_ranks) >= 2:
            mid_r = len(valid_ranks) // 2
            first_half_rank = statistics.mean(valid_ranks[:mid_r])
            second_half_rank = statistics.mean(valid_ranks[mid_r:])
            # Lower rank number = better rank, so positive improvement means rank number decreased
            if first_half_rank > 0:
                rank_improvement_pct = round(((first_half_rank - second_half_rank) / first_half_rank) * 100, 2)

        rank_outliers = _detect_outliers(series, "rank_position", "rank_position")
        vis_outliers = _detect_outliers(series, "visibility_score", "visibility_score")

        # Historical price trend ONLY when >= 2 reliable observations exist
        price_sql = """
            SELECT id, item_name, price_amount, currency, source_name, is_demo, is_reliable, observed_at
            FROM price_observations
            WHERE business_id = ? AND is_reliable = 1
        """
        price_params: List[Any] = [business_id]
        if start_date:
            price_sql += " AND substr(observed_at, 1, 10) >= ?"
            price_params.append(start_date[:10])
        if end_date:
            price_sql += " AND substr(observed_at, 1, 10) <= ?"
            price_params.append(end_date[:10])
        price_sql += " ORDER BY observed_at ASC, id ASC"
        reliable_prices = [dict(r) for r in conn.execute(price_sql, tuple(price_params)).fetchall()]

        price_keys = {(p["item_name"], p["currency"]) for p in reliable_prices}
        price_trend_available = len(reliable_prices) >= 2 and len(price_keys) == 1
        price_change_pct = None
        price_outliers: List[Dict[str, Any]] = []
        if price_trend_available:
            price_change_pct = _pct_change(reliable_prices[0]["price_amount"], reliable_prices[-1]["price_amount"])
            price_outliers = _detect_outliers(reliable_prices, "price_amount", "price_amount")

        return {
            "business_id": business_id,
            "business_name": biz["name"],
            "is_demo": biz["is_demo"],
            "filters": {
                "start_date": start_date,
                "end_date": end_date,
                "query": effective_query,
                "available_queries": available_queries,
            },
            "snapshot_count": len(series),
            "series": series,
            "summary": {
                "visibility_growth_pct": visibility_growth_pct,
                "rank_improvement_pct": rank_improvement_pct,
                "rank_std_dev": round(statistics.pstdev(valid_ranks), 2) if len(valid_ranks) >= 2 else None,
                "visibility_std_dev": round(statistics.pstdev(valid_vis), 2) if len(valid_vis) >= 2 else None,
                "period_comparison": period_comparison,
            },
            "outliers": rank_outliers + vis_outliers + price_outliers,
            "price_history": {
                "available": price_trend_available,
                "reliable_observations_count": len(reliable_prices),
                "price_change_pct": price_change_pct,
                "observations": reliable_prices,
                "note": (
                    "Computed strictly from verified reliable price observations."
                    if price_trend_available
                    else "Insufficient reliable historical price observations (< 2 points). MarketIQ does not generate synthetic price history."
                ),
            },
        }
    finally:
        conn.close()
