from sqlalchemy import nulls_last
from sqlalchemy.orm import Query, Session

from backend.models import Cut, Edition, Film, Genre

_BLU_RAY_FORMATS = ("Blu-ray", "4K UHD Blu-ray")

_SORT_OPTIONS = {
    "title": lambda q: q.order_by(Film.sort_title.asc()),
    "rating_combined": lambda q: q.order_by(nulls_last(Film.rating_combined.desc())),
    "rating_user": lambda q: q.order_by(nulls_last(Film.rating_user.desc())),
    "year_desc": lambda q: q.order_by(nulls_last(Film.year.desc())),
    "year_asc": lambda q: q.order_by(nulls_last(Film.year.asc())),
}


def build_film_query(
    db: Session,
    *,
    watched: bool | None = None,
    format: str | None = None,
    genres: list[str] | None = None,
    bbfc: str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    sort: str = "title",
    q: str | None = None,
    watchlist: bool = False,
) -> Query:
    query = db.query(Film).filter(Film.is_watchlist == watchlist)

    if watched is not None:
        query = query.filter(Film.watched == watched)

    if year_min is not None:
        query = query.filter(Film.year >= year_min)

    if year_max is not None:
        query = query.filter(Film.year <= year_max)

    if q:
        query = query.filter(Film.title.ilike(f"%{q}%"))

    if genres:
        # Multi-select genres combine as OR (a film matching ANY selected
        # genre is included) - AND would mean "must be Action AND Horror
        # AND ..." simultaneously, which is far too restrictive to be useful.
        query = query.filter(Film.genres.any(Genre.name.in_(genres)))

    if bbfc:
        query = query.filter(Film.cuts.any(Cut.bbfc == bbfc))

    if format:
        # "4K UHD Blu-ray" is treated as a Blu-ray sub-format for the "Blu-ray" filter button.
        if format == "both":
            query = query.filter(Film.editions.any(Edition.format.in_(_BLU_RAY_FORMATS)))
            query = query.filter(Film.editions.any(Edition.format == "DVD"))
        elif format == "Blu-ray":
            query = query.filter(Film.editions.any(Edition.format.in_(_BLU_RAY_FORMATS)))
        else:
            query = query.filter(Film.editions.any(Edition.format == format))

    sort_fn = _SORT_OPTIONS.get(sort, _SORT_OPTIONS["title"])
    return sort_fn(query)
