# ==============================================================
# ROUTER: FILMS — browse, edit, refresh, and delete film endpoints
# ==============================================================

"""The main film-browsing and film-editing endpoints - everything under
/api/films/... except editions (see routers/editions.py for those, kept
separate since they're nested under a film rather than being films
themselves).

Routes below, in the order they appear:
  GET  /api/films                    - the browse grid (filtering/sorting)
  GET  /api/films/filters            - what values to show in each filter dropdown
  GET  /api/films/{id}                - one film's full detail panel
  POST /api/films                    - save a newly-searched film
  PATCH /api/films/{id}               - edit a film's own fields (not editions)
  GET  /api/films/{id}/refresh/preview - "what would refreshing from TMDB change?"
  POST /api/films/{id}/refresh/confirm - actually apply that refresh
  DELETE /api/films/{id}              - remove a film entirely
  POST /api/films/{id}/watchlist/...  - the two ways a watchlist entry resolves

As with editions.py, this file is deliberately thin: it validates the
request, calls into services/film_service.py (or film_queries.py /
film_serializers.py) to do the real work, and turns the result (or a
FilmServiceError) into an HTTP response.
"""

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import Cut, CrewMember, Edition, EditionSound, Film, Genre
from backend.schemas import EditionFieldOptions, FilmCreateIn, FilmDetail, FilmFilters, FilmPatchIn, FilmSummary
from backend.services.film_queries import build_film_query
from backend.services.film_serializers import to_detail, to_summary
from backend.services.film_service import (
    FilmServiceError,
    apply_patch,
    apply_refresh,
    build_refresh_preview,
    create_film,
    delete_film,
    mark_watchlist_seen,
    mark_watchlist_bought,
)

router = APIRouter(prefix="/films", tags=["films"])


def _get_film_or_404(film_id: int, db: Session) -> Film:
    film = db.get(Film, film_id)
    if film is None:
        raise HTTPException(status_code=404, detail="Film not found")
    return film


@router.get("", response_model=list[FilmSummary])
def list_films(
    # Every one of these query-string parameters is optional; build_film_query()
    # (in services/film_queries.py) is what actually turns them into SQL.
    watched: bool | None = None,
    format: str | None = None,
    genres: list[str] = Query(default=[]),
    bbfc: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    director: str | None = None,
    aspect_ratio: str | None = None,
    sound_category: str | None = None,
    runtime_bucket: str | None = None,
    three_d: bool | None = None,
    sort: str = "title",
    q: str | None = None,
    watchlist: bool = False,
    db: Session = Depends(get_db),
) -> list[FilmSummary]:
    films = build_film_query(
        db,
        watched=watched,
        format=format,
        genres=genres,
        bbfc=bbfc,
        year_min=year_min,
        year_max=year_max,
        director=director,
        aspect_ratio=aspect_ratio,
        sound_category=sound_category,
        runtime_bucket=runtime_bucket,
        three_d=three_d,
        sort=sort,
        q=q,
        watchlist=watchlist,
    ).all()

    return [to_summary(film) for film in films]


@router.get("/filters", response_model=FilmFilters)
def get_filters(watchlist: bool = False, db: Session = Depends(get_db)) -> FilmFilters:
    """Every dropdown/button-group filter in the UI needs to know which
    values actually exist right now (no point offering a BBFC "18" filter
    if nothing in the collection is rated 18) - this runs one distinct-value
    query per filter and returns them all together in one response, scoped
    to whichever of Collection/Watchlist the user is currently browsing."""
    scoped_films = db.query(Film.id).filter(Film.is_watchlist == watchlist).subquery()

    genres = [
        row[0]
        for row in db.query(Genre.name)
        .filter(Genre.film_id.in_(db.query(scoped_films.c.id)))
        .distinct()
        .order_by(Genre.name)
        .all()
    ]
    bbfc_ratings = [
        row[0]
        for row in db.query(Cut.bbfc)
        .filter(Cut.bbfc.isnot(None))
        .filter(Cut.film_id.in_(db.query(scoped_films.c.id)))
        .distinct()
        .order_by(Cut.bbfc)
        .all()
    ]
    years = [
        row[0]
        for row in db.query(Film.year)
        .filter(Film.year.isnot(None))
        .filter(Film.is_watchlist == watchlist)
        .distinct()
        .order_by(Film.year.desc())
        .all()
    ]
    directors = [
        row[0]
        for row in db.query(CrewMember.name)
        .filter(CrewMember.role == "directors")
        .filter(CrewMember.film_id.in_(db.query(scoped_films.c.id)))
        .distinct()
        .order_by(CrewMember.name)
        .all()
    ]

    # Aspect ratio strings can carry a "(variable, ...)" qualifier - collapse
    # each raw value down to its leading ratio token so e.g. "2.40:1" and
    # "2.40:1 (variable, 1.78:1 in IMAX sequences)" show as one dropdown entry.
    raw_ratios = [
        row[0]
        for row in db.query(Edition.aspect_ratio)
        .filter(Edition.aspect_ratio.isnot(None))
        .filter(Edition.film_id.in_(db.query(scoped_films.c.id)))
        .distinct()
        .all()
    ]
    aspect_ratios = sorted(
        {
            match.group(1)
            for value in raw_ratios
            for match in [re.match(r"^([0-9]\.[0-9]{1,2}:1|16:9|4:3)", value)]
            if match
        }
    )

    return FilmFilters(
        genres=genres,
        bbfc_ratings=bbfc_ratings,
        years=years,
        directors=directors,
        aspect_ratios=aspect_ratios,
    )


