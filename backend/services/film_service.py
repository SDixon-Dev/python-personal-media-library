import json

import httpx
from sqlalchemy.orm import Session

from backend.clients import omdb_client, tmdb_client
from backend.models import CREW_ROLES, CastMember, Cut, CrewMember, Edition, EditionCut, EditionExtra, EditionSound, Film, FilmHistory, Genre
from backend.schemas import (
    CastMemberOut,
    CutOut,
    EditionIn,
    EditionPatchIn,
    FilmCreateIn,
    FilmDetail,
    FilmPatchIn,
    FilmPreview,
    PreviewCut,
)
from backend.services.film_serializers import poster_url, serialize_editions, to_detail
from backend.services.ratings import compute_combined_rating
from backend.services.sort_title import compute_grouping_sort_key, compute_sort_title
from backend.services.text_utils import normalise_title, remove_duplicates


class FilmServiceError(ValueError):
    """Raised for business-rule failures (title mismatch, duplicate tmdb_id, etc.)."""


def _parse_credits(credits: dict) -> tuple[list[CastMemberOut], dict[str, list[str]]]:
    cast = [
        CastMemberOut(actor=person.get("name", "Unknown"), character=person.get("character"))
        for person in credits.get("cast", [])[:10]
    ]

    directors, writers, dop, producers, editors, composers = [], [], [], [], [], []

    for person in credits.get("crew", []):
        name = person.get("name")
        job = person.get("job")

        if job == "Director":
            directors.append(name)
        elif job in ("Writer", "Screenplay", "Story"):
            writers.append(name)
        elif job == "Director of Photography":
            dop.append(name)
        elif job in ("Producer", "Executive Producer"):
            producers.append(name)
        elif job == "Editor":
            editors.append(name)
        elif job == "Original Music Composer":
            composers.append(name)

    crew = {
        "directors": remove_duplicates(directors),
        "writers": remove_duplicates(writers),
        "dop": remove_duplicates(dop),
        "producers": remove_duplicates(producers),
        "editors": remove_duplicates(editors),
        "composers": remove_duplicates(composers),
        "production_design": [],
        "grips": [],
        "miscellaneous": [],
    }

    return cast, crew


async def _fetch_omdb_ratings(imdb_id: str | None) -> tuple[float | None, int | None]:
    if not imdb_id:
        return None, None

    try:
        omdb_data = await omdb_client.get_omdb_movie(imdb_id)
        ratings = omdb_client.extract_ratings(omdb_data)
        return ratings["imdb"], ratings["rotten_tomatoes"]
    except (httpx.HTTPError, ValueError):
        # Best-effort, same as the original CLI: OMDb being down or having no
        # match for this film should not block the rest of the import.
        return None, None


def _extract_year(details: dict) -> int | None:
    release_date = details.get("release_date")
    return int(release_date[:4]) if release_date else None


def _extract_collection_name(details: dict) -> str | None:
    collection = details.get("belongs_to_collection")
    return collection.get("name") if collection else None


async def build_search_preview(db: Session, tmdb_id: int) -> FilmPreview:
    details = await tmdb_client.get_movie_details(tmdb_id)
    external_ids = await tmdb_client.get_movie_external_ids(tmdb_id)
    credits = await tmdb_client.get_movie_credits(tmdb_id)
    bbfc_rating = await tmdb_client.get_uk_certification(tmdb_id)

    imdb_id = external_ids.get("imdb_id")
    rating_imdb, rating_rt = await _fetch_omdb_ratings(imdb_id)
    rating_tmdb = round(details.get("vote_average", 0), 1)

    cast, crew = _parse_credits(credits)

    rating_combined = compute_combined_rating(
        rating_tmdb=rating_tmdb,
        rating_imdb=rating_imdb,
        rating_rotten_tomatoes=rating_rt,
        rating_letterboxd=None,
    )

    existing = db.query(Film).filter(Film.tmdb_id == tmdb_id).one_or_none()

    return FilmPreview(
        tmdb_id=tmdb_id,
        title=details.get("title"),
        year=_extract_year(details),
        imdb_id=imdb_id,
        rating_tmdb=rating_tmdb,
        rating_imdb=rating_imdb,
        rating_rotten_tomatoes=rating_rt,
        rating_combined=rating_combined,
        genres=[genre["name"] for genre in details.get("genres", [])],
        cast=cast,
        crew=crew,
        cuts=[PreviewCut(name="Theatrical Edition", runtime=details.get("runtime"), bbfc=bbfc_rating)],
        overview=details.get("overview") or None,
        collection_name=_extract_collection_name(details),
        poster_path=details.get("poster_path"),
        existing_film_id=existing.id if existing else None,
    )


