import logging
import os
import aiohttp

GREPWORDS_API_KEY = os.getenv("GREPWORDS_API_KEY")


async def fetch_search_volume(keyword: str) -> int:
    if not GREPWORDS_API_KEY:
        return 0
    url = "https://data.grepwords.com/v1/keywords/lookup"
    headers = {
        "accept": "application/json",
        "api_key": GREPWORDS_API_KEY,
        "Content-Type": "application/json",
    }
    payload = {"term": keyword, "country": "us", "language": "en"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as response:
                data = await response.json()
                if response.status == 200 and data and "data" in data:
                    return int(data["data"].get("volume", 0) or 0)
                logging.warning(f"No search volume data found for '{keyword}'. Status: {response.status}")
                return 0
    except Exception as exc:
        logging.warning(f"Search volume lookup failed for '{keyword}': {exc}")
        return 0
