"""
Layer 3: AI Business Intelligence.
Integrates configurable external LLM APIs (OpenAI-compatible, Gemini, Anthropic, Ollama).
Strictly separates Verified Facts, Statistical Findings, AI Interpretations, and
Uncertain Predictions, linking recommendations to underlying observation IDs.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import httpx

from config import settings
from database import get_db_connection, utc_now_iso
from services.analytics_basic import get_basic_analytics
from services.analytics_stats import get_statistical_analytics

logger = logging.getLogger(__name__)


class AIProviderError(Exception):
    """Raised when an external LLM API returns an error or invalid payload."""


def _build_evidence_context(business_id: int, focus_question: Optional[str]) -> Dict[str, Any]:
    basic = get_basic_analytics(business_id)
    if not basic:
        raise ValueError("Business not found")
    stats = get_statistical_analytics(business_id)

    snapshot_ids = [s["snapshot_id"] for s in (stats or {}).get("series", [])][-20:]
    return {
        "business": basic["business"],
        "metrics": basic["metrics"],
        "serp_rankings": basic["serp_rankings"][:10],
        "prices": basic["prices"][:10],
        "reviews": basic["reviews"][:5],
        "competitor_comparison": basic["competitor_comparison"][:5],
        "data_gaps": basic["data_gaps"],
        "statistical_summary": (stats or {}).get("summary", {}),
        "outliers": (stats or {}).get("outliers", []),
        "price_history_meta": {
            "available": (stats or {}).get("price_history", {}).get("available", False),
            "price_change_pct": (stats or {}).get("price_history", {}).get("price_change_pct"),
            "count": (stats or {}).get("price_history", {}).get("reliable_observations_count", 0),
        },
        "snapshot_ids": snapshot_ids,
        "focus_question": focus_question,
    }


def _demo_evidence_analysis(ctx: Dict[str, Any]) -> Dict[str, Any]:
    biz = ctx["business"]
    m = ctx["metrics"]
    stat = ctx["statistical_summary"]
    outliers = ctx["outliers"]
    comps = ctx["competitor_comparison"]
    snap_ids = ctx["snapshot_ids"]

    verified_facts: List[Dict[str, Any]] = [
        {
            "statement": f"{biz['name']} operates in {biz['industry_name']} ({biz['location_name']}) with source '{biz.get('data_source_name') or 'SERP'}' (last collected {biz['last_collected_at'][:10]}).",
            "observation_ids": snap_ids[:3],
            "is_demo": biz["is_demo"],
        }
    ]
    if m.get("best_rank") is not None:
        verified_facts.append(
            {
                "statement": f"Observed SERP positions span {m['ranked_queries_count']} ranked queries with best rank #{m['best_rank']} and average visibility {m['average_visibility']}/100.",
                "observation_ids": snap_ids[:5],
                "is_demo": biz["is_demo"],
            }
        )
    if m.get("average_price") is not None:
        price_stmt = f"Observed average listed price is {m['currency']} {m['average_price']}."
        if m.get("market_average_price") is not None:
            price_stmt += f" Peer market average is {m['currency']} {m['market_average_price']} ({m['percentage_difference_vs_market']:+.2f}% difference)."
        verified_facts.append({"statement": price_stmt, "observation_ids": snap_ids[:2], "is_demo": biz["is_demo"]})
    if m.get("latest_rating") is not None:
        verified_facts.append(
            {
                "statement": f"Observed rating is {m['latest_rating']}/5 across {m['latest_review_count'] or 'unspecified'} reviews.",
                "observation_ids": snap_ids[:2],
                "is_demo": biz["is_demo"],
            }
        )
    for gap in ctx.get("data_gaps", []):
        verified_facts.append({"statement": f"Data gap: {gap}", "observation_ids": [], "is_demo": biz["is_demo"]})

    statistical_findings: List[Dict[str, Any]] = []
    if stat.get("visibility_growth_pct") is not None:
        statistical_findings.append(
            {
                "finding": f"Visibility shifted by {stat['visibility_growth_pct']:+.2f}% between the earlier and recent observation halves.",
                "metric": "visibility_growth_pct",
                "value": stat["visibility_growth_pct"],
                "observation_ids": snap_ids,
            }
        )
    if stat.get("rank_improvement_pct") is not None:
        statistical_findings.append(
            {
                "finding": f"Average ranking position changed by {stat['rank_improvement_pct']:+.2f}% (positive indicates movement toward rank #1).",
                "metric": "rank_improvement_pct",
                "value": stat["rank_improvement_pct"],
                "observation_ids": snap_ids,
            }
        )
    if outliers:
        statistical_findings.append(
            {
                "finding": f"Detected {len(outliers)} statistical outlier(s) via Z-score / IQR fences; latest outlier at {outliers[-1]['observed_at'][:10]} ({outliers[-1]['metric']}={outliers[-1]['value']}, z={outliers[-1]['z_score']}).",
                "metric": "outlier_count",
                "value": len(outliers),
                "observation_ids": snap_ids,
            }
        )
    if not statistical_findings:
        statistical_findings.append(
            {
                "finding": "Insufficient longitudinal observations for trend or outlier significance; collect additional dated snapshots.",
                "metric": "snapshot_count",
                "value": len(snap_ids),
                "observation_ids": snap_ids,
            }
        )

    ai_interpretations: List[Dict[str, Any]] = []
    if m.get("percentage_difference_vs_market") is not None:
        pct = m["percentage_difference_vs_market"]
        pos_label = "premium-priced" if pct > 10 else ("value-positioned" if pct < -10 else "market-aligned")
        ai_interpretations.append(
            {
                "interpretation": f"{biz['name']} appears {pos_label} ({pct:+.1f}% vs peer average), which shapes conversion sensitivity relative to organic SERP rank.",
                "basis": "Price differential and SERP rank observations",
            }
        )
    if m.get("average_visibility") is not None:
        vis = m["average_visibility"]
        ai_interpretations.append(
            {
                "interpretation": (
                    "Strong top-of-page visibility creates organic acquisition leverage."
                    if vis >= 65
                    else "Mid-SERP visibility indicates room to capture higher click share via local intent optimization."
                ),
                "basis": f"Average visibility score {vis}/100",
            }
        )

    uncertain_predictions: List[Dict[str, Any]] = [
        {
            "prediction": "Improving top-3 local keyword coverage could increase organic discovery share over the next 30-60 days, assuming competitor bidding and search demand remain stable.",
            "confidence": "low-to-moderate",
            "caveat": "Uncertain prediction: SERP volatility, seasonality, and unmeasured offline brand demand are not captured in snapshots alone.",
        }
    ]

    strengths = []
    weaknesses = []
    if m.get("best_rank") is not None and m["best_rank"] <= 3:
        strengths.append(f"Top-3 SERP presence (#{m['best_rank']})")
    elif m.get("best_rank") is not None:
        weaknesses.append(f"Best observed SERP position is #{m['best_rank']} (outside top 3)")
    if m.get("latest_rating") is not None and m["latest_rating"] >= 4.4:
        strengths.append(f"High observed rating ({m['latest_rating']}/5)")
    if not biz.get("services"):
        weaknesses.append("Limited structured service metadata extracted from SERP")

    competitor_comparison = {
        "target_strengths": strengths or ["Established local SERP presence"],
        "target_weaknesses": weaknesses or ["Limited longitudinal observations so far"],
        "notable_peers": [
            {
                "name": c["name"],
                "average_rank": c["average_rank"],
                "average_visibility": c["average_visibility"],
                "average_price": c["average_price"],
            }
            for c in comps[:4]
        ],
    }

    recommendations: List[Dict[str, Any]] = []
    if m.get("best_rank") is None or m["best_rank"] > 3:
        recommendations.append(
            {
                "title": "Target top-3 organic placement on core local queries",
                "action": f"Optimize landing pages and structured local schema for '{biz['industry_name']}' in {biz['location_name']}.",
                "priority": "high",
                "supporting_observation_ids": snap_ids[:3],
                "evidence_summary": f"Current best rank is #{m.get('best_rank') or 'unranked'} with visibility {m.get('average_visibility') or 0}/100.",
            }
        )
    if m.get("percentage_difference_vs_market") is not None and m["percentage_difference_vs_market"] > 10:
        recommendations.append(
            {
                "title": "Justify price premium with transparent value tiers",
                "action": "Highlight bundled inclusions or entry-level offerings on SERP-indexed pages to match mid-market peers.",
                "priority": "medium",
                "supporting_observation_ids": snap_ids[:2],
                "evidence_summary": f"Observed price is {m['percentage_difference_vs_market']:+.1f}% above peer average.",
            }
        )
    recommendations.append(
        {
            "title": "Build longitudinal snapshot cadence",
            "action": "Schedule weekly SERP refreshes and verify pricing/reviews regularly so statistical trend confidence improves.",
            "priority": "medium",
            "supporting_observation_ids": snap_ids,
            "evidence_summary": f"Analysis currently rests on {len(snap_ids)} stored snapshot(s).",
        }
    )

    return {
        "verified_facts": verified_facts,
        "statistical_findings": statistical_findings,
        "ai_interpretations": ai_interpretations,
        "uncertain_predictions": uncertain_predictions,
        "competitor_comparison": competitor_comparison,
        "recommendations": recommendations,
    }


def _parse_llm_json(raw_text: str) -> Dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    data = json.loads(cleaned)
    required_keys = [
        "verified_facts",
        "statistical_findings",
        "ai_interpretations",
        "uncertain_predictions",
        "recommendations",
    ]
    for key in required_keys:
        if key not in data:
            raise AIProviderError(f"LLM JSON missing required key '{key}'")
    return data


def _scrapingdog_assistant_text(payload: Any) -> str:
    if not isinstance(payload, dict) or not isinstance(payload.get("conversation"), list):
        raise AIProviderError("Scrapingdog AI returned an invalid conversation response")
    assistants = [m for m in payload["conversation"] if isinstance(m, dict) and m.get("role") == "assistant"]
    if not assistants:
        raise AIProviderError("Scrapingdog AI returned no assistant response")
    content = assistants[-1].get("content")
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if isinstance(block.get("text"), str):
                    parts.append(block["text"])
                if isinstance(block.get("items"), list):
                    parts.extend(str(item) for item in block["items"] if isinstance(item, str))
        text = "\n".join(parts)
    else:
        text = ""
    if not text.strip():
        raise AIProviderError("Scrapingdog AI returned an empty answer")
    return text


def _google_ai_mode_analysis(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict) or not isinstance(payload.get("text_blocks"), list):
        raise AIProviderError("Scrapingdog Google AI returned an invalid response")
    parts = []
    for block in payload["text_blocks"]:
        if not isinstance(block, dict):
            continue
        text = block.get("snippet") or block.get("text")
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
        for item in block.get("items", []):
            if isinstance(item, dict):
                text = item.get("snippet") or item.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append("• " + text.strip())
    if not parts:
        raise AIProviderError("Scrapingdog Google AI returned no answer; try again")
    sources = []
    for reference in payload.get("references", []):
        if isinstance(reference, dict):
            link = reference.get("link") or ""
            if isinstance(link, str) and link.startswith(("https://", "http://")):
                sources.append({"title": reference.get("title") or link, "url": link})
    return {"verified_facts": [], "statistical_findings": [],
            "ai_interpretations": [{"interpretation": "\n\n".join(parts),
                "basis": "Google AI Mode via Scrapingdog; may incorporate external web sources. Check all claims against cited sources and stored observations.",
                "sources": sources[:12]}], "uncertain_predictions": [], "recommendations": [], "competitor_comparison": {}}


async def _call_external_llm(ctx: Dict[str, Any]) -> Dict[str, Any]:
    system_prompt = (
        "You are MarketIQ's evidence-based business intelligence analyst. "
        "Analyze ONLY the provided JSON observations. Never invent numbers, prices, reviews, or rankings. "
        "Return strict JSON with keys: verified_facts (list of {statement, observation_ids}), "
        "statistical_findings (list of {finding, metric, value, observation_ids}), "
        "ai_interpretations (list of {interpretation, basis}), "
        "uncertain_predictions (list of {prediction, confidence, caveat}), "
        "competitor_comparison ({target_strengths, target_weaknesses, notable_peers}), "
        "recommendations (list of {title, action, priority, supporting_observation_ids, evidence_summary})."
    )
    user_prompt = json.dumps(ctx, ensure_ascii=False)
    provider = settings.llm_provider

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        if provider == "scrapingdog":
            compact = {**ctx, "serp_rankings": ctx["serp_rankings"][:4], "prices": ctx["prices"][:3],
                       "reviews": ctx["reviews"][:2], "competitor_comparison": ctx["competitor_comparison"][:3],
                       "outliers": ctx["outliers"][:3]}
            prompt = ("Analyze the market position, competitors, strengths, risks and opportunities of the following brand. "
                      "Distinguish supplied observations from external claims and cite sources. "
                      "Missing observations do not mean zero visibility, no reviews, zero market share, or that the business is new. "
                      "Do not infer a physical location, operations, ownership, prices, ratings, or market share without evidence; "
                      "treat the provided business name as an unverified search candidate and state uncertainty. "
                      "Evidence: " + json.dumps(compact, ensure_ascii=True, separators=(",", ":")))
            try:
                country = (ctx.get("business", {}).get("country_code") or "in").lower()
                resp = await client.post("https://api.scrapingdog.com/google/ai_mode", json={"api_key": settings.scrapingdog_api_key, "query": prompt, "country": country, "language": "en"}, timeout=90.0)
            except httpx.TimeoutException as exc:
                raise AIProviderError("Scrapingdog AI request timed out") from exc
            except httpx.HTTPError as exc:
                raise AIProviderError("Scrapingdog AI request failed; check connectivity") from exc
            if resp.status_code != 200:
                raise AIProviderError(f"Scrapingdog AI returned HTTP {resp.status_code}; check plan access, credits and key")
            try:
                payload = resp.json()
                parsed = _google_ai_mode_analysis(payload)
            except ValueError as exc:
                raise AIProviderError("Scrapingdog AI returned invalid JSON") from exc
            return {"parsed": parsed, "raw": json.dumps(payload, ensure_ascii=False), "model": "Google AI Mode via Scrapingdog (model unspecified)"}

        if provider in {"openai", "ollama"}:
            headers = {"Content-Type": "application/json"}
            if settings.llm_api_key:
                headers["Authorization"] = f"Bearer {settings.llm_api_key}"
            resp = await client.post(
                f"{settings.llm_base_url}/chat/completions",
                headers=headers,
                json={
                    "model": settings.llm_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                },
            )
            if resp.status_code != 200:
                raise AIProviderError(f"LLM API returned HTTP {resp.status_code}: {resp.text[:250]}")
            raw_content = resp.json()["choices"][0]["message"]["content"]
            return {"parsed": _parse_llm_json(raw_content), "raw": raw_content}

        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.llm_model}:generateContent"
            resp = await client.post(
                url,
                params={"key": settings.llm_api_key},
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\nDATA:\n{user_prompt}"}]}],
                    "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
                },
            )
            if resp.status_code != 200:
                raise AIProviderError(f"Gemini API returned HTTP {resp.status_code}: {resp.text[:250]}")
            raw_content = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return {"parsed": _parse_llm_json(raw_content), "raw": raw_content}

        if provider == "anthropic":
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.llm_api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.llm_model,
                    "max_tokens": 1500,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
            )
            if resp.status_code != 200:
                raise AIProviderError(f"Anthropic API returned HTTP {resp.status_code}: {resp.text[:250]}")
            raw_content = resp.json()["content"][0]["text"]
            return {"parsed": _parse_llm_json(raw_content), "raw": raw_content}

    raise AIProviderError(f"Unsupported LLM provider: {provider}")


async def generate_ai_intelligence(
    business_id: int,
    focus_question: Optional[str] = None,
) -> Dict[str, Any]:
    ctx = _build_evidence_context(business_id, focus_question)
    if settings.is_llm_demo:
        raise AIProviderError(
            "AI analysis is unavailable: configure an external LLM provider and API key, and set DEMO_MODE=false."
        )
    is_demo = 0
    provider = settings.llm_provider
    llm_out = await _call_external_llm(ctx)
    model = llm_out.get("model", settings.llm_model)
    parsed = llm_out["parsed"]
    raw_response = llm_out["raw"]

    now = utc_now_iso()
    conn = get_db_connection()
    try:
        c = conn.cursor()
        c.execute(
            """INSERT INTO ai_analyses
               (business_id, provider, model, prompt_summary, is_demo,
                verified_facts_json, statistical_findings_json, ai_interpretations_json,
                uncertain_predictions_json, recommendations_json, competitor_comparison_json,
                evidence_snapshot_ids_json, raw_response, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                business_id,
                provider,
                model,
                focus_question or "Full business intelligence synthesis",
                is_demo,
                json.dumps(parsed.get("verified_facts", [])),
                json.dumps(parsed.get("statistical_findings", [])),
                json.dumps(parsed.get("ai_interpretations", [])),
                json.dumps(parsed.get("uncertain_predictions", [])),
                json.dumps(parsed.get("recommendations", [])),
                json.dumps(parsed.get("competitor_comparison", {})),
                json.dumps(ctx["snapshot_ids"]),
                raw_response,
                now,
            ),
        )
        analysis_id = c.lastrowid
        conn.commit()
    finally:
        conn.close()

    return get_ai_analysis_by_id(analysis_id)


