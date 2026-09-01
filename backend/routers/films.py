from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import Cut, Film, Genre
from backend.schemas import FilmCreateIn, FilmDetail, FilmFilters, FilmPatchIn, FilmSummary
from backend.services.film_queries import build_film_query
from backend.services.film_serializers import to_detail, to_summary
from backend.services.film_service import (
    FilmServiceError,
    apply_patch,
    apply_refresh,
    build_refresh_preview,
    create_film,
    delete_film,
    dismiss_watchlist_seen,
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
    watched: bool | None = None,
    format: str | None = None,
    genres: list[str] = Query(default=[]),
    bbfc: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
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
        sort=sort,
        q=q,
        watchlist=watchlist,
    ).all()

    return [to_summary(film) for film in films]


@router.get("/filters", response_model=FilmFilters)
def get_filters(watchlist: bool = False, db: Session = Depends(get_db)) -> FilmFilters:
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

    return FilmFilters(genres=genres, bbfc_ratings=bbfc_ratings, years=years)


@router.get("/{film_id}", response_model=FilmDetail)
def get_film(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    return to_detail(_get_film_or_404(film_id, db))


@router.post("", response_model=FilmDetail, status_code=201)
async def add_film(payload: FilmCreateIn, db: Session = Depends(get_db)) -> FilmDetail:
    try:
        film = await create_film(db, payload)
    except FilmServiceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception as error:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Could not create film: {error}") from error

    return to_detail(film)


@router.patch("/{film_id}", response_model=FilmDetail)
def patch_film(film_id: int, payload: FilmPatchIn, db: Session = Depends(get_db)) -> FilmDetail:
    film = _get_film_or_404(film_id, db)
    return to_detail(apply_patch(db, film, payload))


@router.get("/{film_id}/refresh/preview", response_model=FilmDetail)
async def refresh_preview(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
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
    film = _get_film_or_404(film_id, db)
    delete_film(db, film)


@router.post("/{film_id}/watchlist/mark-seen", status_code=204)
def watchlist_mark_seen(film_id: int, db: Session = Depends(get_db)) -> None:
    """Seen it (without owning a copy) just removes it from the watchlist -
    it does NOT get added to the collection. Only "bought it" does that."""
    film = _get_film_or_404(film_id, db)
    dismiss_watchlist_seen(db, film)


@router.post("/{film_id}/watchlist/mark-bought", response_model=FilmDetail)
def watchlist_mark_bought(film_id: int, db: Session = Depends(get_db)) -> FilmDetail:
    film = _get_film_or_404(film_id, db)
    return to_detail(mark_watchlist_bought(db, film))
