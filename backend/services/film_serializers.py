from backend.models import Film
from backend.schemas import CastMemberOut, CutOut, EditionOut, FilmDetail, FilmSummary
from backend.models import CREW_ROLES

_PRIMARY_CUT_NAME = "Theatrical Edition"


def poster_url(film: Film) -> str | None:
    if not film.poster_path:
        return None
    return f"/posters/{film.poster_path}"


def primary_bbfc(film: Film) -> str | None:
    for cut in film.cuts:
        if cut.name == _PRIMARY_CUT_NAME and cut.bbfc:
            return cut.bbfc

    for cut in film.cuts:
        if cut.bbfc:
            return cut.bbfc

    return None


def owned_formats(film: Film) -> list[str]:
    return sorted({edition.format for edition in film.editions})


def to_summary(film: Film) -> FilmSummary:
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
    grouped: dict[str, list[str]] = {role: [] for role in CREW_ROLES}

    for member in sorted(film.crew_members, key=lambda m: (m.role, m.sort_order)):
        grouped.setdefault(member.role, []).append(member.name)

    return grouped


def serialize_editions(film: Film) -> list[EditionOut]:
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
