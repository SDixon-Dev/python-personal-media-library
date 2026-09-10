# ==============================================================
# ROUTER: EDITIONS — add/edit/remove one physical disc on a film
# ==============================================================

"""Endpoints for adding/editing/removing one edition (disc) on a film -
everything under /api/films/{film_id}/editions/... Editions are always
nested under their film in the URL since an edition never exists on its own.

All the actual read/write logic is in services/film_service.py; this file
just looks up the film/edition (returning a 404 if either doesn't exist)
and converts the result to the API's EditionOut shape.
"""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import Edition, Film
from backend.schemas import EditionCreateOut, EditionIn, EditionOut, EditionPatchIn
from backend.services.film_service import add_edition, delete_edition, update_edition

router = APIRouter(prefix="/films/{film_id}/editions", tags=["editions"])


def _get_film_or_404(film_id: int, db: Session) -> Film:
    film = db.get(Film, film_id)
    if film is None:
        raise HTTPException(status_code=404, detail="Film not found")
    return film


def _get_edition_or_404(film: Film, edition_id: int) -> Edition:
    for edition in film.editions:
        if edition.id == edition_id:
            return edition
    raise HTTPException(status_code=404, detail="Edition not found")


def _to_out(edition: Edition) -> EditionOut:
    """Same field-by-field mapping as serialize_editions() in
    film_serializers.py, kept local here since this router only ever
    converts one edition at a time (that one converts a whole film's list)."""
    return EditionOut(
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


@router.post("", response_model=EditionCreateOut, status_code=201)
def create_edition(film_id: int, payload: EditionIn, db: Session = Depends(get_db)) -> EditionCreateOut:
    """Adds a new disc to a film - e.g. the user just bought the Blu-ray of a
    film they already own on DVD."""
    film = _get_film_or_404(film_id, db)
    edition, is_duplicate = add_edition(db, film, payload)

    # The edition is still created either way (the user may genuinely own two
    # identical copies) - `duplicate` just lets the frontend show a warning.
    return EditionCreateOut(edition=_to_out(edition), duplicate=is_duplicate)


@router.patch("/{edition_id}", response_model=EditionOut)
def patch_edition(film_id: int, edition_id: int, payload: EditionPatchIn, db: Session = Depends(get_db)) -> EditionOut:
    """Edits one existing edition (e.g. filling in packaging details after
    checking the physical disc)."""
    film = _get_film_or_404(film_id, db)
    edition = _get_edition_or_404(film, edition_id)
    return _to_out(update_edition(db, film, edition, payload))


@router.delete("/{edition_id}", status_code=204)
def remove_edition(film_id: int, edition_id: int, db: Session = Depends(get_db)) -> Response:
    """Removes one edition (e.g. it was a duplicate, or was entered by mistake)."""
    film = _get_film_or_404(film_id, db)
    edition = _get_edition_or_404(film, edition_id)
    delete_edition(db, film, edition)
    return Response(status_code=204)
