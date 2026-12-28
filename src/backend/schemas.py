# ==============================================================
# SCHEMAS — Pydantic request/response shapes: the frontend/API contract
# ==============================================================

"""API request/response shapes (Pydantic models).

These are NOT the database tables (see models.py for those) - they're the
"contract" describing exactly what JSON the frontend sends to, and receives
back from, each endpoint. FastAPI uses each class both to validate incoming
request bodies and to auto-generate the outgoing JSON, so if you add a field
here it will (a) be accepted/rejected on input classes, and (b) show up in
the response for output classes - but you still need to update the matching
service function (services/film_service.py etc.) to actually read/write it.

Naming convention used throughout this file:
  ...Out      - shape returned TO the frontend (reading data)
  ...In       - shape accepted FROM the frontend (creating something new)
  ...PatchIn  - shape accepted FROM the frontend for a partial edit (every
                field optional - see EditionPatchIn's docstring for why that
                matters more than it looks)

Sections below, roughly in the order a film moves through the app:
  1. Reading  - what GET /api/films and GET /api/films/{id} return
  2. Search / add-film flow - what happens before a film is saved
  3. Create / update - what the frontend sends to save or edit a film
  4. Disc-packaging photo scan - the OCR feature's own small output shape
"""

from pydantic import BaseModel


# --------------------------------------------------------------
# 1. Reading: what the API returns when browsing/viewing films
# --------------------------------------------------------------


class FilmSummary(BaseModel):
    """Lightweight payload for the poster grid - kept small so browsing stays fast."""

    id: int
    title: str
    year: int | None
    poster_url: str | None
    rating_combined: float | None
    rating_user: float | None
    watched: bool
    is_watchlist: bool
    bbfc: str | None
    formats: list[str]


class CastMemberOut(BaseModel):
    """One acting credit, as shown in the film detail panel."""

    actor: str
    character: str | None


class CutOut(BaseModel):
    """One version of the film (e.g. "Extended Cut"), as shown in the detail panel."""

    id: int
    name: str
    runtime: int | None
    bbfc: str | None


class EditionOut(BaseModel):
    """One physical disc the user owns, as shown in the detail panel's
    edition list. `cuts`/`sound`/`extras` are plain string lists here (just
    names/values) - contrast with EditionIn below, where `cuts` needs to
    distinguish "link to an existing cut" from "create a brand new one"."""

    id: int
    format: str
    edition_name: str
    packaging: str | None
    aspect_ratio: str | None
    region: str | None
    discs: int | None
    release_year: int | None
    publisher: str | None
    location: str | None
    cuts: list[str]
    sound: list[str]
    extras: list[str]


class FilmDetail(BaseModel):
    """Full payload for the detail panel - equivalent to opening the full Obsidian note."""

    id: int
    title: str
    year: int | None
    tmdb_id: int | None
    imdb_id: str | None

    rating_tmdb: float | None
    rating_imdb: float | None
    rating_rotten_tomatoes: int | None
    rating_letterboxd: float | None
    rating_user: float | None
    rating_combined: float | None

    watched: bool
    is_watchlist: bool
    date_added: str | None
    notes: str | None
    overview: str | None
    poster_url: str | None

    genres: list[str]
    cast: list[CastMemberOut]
    crew: dict[str, list[str]]
    cuts: list[CutOut]
    editions: list[EditionOut]


class FilmFilters(BaseModel):
    """Distinct values currently present in the collection, to populate filter dropdowns."""

    genres: list[str]
    bbfc_ratings: list[str]
    years: list[int]
    directors: list[str]
    aspect_ratios: list[str]


class EditionFieldOptions(BaseModel):
    """Every distinct value already typed into these fields on any edition
    in the collection, so the add/edit edition form can offer them as a
    dropdown instead of a blank text box - picking an existing value reuses
    its exact phrasing rather than risking a near-duplicate (e.g. "DTS-HD MA"
    vs "DTS HD MA") that the browse filters above then fail to match."""

    packaging: list[str]
    aspect_ratio: list[str]
    region: list[str]
    publisher: list[str]
    sound: list[str]


# --------------------------------------------------------------
# 2. Search / add-film flow
# --------------------------------------------------------------
# These describe the "search TMDB, preview a result, then decide whether to
# save it" flow (see routers/search.py) - all before anything is written to
# the local database.


class SearchResult(BaseModel):
    """One row in the TMDB search-results dropdown."""

    tmdb_id: int
    title: str
    year: int | None
    poster_path: str | None  # TMDB-relative path, not yet downloaded


