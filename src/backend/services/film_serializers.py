# ==============================================================
# FILM SERIALIZERS — Film DB object -> API response shapes
# ==============================================================

"""Converts a Film database object into the API response shapes defined in
schemas.py. Routers call these (see routers/films.py) instead of building
FilmSummary/FilmDetail by hand, so the "how do I turn a Film row into JSON"
logic lives in exactly one place.

Read top to bottom: small helpers first, then the two functions that use
them - to_summary() for the poster-grid view, to_detail() for the full
detail panel.
"""

from backend.models import Film
from backend.schemas import CastMemberOut, CutOut, EditionOut, FilmDetail, FilmSummary
from backend.models import CREW_ROLES

# Which cut's BBFC rating to show as "the" rating on the poster grid, when a
# film has several cuts with different certificates (e.g. an uncut Extended
# Edition rated higher than the Theatrical release).
_PRIMARY_CUT_NAME = "Theatrical Edition"


def poster_url(film: Film) -> str | None:
    """Turns a film's stored poster filename into the URL the frontend
    fetches it from (served by routers/posters.py)."""
    if not film.poster_path:
        return None
    return f"/posters/{film.poster_path}"


def primary_bbfc(film: Film) -> str | None:
    """Picks one BBFC rating to represent the film as a whole: prefer the
    Theatrical Edition's rating, falling back to any other cut that has one."""
    for cut in film.cuts:
        if cut.name == _PRIMARY_CUT_NAME and cut.bbfc:
            return cut.bbfc

    for cut in film.cuts:
        if cut.bbfc:
            return cut.bbfc

    return None


def owned_formats(film: Film) -> list[str]:
    """Distinct disc formats owned (e.g. ["Blu-ray", "DVD"]), for the small
    format badges shown on each poster tile."""
    return sorted({edition.format for edition in film.editions})


def to_summary(film: Film) -> FilmSummary:
    """The lightweight shape used for the poster grid (see FilmSummary in schemas.py)."""
    return FilmSummary(
        id=film.id,
        title=film.title,
        year=film.year,
        poster_url=poster_url(film),
        rating_combined=film.rating_combined,
        rating_user=film.rating_user,
        watched=film.watched,
        is_watchlist=film.is_watchlist,
        bbfc=primary_bbfc(film),
        formats=owned_formats(film),
    )


def serialize_crew(film: Film) -> dict[str, list[str]]:
    """Groups a film's crew members by role (director, writer, ...) into
    `{role: [name, name, ...]}`, in billing order within each role."""
    grouped: dict[str, list[str]] = {role: [] for role in CREW_ROLES}

    for member in sorted(film.crew_members, key=lambda m: (m.role, m.sort_order)):
        grouped.setdefault(member.role, []).append(member.name)

    return grouped


def serialize_editions(film: Film) -> list[EditionOut]:
    """Converts every Edition row on the film into the API's EditionOut
    shape, flattening each edition's linked cuts/sound/extras down to plain
    string lists (the detail panel doesn't need the underlying row IDs)."""
    return [
        EditionOut(
            id=edition.id,
            format=edition.format,
            edition_name=edition.edition_name,
            packaging=edition.packaging,
            aspect_ratio=edition.aspect_ratio,
            region=edition.region,
            discs=edition.discs,
            release_year=edition.release_year,
            publisher=edition.publisher,
            location=edition.location,
            cuts=[link.cut.name for link in edition.cut_links],
            sound=[s.value for s in edition.sound],
            extras=[e.value for e in edition.extras],
        )
        for edition in film.editions
    ]


def to_detail(film: Film) -> FilmDetail:
    """The full shape used for the detail panel (see FilmDetail in schemas.py) -
    everything to_summary() has, plus cast/crew/cuts/editions."""
    return FilmDetail(
        id=film.id,
        title=film.title,
        year=film.year,
        tmdb_id=film.tmdb_id,
        imdb_id=film.imdb_id,
        rating_tmdb=film.rating_tmdb,
        rating_imdb=film.rating_imdb,
        rating_rotten_tomatoes=film.rating_rotten_tomatoes,
        rating_letterboxd=film.rating_letterboxd,
        rating_user=film.rating_user,
        rating_combined=film.rating_combined,
        watched=film.watched,
        is_watchlist=film.is_watchlist,
        date_added=film.date_added.isoformat() if film.date_added else None,
        notes=film.notes,
        overview=film.overview,
        poster_url=poster_url(film),
        genres=[genre.name for genre in film.genres],
        cast=[CastMemberOut(actor=c.actor, character=c.character) for c in film.cast_members],
        crew=serialize_crew(film),
        cuts=[CutOut(id=cut.id, name=cut.name, runtime=cut.runtime, bbfc=cut.bbfc) for cut in film.cuts],
        editions=serialize_editions(film),
    )
