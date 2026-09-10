# ==============================================================
# ROUTER: SEARCH — TMDB search-as-you-type and result-preview endpoints
# ==============================================================

"""TMDB search endpoints - the "add a new film" flow's first two steps:

  1. GET /api/search           - live search-as-you-type dropdown results
  2. GET /api/search/{id}/preview - full details for one result, shown
                                    before the user commits to saving it

Neither of these touches the local database for writing - saving a
previewed film happens separately, via POST /api/films (see routers/films.py).
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.clients import tmdb_client
from backend.db import get_db
from backend.schemas import FilmPreview, SearchResult
from backend.services.film_service import build_search_preview

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=list[SearchResult])
async def search_movies(title: str) -> list[SearchResult]:
    """Live search-as-you-type: queries TMDB directly and returns up to 10
    matches, for the dropdown under the search box."""
    if not title.strip():
        return []

    results = await tmdb_client.search_movie(title)

    return [
        SearchResult(
            tmdb_id=result["id"],
            title=result.get("title", "Unknown title"),
            year=int(result["release_date"][:4]) if result.get("release_date") else None,
            poster_path=result.get("poster_path"),
        )
        for result in results[:10]
    ]


@router.get("/{tmdb_id}/preview", response_model=FilmPreview)
async def preview_movie(tmdb_id: int, db: Session = Depends(get_db)) -> FilmPreview:
    """Full details for one TMDB search result, shown in the preview overlay
    before the user chooses "Save to Collection" or "Add to Watchlist"."""
    try:
        return await build_search_preview(db, tmdb_id)
    except Exception as error:  # noqa: BLE001 - surfaced to the client as a clear error
        raise HTTPException(status_code=502, detail=f"Could not fetch details from TMDB: {error}") from error