def _hydrate_analysis(row) -> Dict[str, Any]:
    d = dict(row)
    return {
        "id": d["id"],
        "business_id": d["business_id"],
        "provider": d["provider"],
        "model": d["model"],
        "prompt_summary": d["prompt_summary"],
        "is_demo": bool(d["is_demo"]),
        "verified_facts": json.loads(d["verified_facts_json"]),
        "statistical_findings": json.loads(d["statistical_findings_json"]),
        "ai_interpretations": json.loads(d["ai_interpretations_json"]),
        "uncertain_predictions": json.loads(d["uncertain_predictions_json"]),
        "recommendations": json.loads(d["recommendations_json"]),
        "competitor_comparison": json.loads(d["competitor_comparison_json"]),
        "evidence_snapshot_ids": json.loads(d["evidence_snapshot_ids_json"]),
        "created_at": d["created_at"],
    }


def get_ai_analysis_by_id(analysis_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM ai_analyses WHERE id = ?", (analysis_id,)).fetchone()
        return _hydrate_analysis(row) if row else None
    finally:
        conn.close()


def get_ai_analyses_for_business(business_id: int) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM ai_analyses WHERE business_id = ? ORDER BY created_at DESC, id DESC",
            (business_id,),
        ).fetchall()
        return [_hydrate_analysis(r) for r in rows]
    finally:
        conn.close()