def _apply_edition_input(film: Film, edition_in: EditionIn, cuts_by_name: dict[str, Cut]) -> Edition:
    edition = Edition(
        format=edition_in.format,
        edition_name=edition_in.edition_name or "Standard Edition",
        packaging=edition_in.packaging,
        aspect_ratio=edition_in.aspect_ratio,
        region=edition_in.region,
        discs=edition_in.discs,
        release_year=edition_in.release_year,
        publisher=edition_in.publisher,
        location=edition_in.location,
    )
    film.editions.append(edition)

    for new_cut in edition_in.new_cuts:
        if new_cut.name not in cuts_by_name:
            cut = Cut(name=new_cut.name, runtime=new_cut.runtime, bbfc=new_cut.bbfc)
            film.cuts.append(cut)
            cuts_by_name[new_cut.name] = cut

    for cut_name in edition_in.cuts:
        cut = cuts_by_name.get(cut_name)
        if cut is None:
            # Edition references a cut that doesn't exist yet - create it,
            # mirroring migrate_metadata()'s auto-backfill behaviour.
            cut = Cut(name=cut_name)
            film.cuts.append(cut)
            cuts_by_name[cut_name] = cut
        edition.cut_links.append(EditionCut(cut=cut))

    for value in edition_in.sound:
        edition.sound.append(EditionSound(value=value))

    for value in edition_in.extras:
        edition.extras.append(EditionExtra(value=value))

    return edition


def editions_match(edition: Edition, *, format: str, edition_name: str, cut_names: set[str], location: str | None) -> bool:
    """Port of the CLI's editions_match(): same format + edition_name + cut set + location."""
    existing_cut_names = {link.cut.name for link in edition.cut_links}
    return (
        edition.format == format
        and edition.edition_name == edition_name
        and existing_cut_names == cut_names
        and edition.location == location
    )


async def create_film(db: Session, payload: FilmCreateIn) -> Film:
    existing = db.query(Film).filter(Film.tmdb_id == payload.tmdb_id).one_or_none()
    if existing:
        raise FilmServiceError(f"'{existing.title}' is already in the collection (id={existing.id}).")

    rating_combined = compute_combined_rating(
        rating_tmdb=payload.rating_tmdb,
        rating_imdb=payload.rating_imdb,
        rating_rotten_tomatoes=payload.rating_rotten_tomatoes,
        rating_letterboxd=None,
    )

    film = Film(
        title=payload.title,
        sort_title=compute_grouping_sort_key(payload.title, payload.collection_name, payload.year),
        year=payload.year,
        tmdb_id=payload.tmdb_id,
        imdb_id=payload.imdb_id,
        rating_tmdb=payload.rating_tmdb,
        rating_imdb=payload.rating_imdb,
        rating_rotten_tomatoes=payload.rating_rotten_tomatoes,
        rating_combined=rating_combined,
        overview=payload.overview,
        collection_name=payload.collection_name,
        is_watchlist=payload.is_watchlist,
    )

    for genre_name in payload.genres:
        film.genres.append(Genre(name=genre_name))

    for index, person in enumerate(payload.cast):
        film.cast_members.append(CastMember(actor=person.actor, character=person.character, billing_order=index))

    for role in CREW_ROLES:
        for index, name in enumerate(payload.crew.get(role, [])):
            film.crew_members.append(CrewMember(role=role, name=name, sort_order=index))

    cuts_by_name: dict[str, Cut] = {}
    for cut_in in payload.cuts:
        cut = Cut(name=cut_in.name, runtime=cut_in.runtime, bbfc=cut_in.bbfc)
        film.cuts.append(cut)
        cuts_by_name[cut_in.name] = cut

    for edition_in in payload.editions:
        _apply_edition_input(film, edition_in, cuts_by_name)

    if payload.poster_path:
        film.poster_path = await tmdb_client.download_poster(payload.poster_path, payload.tmdb_id)

    db.add(film)
    db.commit()
    db.refresh(film)
    return film


