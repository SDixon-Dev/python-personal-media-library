# ==============================================================
# OMDB CLIENT — fetches IMDb / Rotten Tomatoes ratings by IMDb id
# ==============================================================

"""Thin wrapper around the OMDb API - TMDB (see tmdb_client.py) doesn't
provide IMDb or Rotten Tomatoes ratings directly, so this is queried
separately (by IMDb id) purely to fill in those two rating fields."""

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
    """Pulls just the two ratings this app cares about out of OMDb's
    response - IMDb's own score, plus whichever Rotten Tomatoes rating (if
    any) OMDb has on file for the same film."""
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
