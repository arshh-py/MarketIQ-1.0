"""Live map listings for a product research query; listings do not prove demand."""

from datetime import datetime, timezone
from math import isfinite
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from config import settings

router = APIRouter(prefix="/api", tags=["product-places"])


class ProductPlacesRequest(BaseModel):
    product: str = Field(min_length=1, max_length=120)
    location: str = Field(min_length=1, max_length=120)
    place_type: str = Field(default="", max_length=120)
    country: str = Field(default="in", pattern=r"^[A-Za-z]{2}$")


@router.post("/product-places")
async def find_product_places(request: ProductPlacesRequest):
    if not settings.scrapingdog_api_key:
        raise HTTPException(status_code=503, detail="Scrapingdog API key is not configured.")
    product, location, place_type = request.product.strip(), request.location.strip(), request.place_type.strip()
    if not product or not location:
        raise HTTPException(status_code=422, detail="Product and location are required.")
    # A place type searches for that type of potential customer. Without it,
    # search for listings related to the product. Neither establishes demand.
    query = f"{place_type or product} in {location}"
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            response = await client.get("https://api.scrapingdog.com/google_maps", params={
                "api_key": settings.scrapingdog_api_key, "query": query,
                "country": request.country.lower(), "language": "en", "type": "search",
            })
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="Maps search timed out. Please retry.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Maps search could not reach its provider.") from exc
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Maps provider returned HTTP {response.status_code}; check access and credits.")
    try:
        payload = response.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="Maps provider returned invalid JSON.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("search_results"), list):
        raise HTTPException(status_code=502, detail="Maps provider returned an unexpected response.")
    places, seen = [], set()
    for item in payload["search_results"]:
        if not isinstance(item, dict) or not isinstance(item.get("title"), str) or not item["title"].strip():
            continue
        gps = item.get("gps_coordinates") or {}
        try:
            lat, lng = float(gps.get("latitude")), float(gps.get("longitude"))
        except (TypeError, ValueError, AttributeError):
            continue
        if not isfinite(lat) or not isfinite(lng) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
            continue
        place_id = item.get("place_id") if isinstance(item.get("place_id"), str) else None
        identity = place_id or (item["title"].casefold(), lat, lng)
        if identity in seen:
            continue
        seen.add(identity)
        map_params = {"api": "1", "query": f"{item['title']} {item.get('address') or ''}"}
        if place_id:
            map_params["query_place_id"] = place_id
        places.append({"name": item["title"], "address": item.get("address"), "category": item.get("type"),
                       "latitude": lat, "longitude": lng, "rating": item.get("rating"), "reviews": item.get("reviews"),
                       "maps_url": "https://www.google.com/maps/search/?" + urlencode(map_params)})
    return {"product": product, "location": location, "place_type": place_type, "query": query,
            "provider": "Scrapingdog Google Maps Search", "collected_at": datetime.now(timezone.utc).isoformat(),
            "places": places, "returned_count": len(payload["search_results"]),
            "note": "Map listings are leads for investigation; demand or product need is not verified."}
