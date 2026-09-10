# ==============================================================
# FILM QUERIES — builds the filtered/sorted SQL query for the browse grid
# ==============================================================

"""Builds the SQL query behind the browse grid: one function that takes
every possible filter/sort combination and returns a ready-to-run query.
Called from routers/films.py's list_films() with whatever filters the
frontend's current URL query string contains.

The recurring pattern here is `Film.<relationship>.any(<condition>)` - read
it as "does this film have at least one <editions/cuts/genres/...> row
matching <condition>?". Under the hood SQLAlchemy turns that into a
correlated SQL EXISTS subquery, which is the standard way to filter a
"one film has many of these" relationship without accidentally duplicating
the film once per matching row.
"""

from sqlalchemy import and_, nulls_last
from sqlalchemy.orm import Query, Session

from backend.models import Cut, CrewMember, Edition, EditionSound, Film, Genre

_BLU_RAY_FORMATS = ("Blu-ray", "4K UHD Blu-ray")

# Sound is free text with many near-duplicate phrasings (e.g. "DTS-HD MA" vs
# "DTS-HD Master Audio"), so filtering matches a substring keyword rather
# than an exact value - this one keyword catches every phrasing variant
# actually present in the data.
SOUND_CATEGORY_KEYWORDS = {
    "Dolby Atmos": "Atmos",
    "DTS-HD Master Audio": "DTS-HD",
    "Dolby Digital": "Dolby Digital",
    "Dolby TrueHD": "TrueHD",
    "PCM/LPCM": "PCM",
}

# (min, max) minutes, both inclusive.
RUNTIME_BUCKETS = {
    "under_1h30": (0, 90),
    "1h30_2h": (91, 120),
    "2h_2h30": (121, 150),
    "over_2h30": (151, 10_000),
}

# One lambda per option in the frontend's Sort dropdown - each takes the
# query built so far and returns it with an ORDER BY applied. nulls_last()
# means a film with no rating/year doesn't jump to the top of a descending
# sort just because SQL treats NULL as "smallest".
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
    director: str | None = None,
    aspect_ratio: str | None = None,
    sound_category: str | None = None,
    runtime_bucket: str | None = None,
    three_d: bool | None = None,
    sort: str = "title",
    q: str | None = None,
    watchlist: bool = False,
) -> Query:
    """Every parameter is optional and independent - only the ones actually
    passed in narrow the results, and every one of them combines with AND
    (a film must match every active filter, not just one). watchlist picks
    which "half" of the collection to search: watchlist films and owned
    films never appear together in the same result set."""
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

    if director:
        query = query.filter(Film.crew_members.any(and_(CrewMember.role == "directors", CrewMember.name == director)))

    if aspect_ratio:
        # Prefix match so "2.40:1" also catches a "2.40:1 (variable, 1.78:1
        # in IMAX sequences)" edition, not just an exact "2.40:1" value.
        query = query.filter(Film.editions.any(Edition.aspect_ratio.like(f"{aspect_ratio}%")))

    if sound_category:
        keyword = SOUND_CATEGORY_KEYWORDS.get(sound_category, sound_category)
        query = query.filter(Film.editions.any(Edition.sound.any(EditionSound.value.ilike(f"%{keyword}%"))))

    if runtime_bucket:
        lo, hi = RUNTIME_BUCKETS.get(runtime_bucket, (0, 10_000))
        query = query.filter(Film.cuts.any(and_(Cut.runtime >= lo, Cut.runtime <= hi)))

    if three_d:
        # There's no dedicated 3D column - a 3D disc is recorded as "(3D)"
        # appended to its edition_name (see edition-scan/manual cataloguing),
        # so this matches the same way rather than needing a schema change.
        query = query.filter(Film.editions.any(Edition.edition_name.ilike("%3D%")))

    sort_fn = _SORT_OPTIONS.get(sort, _SORT_OPTIONS["title"])
    return sort_fn(query)