def save_snapshot(db: Session, film: Film, action: str) -> None:
    """Backup/undo safety net: snapshot the film's full state before a destructive write."""
    snapshot = to_detail(film).model_dump()
    db.add(
        FilmHistory(
            film_id=film.id,
            tmdb_id=film.tmdb_id,
            action=action,
            snapshot_json=json.dumps(snapshot, default=str),
        )
    )


def apply_patch(db: Session, film: Film, patch: FilmPatchIn) -> Film:
    save_snapshot(db, film, action="update")

    # exclude_unset distinguishes "field omitted" (leave alone) from "field
    # explicitly sent as null" (clear it) - a plain `is not None` check on
    # patch.<field> can't tell those apart, so a request that means "clear my
    # rating" would silently do nothing.
    provided = patch.model_dump(exclude_unset=True)

    if "watched" in provided:
        film.watched = provided["watched"]
    if "notes" in provided:
        film.notes = provided["notes"]
    if "date_added" in provided:
        from datetime import datetime

        value = provided["date_added"]
        film.date_added = datetime.fromisoformat(value) if value else None

    ratings_changed = False
    if "rating_user" in provided:
        film.rating_user = provided["rating_user"]
    if "rating_letterboxd" in provided:
        film.rating_letterboxd = provided["rating_letterboxd"]
        ratings_changed = True

    if ratings_changed:
        film.rating_combined = compute_combined_rating(
            rating_tmdb=film.rating_tmdb,
            rating_imdb=film.rating_imdb,
            rating_rotten_tomatoes=film.rating_rotten_tomatoes,
            rating_letterboxd=film.rating_letterboxd,
        )

    db.commit()
    db.refresh(film)
    return film


