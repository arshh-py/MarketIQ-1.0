"""
Layer 4: Research-Backed Conclusions.
Integrates real scholarly paper discovery via OpenAlex and Semantic Scholar.
Never fabricates papers, authors, abstracts, or citations, and never claims
that general academic research proves a local city-specific trend without support.
"""

from __future__ import annotations

import json
import html
import logging
import re
from typing import Any, Dict, List, Optional

import httpx

from config import settings
from database import get_db_connection, utc_now_iso
from services.analytics_basic import get_basic_analytics
from services.discovery_service import get_business_by_id

logger = logging.getLogger(__name__)


class ResearchProviderError(Exception):
    """Raised when scholarly paper retrieval fails or returns invalid data."""


def reconstruct_openalex_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> Optional[str]:
    """Reconstruct plain-text abstract from OpenAlex inverted index format."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return None
    words: Dict[int, str] = {}
    for token, positions in inverted_index.items():
        if isinstance(positions, list):
            for pos in positions:
                words[pos] = token
    if not words:
        return None
    return " ".join(words[idx] for idx in sorted(words.keys()))


def _build_research_query(biz: Dict[str, Any], override_query: Optional[str]) -> str:
    if override_query and override_query.strip():
        return override_query.strip()
    ind = biz["industry_name"].split("&")[0].strip().lower()
    if any(term in ind for term in ("healthcare", "hospital", "clinic")):
        return "hospital patient reviews quality healthcare"
    if "solar" in ind:
        return "solar photovoltaic panel performance manufacturing"
    return f"{ind} online reviews customer choice quality"


async def _search_crossref(query: str, max_papers: int) -> List[Dict[str, Any]]:
    """Use Crossref's public metadata as a fallback when another index is unavailable."""
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.get("https://api.crossref.org/works", params={"query.bibliographic": query, "rows": max_papers}, headers={"User-Agent": "MarketIQ/1.0"})
        if resp.status_code != 200:
            raise ResearchProviderError(f"Crossref API returned HTTP {resp.status_code}")
        items = resp.json().get("message", {}).get("items")
        if not isinstance(items, list):
            raise ResearchProviderError("Crossref response missing works")
    except (httpx.HTTPError, ValueError) as exc:
        raise ResearchProviderError("Crossref research service is unavailable") from exc
    papers = []
    for item in items:
        doi = item.get("DOI")
        titles = item.get("title") or []
        if not doi or not titles:
            continue
        date = item.get("published") or item.get("published-print") or item.get("created") or {}
        date_parts = date.get("date-parts") or [[]]
        authors = [" ".join(filter(None, [a.get("given"), a.get("family")])) for a in item.get("author", [])][:8]
        abstract = item.get("abstract")
        if abstract:
            abstract = html.unescape(re.sub(r"<[^>]+>", " ", abstract))
            abstract = re.sub(r"\s+", " ", abstract).strip()
        papers.append({"external_id": doi, "source_api": "crossref", "title": titles[0], "authors": authors,
                       "publication_year": date_parts[0][0] if date_parts[0] else None,
                       "venue": (item.get("container-title") or [None])[0], "doi": f"https://doi.org/{doi}",
                       "url": item.get("URL") or f"https://doi.org/{doi}", "abstract": abstract,
                       "citation_count": item.get("is-referenced-by-count"), "concepts": []})
    return papers


async def _search_openalex(query: str, max_papers: int) -> List[Dict[str, Any]]:
    url = "https://api.openalex.org/works"
    params: Dict[str, Any] = {
        "search": query,
        "per-page": max_papers,
        "filter": "has_abstract:true",
        "sort": "relevance_score:desc",
    }
    if settings.openalex_email:
        params["mailto"] = settings.openalex_email

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        resp = await client.get(url, params=params, headers={"User-Agent": "MarketIQ/1.0 (Evidence-Based BI)"})
    if resp.status_code != 200:
        raise ResearchProviderError(f"OpenAlex API returned HTTP {resp.status_code}")
    try:
        payload = resp.json()
    except Exception as exc:
        raise ResearchProviderError(f"OpenAlex returned invalid JSON: {exc}") from exc

    results = payload.get("results")
    if not isinstance(results, list):
        raise ResearchProviderError("OpenAlex response missing 'results' list")

    papers: List[Dict[str, Any]] = []
    for work in results:
        authors = [
            a.get("author", {}).get("display_name")
            for a in work.get("authorships", [])
            if a.get("author", {}).get("display_name")
        ][:8]
        doi = work.get("doi")
        primary_loc = work.get("primary_location") or {}
        landing_url = primary_loc.get("landing_page_url") or doi or work.get("id")
        venue = (primary_loc.get("source") or {}).get("display_name")
        abstract = reconstruct_openalex_abstract(work.get("abstract_inverted_index"))
        concepts = [c.get("display_name") for c in work.get("concepts", [])[:5] if c.get("display_name")]
        papers.append(
            {
                "external_id": work.get("id") or work.get("title", ""),
                "source_api": "openalex",
                "title": work.get("display_name") or work.get("title") or "Untitled Work",
                "authors": authors,
                "publication_year": work.get("publication_year"),
                "venue": venue,
                "doi": doi,
                "url": landing_url,
                "abstract": abstract,
                "citation_count": work.get("cited_by_count"),
                "concepts": concepts,
            }
        )
    return papers


