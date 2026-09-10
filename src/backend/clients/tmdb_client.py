# ==============================================================
# TMDB CLIENT — one function per TMDB API call, raw JSON responses
# ==============================================================

"""Thin wrapper around TMDB's (The Movie Database) HTTP API - every function
here is one API call, returning TMDB's raw JSON response with no
interpretation. services/film_service.py is what turns these raw responses
into a Film the app can save; this file just knows how to fetch the data.
"""

import json

import httpx

from backend.config import settings

BASE_URL = "https://api.themoviedb.org/3"


def _headers() -> dict[str, str]:
    return {
        "accept": "application/json",
        "Authorization": f"Bearer {settings.tmdb_bearer_token}",
    }


def _parse_json(response: httpx.Response) -> dict:
    """Decode the response body as UTF-8 explicitly.

    JSON is required to be UTF-8 (RFC 8259) and TMDB always sends it that
    way, but relying on auto-detected encoding is exactly what caused
    mojibake (e.g. "Małgorzata" -> garbled) in an earlier version of this
    client, whenever a response's charset wasn't guessed correctly. Decoding
    the raw bytes as UTF-8 ourselves removes that guesswork entirely.
    """
    return json.loads(response.content.decode("utf-8"))


async def search_movie(title: str) -> list[dict]:
    """Powers the search-as-you-type dropdown - returns TMDB's raw list of
    matching films for a typed title."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{BASE_URL}/search/movie", headers=_headers(), params={"query": title})
        response.raise_for_status()
        return _parse_json(response)["results"]


async def get_movie_details(movie_id: int) -> dict:
    """Core details for one film (title, year, overview, rating, genres,
    which collection it belongs to, ...) - the main call behind both the
    search preview and the "refresh from TMDB" flow."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{BASE_URL}/movie/{movie_id}", headers=_headers())
        response.raise_for_status()
        return _parse_json(response)


async def get_movie_external_ids(movie_id: int) -> dict:
    """Just the IMDb id for a film, used to cross-reference OMDb (see
    omdb_client.py) for ratings TMDB doesn't have."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{BASE_URL}/movie/{movie_id}/external_ids", headers=_headers())
        response.raise_for_status()
        return _parse_json(response)


async def get_movie_credits(movie_id: int) -> dict:
    """Cast and crew for a film."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{BASE_URL}/movie/{movie_id}/credits", headers=_headers())
        response.raise_for_status()
        return _parse_json(response)


async def get_movie_release_dates(movie_id: int) -> dict:
    """Release info per country, including age certifications - used by
    get_uk_certification() below to find the UK/BBFC rating specifically."""
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(f"{BASE_URL}/movie/{movie_id}/release_dates", headers=_headers())
        response.raise_for_status()
        return _parse_json(response)


async def get_uk_certification(movie_id: int) -> str | None:
    """Return the most suitable UK BBFC classification for a movie.

    Prefers theatrical release types (3, 2) before falling back to physical
    (5), then any UK certification at all - TMDB records several release
    "types" per country (theatrical, digital, physical, ...) and they don't
    always carry the same certification.
    """
    release_data = await get_movie_release_dates(movie_id)

    for region in release_data.get("results", []):
        if region.get("iso_3166_1") != "GB":
            continue

        release_dates = region.get("release_dates", [])
        preferred_types = [3, 2, 5]

        for release_type in preferred_types:
            for release in release_dates:
                if release.get("type") != release_type:
                    continue

                certification = release.get("certification", "").strip()
                if certification:
                    return certification

        for release in release_dates:
            certification = release.get("certification", "").strip()
            if certification:
                return certification

    return None


async def download_poster(poster_path: str, movie_id: int) -> str:
    """Download a movie poster into the app's poster storage, keyed by TMDB id."""
    image_url = f"https://image.tmdb.org/t/p/w500{poster_path}"

    settings.poster_folder.mkdir(parents=True, exist_ok=True)
    file_path = settings.poster_folder / f"{movie_id}.jpg"

    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(image_url)
        response.raise_for_status()
        file_path.write_bytes(response.content)

    return f"{movie_id}.jpg"