async def build_refresh_preview(film: Film) -> tuple[FilmDetail, str | None, str | None]:
    """Re-fetch TMDB/OMDb data and merge it with the film's current record.

    Returns (proposed FilmDetail, fresh TMDB poster_path, fresh collection
    name) without writing anything - the caller decides whether to apply it.
    collection_name isn't part of FilmDetail (not shown in the UI), so it
    rides along as a separate return value purely for apply_refresh's use.
    """
    if film.tmdb_id is None:
        raise FilmServiceError("This film has no TMDB id, so it can't be refreshed.")

    details = await tmdb_client.get_movie_details(film.tmdb_id)
    fresh_title = details.get("title")

    if normalise_title(fresh_title) != normalise_title(film.title):
        raise FilmServiceError(
            f"TMDB now returns '{fresh_title}' for this id, which doesn't match the "
            f"existing record '{film.title}'. Refusing to overwrite - refresh cancelled."
        )

    external_ids = await tmdb_client.get_movie_external_ids(film.tmdb_id)
    credits = await tmdb_client.get_movie_credits(film.tmdb_id)
    bbfc_rating = await tmdb_client.get_uk_certification(film.tmdb_id)

    imdb_id = external_ids.get("imdb_id")
    fresh_rating_imdb, fresh_rating_rt = await _fetch_omdb_ratings(imdb_id)
    rating_tmdb = round(details.get("vote_average", 0), 1)

    # Preserve the existing manual value wherever the fresh fetch didn't return one.
    merged_rating_imdb = fresh_rating_imdb if fresh_rating_imdb is not None else film.rating_imdb
    merged_rating_rt = fresh_rating_rt if fresh_rating_rt is not None else film.rating_rotten_tomatoes

    rating_combined = compute_combined_rating(
        rating_tmdb=rating_tmdb,
        rating_imdb=merged_rating_imdb,
        rating_rotten_tomatoes=merged_rating_rt,
        rating_letterboxd=film.rating_letterboxd,
    )

    cast, fresh_crew = _parse_credits(credits)

    # Cuts: only fill BBFC if currently blank; runtime/name are left as the user entered them.
    merged_cuts = [
        CutOut(id=cut.id, name=cut.name, runtime=cut.runtime, bbfc=cut.bbfc or bbfc_rating) for cut in film.cuts
    ]
    if not merged_cuts:
        merged_cuts = [CutOut(id=0, name="Theatrical Edition", runtime=details.get("runtime"), bbfc=bbfc_rating)]

    # Only the TMDB-managed crew roles are refreshed; unmanaged categories (production
    # design, grips, miscellaneous) are preserved exactly as they are on the record.
    merged_crew = dict(fresh_crew)
    for role in ("production_design", "grips", "miscellaneous"):
        merged_crew[role] = [m.name for m in film.crew_members if m.role == role]

    preview = FilmDetail(
        id=film.id,
        title=fresh_title,
        year=_extract_year(details),
        tmdb_id=film.tmdb_id,
        imdb_id=imdb_id,
        rating_tmdb=rating_tmdb,
        rating_imdb=merged_rating_imdb,
        rating_rotten_tomatoes=merged_rating_rt,
        rating_letterboxd=film.rating_letterboxd,
        rating_user=film.rating_user,
        rating_combined=rating_combined,
        watched=film.watched,
        is_watchlist=film.is_watchlist,
        date_added=film.date_added.isoformat() if film.date_added else None,
        notes=film.notes,
        overview=details.get("overview") or None,
        poster_url=poster_url(film),
        genres=[genre["name"] for genre in details.get("genres", [])],
        cast=cast,
        crew=merged_crew,
        cuts=merged_cuts,
        editions=serialize_editions(film),
    )

    return preview, details.get("poster_path"), _extract_collection_name(details)


async def apply_refresh(db: Session, film: Film) -> Film:
    preview, fresh_poster_path, fresh_collection_name = await build_refresh_preview(film)

    save_snapshot(db, film, action="update")

    film.title = preview.title
    film.collection_name = fresh_collection_name
    film.sort_title = compute_grouping_sort_key(preview.title, fresh_collection_name, preview.year)
    film.year = preview.year
    film.imdb_id = preview.imdb_id
    film.rating_tmdb = preview.rating_tmdb
    film.rating_imdb = preview.rating_imdb
    film.rating_rotten_tomatoes = preview.rating_rotten_tomatoes
    film.rating_combined = preview.rating_combined
    film.overview = preview.overview

    film.genres.clear()
    # Flush the deletes before re-adding: within one flush, SQLAlchemy issues
    # all INSERTs before DELETEs, so re-adding an identical genre name here
    # would otherwise collide with the not-yet-deleted old row and violate
    # the (film_id, name) unique constraint.
    db.flush()
    for name in preview.genres:
        film.genres.append(Genre(name=name))

    film.cast_members.clear()
    for index, person in enumerate(preview.cast):
        film.cast_members.append(CastMember(actor=person.actor, character=person.character, billing_order=index))

    film.crew_members.clear()
    for role in CREW_ROLES:
        for index, name in enumerate(preview.crew.get(role, [])):
            film.crew_members.append(CrewMember(role=role, name=name, sort_order=index))

    cuts_by_name = {cut.name: cut for cut in film.cuts}
    for preview_cut in preview.cuts:
        existing_cut = cuts_by_name.get(preview_cut.name)
        if existing_cut:
            existing_cut.bbfc = preview_cut.bbfc
        else:
            film.cuts.append(Cut(name=preview_cut.name, runtime=preview_cut.runtime, bbfc=preview_cut.bbfc))

    if fresh_poster_path:
        film.poster_path = await tmdb_client.download_poster(fresh_poster_path, film.tmdb_id)

    db.commit()
    db.refresh(film)
    return film


