from pydantic import BaseModel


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
    actor: str
    character: str | None


class CutOut(BaseModel):
    id: int
    name: str
    runtime: int | None
    bbfc: str | None


class EditionOut(BaseModel):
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


# --- Search / add-film flow ---


class SearchResult(BaseModel):
    tmdb_id: int
    title: str
    year: int | None
    poster_path: str | None  # TMDB-relative path, not yet downloaded


class PreviewCut(BaseModel):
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


# --- Create / update ---


class EditionIn(BaseModel):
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
    watched: bool | None = None
    notes: str | None = None
    rating_user: float | None = None
    rating_letterboxd: float | None = None
    date_added: str | None = None  # ISO date string, e.g. "2024-03-01"


class CutPatchIn(BaseModel):
    runtime: int | None = None
    bbfc: str | None = None


class EditionPatchIn(BaseModel):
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
    edition: EditionOut
    duplicate: bool
