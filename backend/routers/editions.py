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
    film = _get_film_or_404(film_id, db)
    edition, is_duplicate = add_edition(db, film, payload)

    # The edition is still created either way (the user may genuinely own two
    # identical copies) - `duplicate` just lets the frontend show a warning.
    return EditionCreateOut(edition=_to_out(edition), duplicate=is_duplicate)


@router.patch("/{edition_id}", response_model=EditionOut)
def patch_edition(film_id: int, edition_id: int, payload: EditionPatchIn, db: Session = Depends(get_db)) -> EditionOut:
    film = _get_film_or_404(film_id, db)
    edition = _get_edition_or_404(film, edition_id)
    return _to_out(update_edition(db, film, edition, payload))


@router.delete("/{edition_id}", status_code=204)
def remove_edition(film_id: int, edition_id: int, db: Session = Depends(get_db)) -> Response:
    film = _get_film_or_404(film_id, db)
    edition = _get_edition_or_404(film, edition_id)
    delete_edition(db, film, edition)
    return Response(status_code=204)