def add_edition(db: Session, film: Film, edition_in: EditionIn) -> tuple[Edition, bool]:
    """Returns (edition, was_duplicate) - a duplicate is still added, just flagged."""
    cuts_by_name = {cut.name: cut for cut in film.cuts}
    requested_cut_names = set(edition_in.cuts) | {c.name for c in edition_in.new_cuts}

    is_duplicate = any(
        editions_match(
            existing,
            format=edition_in.format,
            edition_name=edition_in.edition_name or "Standard Edition",
            cut_names=requested_cut_names,
            location=edition_in.location,
        )
        for existing in film.editions
    )

    edition = _apply_edition_input(film, edition_in, cuts_by_name)
    db.commit()
    db.refresh(film)
    return edition, is_duplicate


def update_edition(db: Session, film: Film, edition: Edition, patch: EditionPatchIn) -> Edition:
    save_snapshot(db, film, action="update")

    # exclude_unset distinguishes "field omitted" (leave alone) from "field
    # explicitly sent as null/empty" (clear it) - see apply_patch() for why
    # a plain `is not None` check is wrong here.
    provided = patch.model_dump(exclude_unset=True)

    for field in ("format", "edition_name", "packaging", "aspect_ratio", "region", "discs", "release_year", "publisher", "location"):
        if field in provided:
            setattr(edition, field, provided[field])

    if "new_cuts" in provided or "cuts" in provided:
        cuts_by_name = {cut.name: cut for cut in film.cuts}

        for new_cut in provided.get("new_cuts") or []:
            if new_cut["name"] not in cuts_by_name:
                cut = Cut(name=new_cut["name"], runtime=new_cut.get("runtime"), bbfc=new_cut.get("bbfc"))
                film.cuts.append(cut)
                cuts_by_name[new_cut["name"]] = cut

        if "cuts" in provided:
            edition.cut_links.clear()
            # Flush the deletes before re-adding: within one flush, SQLAlchemy
            # issues INSERTs before DELETEs, so re-linking the same cut here
            # would otherwise collide with the not-yet-deleted old row and
            # violate the (edition_id, cut_id) unique constraint.
            db.flush()
            for cut_name in provided["cuts"] or []:
                cut = cuts_by_name.get(cut_name)
                if cut is None:
                    cut = Cut(name=cut_name)
                    film.cuts.append(cut)
                    cuts_by_name[cut_name] = cut
                edition.cut_links.append(EditionCut(cut=cut))

    if "sound" in provided:
        edition.sound.clear()
        db.flush()
        for value in provided["sound"] or []:
            edition.sound.append(EditionSound(value=value))

    if "extras" in provided:
        edition.extras.clear()
        db.flush()
        for value in provided["extras"] or []:
            edition.extras.append(EditionExtra(value=value))

    db.commit()
    db.refresh(film)
    return edition


def delete_edition(db: Session, film: Film, edition: Edition) -> None:
    save_snapshot(db, film, action="update")
    db.delete(edition)
    db.commit()


def delete_film(db: Session, film: Film) -> None:
    save_snapshot(db, film, action="delete")
    db.delete(film)
    db.commit()


def dismiss_watchlist_seen(db: Session, film: Film) -> None:
    """Having seen it (without owning a copy) doesn't belong in the physical
    collection this app tracks - just drop it off the watchlist entirely.
    Only "bought it" actually promotes a film into the collection.
    """
    delete_film(db, film)


def mark_watchlist_bought(db: Session, film: Film) -> Film:
    """Promote a watchlist entry into the collection because the user now owns a copy.

    Physical edition details are added afterwards through the normal
    add-edition flow, once the film is showing in the regular collection.
    """
    save_snapshot(db, film, action="update")
    film.is_watchlist = False
    db.commit()
    db.refresh(film)
    return film