async def _search_semantic_scholar(query: str, max_papers: int) -> List[Dict[str, Any]]:
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": query,
        "limit": max_papers,
        "fields": "paperId,title,authors,year,venue,url,abstract,citationCount,externalIds",
    }
    headers = {"User-Agent": "MarketIQ/1.0"}
    if settings.semantic_scholar_api_key:
        headers["x-api-key"] = settings.semantic_scholar_api_key

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        resp = await client.get(url, params=params, headers=headers)
    if resp.status_code != 200:
        raise ResearchProviderError(f"Semantic Scholar API returned HTTP {resp.status_code}")
    try:
        payload = resp.json()
    except Exception as exc:
        raise ResearchProviderError(f"Semantic Scholar returned invalid JSON: {exc}") from exc

    items = payload.get("data")
    if not isinstance(items, list):
        raise ResearchProviderError("Semantic Scholar response missing 'data' list")

    papers: List[Dict[str, Any]] = []
    for item in items:
        authors = [a.get("name") for a in item.get("authors", []) if a.get("name")][:8]
        ext_ids = item.get("externalIds") or {}
        doi = f"https://doi.org/{ext_ids['DOI']}" if ext_ids.get("DOI") else None
        papers.append(
            {
                "external_id": item.get("paperId") or item.get("title", ""),
                "source_api": "semantic_scholar",
                "title": item.get("title") or "Untitled Work",
                "authors": authors,
                "publication_year": item.get("year"),
                "venue": item.get("venue"),
                "doi": doi,
                "url": item.get("url") or doi,
                "abstract": item.get("abstract"),
                "citation_count": item.get("citationCount"),
                "concepts": [],
            }
        )
    return papers


def _extract_relevant_finding(paper: Dict[str, Any]) -> str:
    abstract = (paper.get("abstract") or "").strip()
    if not abstract:
        return f"Paper '{paper['title']}' does not provide a full abstract in the source index; review original link before drawing conclusions."

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", abstract) if len(s.strip()) > 30]
    if not sentences:
        return abstract[:400]

    signal_words = ("find", "show", "result", "impact", "effect", "significant", "visibility", "rating", "review", "price", "rank", "consumer", "market")
    ranked = sorted(
        sentences,
        key=lambda s: sum(1 for w in signal_words if w in s.lower()),
        reverse=True,
    )
    selected = ranked[:2]
    return " ".join(selected)[:600]


def _format_citation(paper: Dict[str, Any]) -> str:
    authors = paper.get("authors") or ["Unknown Author"]
    author_str = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
    year = paper.get("publication_year") or "n.d."
    venue = f" {paper['venue']}." if paper.get("venue") else ""
    link = paper.get("doi") or paper.get("url") or ""
    return f"{author_str} ({year}). {paper['title']}.{venue} {link}".strip()


def _compare_with_marketiq(paper: Dict[str, Any], basic: Dict[str, Any]) -> Dict[str, str]:
    biz = basic["business"]
    m = basic["metrics"]
    text = f"{paper['title']} {paper.get('abstract') or ''}".lower()

    city_mentioned = biz["location_name"].split(",")[0].lower() in text
    obs_notes: List[str] = []
    if any(k in text for k in ("rank", "search", "visibility", "seo", "click")) and m.get("average_visibility") is not None:
        obs_notes.append(f"MarketIQ observed average visibility {m['average_visibility']}/100 (best rank #{m.get('best_rank')}).")
    if any(k in text for k in ("review", "rating", "reputation", "trust")) and m.get("latest_rating") is not None:
        obs_notes.append(f"MarketIQ observed customer rating {m['latest_rating']}/5.")
    if any(k in text for k in ("price", "pricing", "willingness", "cost")) and m.get("percentage_difference_vs_market") is not None:
        obs_notes.append(f"MarketIQ observed price difference of {m['percentage_difference_vs_market']:+.1f}% vs peers.")

    if city_mentioned and obs_notes:
        support_level = "direct_contextual_alignment"
    elif obs_notes:
        support_level = "general_mechanism_only"
    else:
        support_level = "background_context_only"

    comparison = (
        " ".join(obs_notes)
        if obs_notes
        else f"No direct metric overlap in current observations for {biz['name']}; treat as broader sector background."
    )
    if not city_mentioned:
        comparison += f" Note: This paper does not study {biz['location_name']} specifically and therefore does not prove a local market trend."

    recommendation = (
        f"Use the mechanism discussed in '{paper['title'][:80]}' as a testable hypothesis for {biz['name']} and validate with local MarketIQ snapshots."
    )
    return {
        "support_level": support_level,
        "marketiq_comparison": comparison,
        "evidence_recommendation": recommendation,
    }