class PreviewCut(BaseModel):
    """A cut as suggested by TMDB (or OCR'd from a disc photo) before the
    user has confirmed/edited it - runtime and bbfc are best-effort guesses."""

    name: str
    runtime: int | None = None
    bbfc: str | None = None


class FilmPreview(BaseModel):
    """A candidate film's fetched metadata, before it's saved."""

    tmdb_id: int
    title: str
    year: int | None
    imdb_id: str | None
    rating_tmdb: float | None
    rating_imdb: float | None
    rating_rotten_tomatoes: int | None
    rating_combined: float | None
    genres: list[str]
    cast: list[CastMemberOut]
    crew: dict[str, list[str]]
    cuts: list[PreviewCut]
    overview: str | None
    collection_name: str | None
    poster_path: str | None
    existing_film_id: int | None


# --------------------------------------------------------------
# 3. Create / update
# --------------------------------------------------------------
# What the frontend sends when saving a new film or editing an existing one.


class EditionIn(BaseModel):
    """A new edition being added to a film. `cuts` links to cuts that
    already exist on the film (by name); `new_cuts` creates brand new ones
    at the same time - see update_edition() in film_service.py for exactly
    how the two combine."""

    format: str
    edition_name: str = "Standard Edition"
    packaging: str | None = None
    aspect_ratio: str | None = None
    region: str | None = None
    discs: int | None = None
    release_year: int | None = None
    publisher: str | None = None
    location: str | None = None
    cuts: list[str] = []  # names of cuts already in the film's cut list
    new_cuts: list[PreviewCut] = []  # cuts to create inline and attach
    sound: list[str] = []
    extras: list[str] = []


class FilmCreateIn(BaseModel):
    """Everything needed to save a brand-new film - sent once, when the user
    clicks "Save to Collection" or "Add to Watchlist" after previewing a
    TMDB search result."""

    tmdb_id: int
    title: str
    year: int | None = None
    imdb_id: str | None = None
    rating_tmdb: float | None = None
    rating_imdb: float | None = None
    rating_rotten_tomatoes: int | None = None
    overview: str | None = None
    collection_name: str | None = None
    poster_path: str | None = None  # TMDB-relative path from the preview response
    genres: list[str] = []
    cast: list[CastMemberOut] = []
    crew: dict[str, list[str]] = {}
    cuts: list[PreviewCut] = []
    editions: list[EditionIn] = []
    is_watchlist: bool = False


class FilmPatchIn(BaseModel):
    """A partial edit to an existing film's own fields (not its editions -
    see EditionPatchIn for those). Every field is optional: only the ones
    the frontend actually sends get changed - see update_edition()'s
    docstring in film_service.py for why "sent as null" and "not sent at
    all" are treated differently."""

    watched: bool | None = None
    notes: str | None = None
    rating_user: float | None = None
    rating_letterboxd: float | None = None
    date_added: str | None = None  # ISO date string, e.g. "2024-03-01"


class CutPatchIn(BaseModel):
    """A partial edit to one cut's runtime/BBFC rating."""

    runtime: int | None = None
    bbfc: str | None = None


class EditionPatchIn(BaseModel):
    """A partial edit to one existing edition. Same "only sent fields
    change" rule as FilmPatchIn above."""

    format: str | None = None
    edition_name: str | None = None
    packaging: str | None = None
    aspect_ratio: str | None = None
    region: str | None = None
    discs: int | None = None
    release_year: int | None = None
    publisher: str | None = None
    location: str | None = None
    cuts: list[str] | None = None
    new_cuts: list[PreviewCut] | None = None
    sound: list[str] | None = None
    extras: list[str] | None = None


class EditionCreateOut(BaseModel):
    """Response after adding an edition - `duplicate` is true if an edition
    with the same format already existed and this one was merged into it
    instead of creating a second row."""

    edition: EditionOut
    duplicate: bool


# --------------------------------------------------------------
# 4. Disc-packaging photo scan
# --------------------------------------------------------------


class EditionScanOut(BaseModel):
    """Best-effort fields OCR'd from a photo of a disc case - all optional,
    since unlabeled or stylised packaging text often can't be read reliably.
    Only prefills the edition form; the user reviews/edits before saving."""

    format: str | None = None
    edition_name: str | None = None
    packaging: str | None = None
    aspect_ratio: str | None = None
    region: str | None = None
    discs: int | None = None
    release_year: int | None = None
    publisher: str | None = None
    sound: list[str] = []
    extras: list[str] = []
    cuts: list[PreviewCut] = []