@router.get("/edition-options", response_model=EditionFieldOptions)
def get_edition_field_options(db: Session = Depends(get_db)) -> EditionFieldOptions:
    """Every distinct value already typed into packaging/aspect_ratio/region/
    publisher/sound on any edition, so the add/edit edition form (see
    createEditionFieldset() in editions.js) can offer a dropdown of values
    already in use - picking one reuses its exact phrasing, rather than a
    hand-typed near-duplicate silently falling outside the filters above."""

    def distinct_values(column):
        return [row[0] for row in db.query(column).filter(column.isnot(None)).distinct().order_by(column).all()]

    return EditionFieldOptions(
        packaging=distinct_values(Edition.packaging),
        aspect_ratio=distinct_values(Edition.aspect_ratio),
        region=distinct_values(Edition.region),
        publisher=distinct_values(Edition.publisher),
        sound=distinct_values(EditionSound.value),
    )


@router.get("/{film_id}", response_model=FilmDetail)
def get_film(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    """The full detail panel, opened by clicking a poster tile."""
    return to_detail(_get_film_or_404(film_id, db))


@router.post("", response_model=FilmDetail, status_code=201)
async def add_film(payload: FilmCreateIn, db: Session = Depends(get_db)) -> FilmDetail:
    """Saves a film the user just previewed from search - either into the
    collection or onto the watchlist, depending on payload.is_watchlist."""
    try:
        film = await create_film(db, payload)
    except FilmServiceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not create film: {error}") from error

    return to_detail(film)


@router.patch("/{film_id}", response_model=FilmDetail)
def patch_film(film_id: int, payload: FilmPatchIn, db: Session = Depends(get_db)) -> FilmDetail:
    """Edits a film's own fields - watched status, notes, personal rating,
    date added. For editing an edition's fields (packaging, region, ...) see
    routers/editions.py instead."""
    film = _get_film_or_404(film_id, db)
    return to_detail(apply_patch(db, film, payload))


# --------------------------------------------------------------
# Refresh from TMDB: a two-step "preview, then confirm" flow
# --------------------------------------------------------------
# Re-fetching from TMDB can change ratings, poster, genres, etc. - rather
# than silently overwriting the user's data, the frontend first calls
# refresh_preview (read-only - shows what WOULD change) and only calls
# refresh_confirm (which actually writes it) if the user accepts.


@router.get("/{film_id}/refresh/preview", response_model=FilmDetail)
async def refresh_preview(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    """Read-only: fetches the latest TMDB data and returns what the film
    WOULD look like after refreshing, without saving anything yet."""
    film = _get_film_or_404(film_id, db)

    try:
        preview, _poster_path, _collection_name = await build_refresh_preview(film)
    except FilmServiceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not fetch details from TMDB: {error}") from error

    return preview


@router.post("/{film_id}/refresh/confirm", response_model=FilmDetail)
async def refresh_confirm(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    """Actually applies the refresh previewed above, overwriting the film's
    TMDB-sourced fields (but never the user's own notes/personal rating)."""
    film = _get_film_or_404(film_id, db)

    try:
        film = await apply_refresh(db, film)
    except FilmServiceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not refresh from TMDB: {error}") from error

    return to_detail(film)


@router.delete("/{film_id}", status_code=204)
def remove_film(film_id: int, db: Session = Depends(get_db)) -> None:
    """Deletes a film permanently. A snapshot is still kept in FilmHistory
    first (see delete_film() in film_service.py), so this is recoverable
    from the database directly even though there's no "undo" button in the UI."""
    film = _get_film_or_404(film_id, db)
    delete_film(db, film)


# --------------------------------------------------------------
# Watchlist resolution: a watchlist entry ends one of two ways
# --------------------------------------------------------------


@router.post("/{film_id}/watchlist/mark-seen", response_model=FilmDetail)
def watchlist_mark_seen(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    """Seen it: marks the film watched but keeps it on the watchlist until
    it's bought. Only "bought it" moves it into the collection."""
    film = _get_film_or_404(film_id, db)
    return to_detail(mark_watchlist_seen(db, film))


@router.post("/{film_id}/watchlist/mark-bought", response_model=FilmDetail)
def watchlist_mark_bought(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    """Bought it: promotes the film from the watchlist into the real
    collection (flips is_watchlist to False) so it can now have editions added."""
    film = _get_film_or_404(film_id, db)
    return to_detail(mark_watchlist_bought(db, film))