async def discover_research_for_business(
    business_id: int,
    query: Optional[str] = None,
    max_papers: int = 5,
    provider_override: Optional[str] = None,
) -> Dict[str, Any]:
    biz = get_business_by_id(business_id)
    if not biz:
        raise ValueError("Business not found")
    basic = get_basic_analytics(business_id)
    search_query = _build_research_query(biz, query)
    provider = (provider_override or settings.research_provider or "openalex").lower()

    providers = {"openalex": _search_openalex, "semantic_scholar": _search_semantic_scholar, "crossref": _search_crossref}
    if provider not in providers:
        raise ResearchProviderError("Unsupported academic source")
    fallback_reason = None
    try:
        papers = await providers[provider](search_query, max_papers)
    except (ResearchProviderError, httpx.HTTPError) as exc:
        if provider == "crossref":
            raise ResearchProviderError(str(exc)) from exc
        fallback_reason = f"{provider} unavailable; Crossref was used instead."
        try:
            papers = await _search_crossref(search_query, max_papers)
        except ResearchProviderError as fallback_exc:
            raise ResearchProviderError(f"Academic sources are unavailable ({exc}; {fallback_exc})") from fallback_exc
        provider = "crossref"

    if not papers:
        return {"business_id": business_id, "business_name": biz["name"], "query": search_query,
                "provider": provider, "papers_found": 0, "findings": get_research_for_business(business_id),
                "warning": "No new papers found; previous findings are retained."}

    now = utc_now_iso()
    conn = get_db_connection()
    stored_findings: List[Dict[str, Any]] = []
    try:
        c = conn.cursor()
        # Replace previous findings for this business if refreshing with new search
        c.execute("DELETE FROM research_findings WHERE business_id = ?", (business_id,))

        for idx, p in enumerate(papers):
            c.execute(
                """INSERT INTO research_papers
                   (external_id, source_api, title, authors_json, publication_year, venue,
                    doi, url, abstract, citation_count, concepts_json, fetched_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(external_id, source_api) DO UPDATE SET
                   title=excluded.title, abstract=COALESCE(excluded.abstract, research_papers.abstract),
                   citation_count=excluded.citation_count, fetched_at=excluded.fetched_at""",
                (
                    p["external_id"],
                    p["source_api"],
                    p["title"],
                    json.dumps(p["authors"]),
                    p.get("publication_year"),
                    p.get("venue"),
                    p.get("doi"),
                    p.get("url"),
                    p.get("abstract"),
                    p.get("citation_count"),
                    json.dumps(p.get("concepts", [])),
                    now,
                ),
            )
            paper_row = c.execute(
                "SELECT id FROM research_papers WHERE external_id = ? AND source_api = ?",
                (p["external_id"], p["source_api"]),
            ).fetchone()
            paper_id = paper_row["id"]

            extracted = _extract_relevant_finding(p)
            comp = _compare_with_marketiq(p, basic)
            citation = _format_citation(p)
            relevance = round(max(0.2, 1.0 - idx * 0.12), 2)

            c.execute(
                """INSERT INTO research_findings
                   (business_id, paper_id, relevance_score, extracted_finding,
                    marketiq_comparison, evidence_recommendation, citation_text,
                    support_level, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    business_id,
                    paper_id,
                    relevance,
                    extracted,
                    comp["marketiq_comparison"],
                    comp["evidence_recommendation"],
                    citation,
                    comp["support_level"],
                    now,
                ),
            )
            finding_id = c.lastrowid
            stored_findings.append(
                {
                    "id": finding_id,
                    "paper_id": paper_id,
                    "source_api": p["source_api"],
                    "title": p["title"],
                    "authors": p["authors"],
                    "publication_year": p.get("publication_year"),
                    "venue": p.get("venue"),
                    "doi": p.get("doi"),
                    "url": p.get("url"),
                    "abstract": p.get("abstract"),
                    "citation_count": p.get("citation_count"),
                    "relevance_score": relevance,
                    "extracted_finding": extracted,
                    "marketiq_comparison": comp["marketiq_comparison"],
                    "evidence_recommendation": comp["evidence_recommendation"],
                    "citation_text": citation,
                    "support_level": comp["support_level"],
                    "created_at": now,
                }
            )
        conn.commit()
    finally:
        conn.close()

    return {
        "business_id": business_id,
        "business_name": biz["name"],
        "query": search_query,
        "provider": provider,
        "papers_found": len(stored_findings),
        "findings": stored_findings,
        "warning": fallback_reason,
    }


def get_research_for_business(business_id: int) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT rf.*, rp.external_id, rp.source_api, rp.title, rp.authors_json,
                   rp.publication_year, rp.venue, rp.doi, rp.url, rp.abstract,
                   rp.citation_count
            FROM research_findings rf
            JOIN research_papers rp ON rf.paper_id = rp.id
            WHERE rf.business_id = ?
            ORDER BY rf.relevance_score DESC, rf.id ASC
            """,
            (business_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["authors"] = json.loads(d.pop("authors_json") or "[]")
            out.append(d)
        return out
    finally:
        conn.close()
