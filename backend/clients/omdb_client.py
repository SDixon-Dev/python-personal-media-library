import json

import httpx

from backend.config import settings

BASE_URL = "https://www.omdbapi.com/"


async def get_omdb_movie(imdb_id: str) -> dict:
    """Retrieve OMDb information using a film's IMDb ID."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(BASE_URL, params={"apikey": settings.omdb_api_key, "i": imdb_id})
        response.raise_for_status()

        # Decode as UTF-8 explicitly rather than trusting auto-detected
        # encoding - see backend/clients/tmdb_client.py's _parse_json for why.
        data = json.loads(response.content.decode("utf-8"))

        if data.get("Response") == "False":
            raise ValueError(f"OMDb error: {data.get('Error', 'Unknown error')}")

        return data


def extract_ratings(omdb_data: dict) -> dict:
    """Extract IMDb and Rotten Tomatoes ratings from OMDb data. Ported as-is."""
    imdb_rating = omdb_data.get("imdbRating")

    if imdb_rating == "N/A":
        imdb_rating = None
    elif imdb_rating is not None:
        imdb_rating = float(imdb_rating)

    rotten_tomatoes = None

    for rating in omdb_data.get("Ratings", []):
        if rating.get("Source") == "Rotten Tomatoes":
            value = rating.get("Value", "")
            if value.endswith("%"):
                rotten_tomatoes = int(value.rstrip("%"))

    return {"imdb": imdb_rating, "rotten_tomatoes": rotten_tomatoes}
