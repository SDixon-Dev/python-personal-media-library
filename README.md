# Personal Media Library

A self-hosted web application for cataloguing and browsing a physical film collection, built with a Python/FastAPI backend, a SQLite database, and a vanilla HTML/CSS/JavaScript frontend.

The project began as a terminal script that imported film metadata into an Obsidian vault. It has since been rebuilt from the ground up into a standalone local web app: a poster-grid browser with live search and filtering, a TMDB-powered search-and-add flow with physical edition tracking, in-place editing, and a watchlist for films not yet owned or watched.

---

## Overview

The Dixon Media Library replaces a manually maintained spreadsheet, and later a Markdown-based Obsidian vault, with a proper database-backed application.

Rather than manually entering information for every film, the app lets you search TMDB by title, pick the correct result, and automatically pulls in:

- Title, release year, runtime
- Genres
- TMDB rating, IMDb rating, Rotten Tomatoes score (via OMDb)
- BBFC classification
- Poster artwork and synopsis
- Cast, directors, writers, directors of photography, producers, editors, composers
- The film's TMDB "Collection" (franchise), used to keep sequels grouped and in release order when browsing

Collection-specific information is then tracked separately per physical copy: format (Blu-ray / DVD / 4K UHD), edition name, cut(s), runtime, BBFC rating, packaging, aspect ratio, sound, region, disc count, publisher, storage location, and extras — since the same film can exist in multiple physical editions.

---

## Technologies Used

**Backend**
- Python 3.13
- FastAPI + Uvicorn
- SQLAlchemy 2.0 (ORM) over SQLite
- Pydantic (request/response validation)
- httpx (async TMDB/OMDb API clients)
- pytest

**Frontend**
- Vanilla HTML, CSS and JavaScript (ES modules, no build step, no framework)
- Google Fonts (Orbitron / Share Tech Mono)

**External APIs**
- TMDB API — primary metadata source, including collection/franchise data
- OMDb API — supplemental IMDb and Rotten Tomatoes ratings

**Tooling**
- Git, GitHub

---

## Project Structure

```
src/
├── backend/
│   ├── main.py              FastAPI app: mounts routers, serves the frontend
│   ├── config.py             Typed settings loaded once from .env
│   ├── db.py                 SQLAlchemy engine/session setup
│   ├── models.py             ORM models (films, genres, cast, crew, cuts,
│   │                          editions, film_history)
│   ├── schemas.py             Pydantic request/response models
│   ├── clients/               Async TMDB and OMDb API clients
│   ├── services/               Business logic: film CRUD, TMDB refresh/merge,
│   │                            sort-key computation, rating aggregation
│   ├── routers/                 API endpoints: films, editions, search, posters
│   └── tests/                    pytest unit tests for the pure-function services
│
└── frontend/
    ├── index.html
    └── static/
        ├── css/styles.css     Single stylesheet, theme via CSS custom properties
        └── js/                ES modules: api.js, catalogue.js, search.js,
                                 detail.js, editions.js, dom.js

scripts/
└── backfill_overview.py, backfill_franchise_sort.py
    One-off scripts that backfilled fields (synopsis, franchise membership)
    the original importer never captured, run once against the migrated data.

data/                        Gitignored: the SQLite database and downloaded
                              poster images. Created automatically on first run.

Run Program.bat              Double-click to start the app locally
Run Mobile App Server.bat    Double-click to start the app on the LAN (HTTPS, for phone access)
```

`backend` and `frontend` live under `src/` so the repo root only holds project-level files (config, scripts, the two run shortcuts) rather than mixing them in with application source. The package is still imported as `backend.*` everywhere (`pyproject.toml`'s `[tool.setuptools.packages.find]` points `where` at `src`), so no import paths changed — only where the files physically live.

### Backend module responsibilities

**`src/backend/models.py`** defines the schema: `films` is the aggregate root, with normalised child tables for `genres`, `cast_members`, `crew_members` (one table with a `role` column rather than nine separate lists), `cuts`, and `editions` (with junction tables for which cuts belong to which edition, plus `edition_sound`/`edition_extras`). A `film_history` table stores a JSON snapshot before every destructive write, acting as an undo/audit log — the modern equivalent of the old app's `.backup` files.

**`src/backend/services/film_service.py`** is the orchestration layer: building a TMDB search preview, creating a film (with its editions and genres in one transaction), merging a TMDB "refresh" while preserving manually-entered data (a rating the user typed in isn't overwritten by a blank fetch; a BBFC rating is only filled in if it was previously empty), and promoting or dismissing watchlist entries.

**`src/backend/services/sort_title.py`** computes the sort key used for alphabetical browsing. It strips leading articles ("The Batman" → sorts as "Batman"), treats leading numbers numerically rather than lexicographically (so "12 Strong" sorts before "102 Dalmatians"), and — using TMDB's collection data — groups a franchise's films together in release order rather than scattering them by each sequel's own subtitle.

**`src/backend/clients/`** wrap the TMDB and OMDb HTTP APIs with `httpx.AsyncClient`, decoding responses as UTF-8 explicitly rather than relying on auto-detected encoding (the original `requests`-based client occasionally mojibake'd non-English cast names for exactly this reason).

---

## Features

### Browsing

- Poster-grid view with hover previews (rating, BBFC, formats owned)
- Live title search that filters the grid as you type
- Filters: watched/unwatched, format (Blu-ray, DVD, or both), multi-select genre, BBFC rating — all combinable, with active filters shown as removable chips
- Sort by title (franchise-aware), highest rated, your own rating, or release year

### Adding films

- Search TMDB by title, preview full metadata before saving, optionally add one or more physical editions (format, cuts, packaging, sound, region, etc.) in the same step
- Add straight to the collection, or to the **watchlist** for films you want but don't yet own
- **Scan packaging photos**: photograph the front and/or back of a disc case (from your phone, if running via `Run Mobile App Server.bat`) and the app OCRs it locally (Tesseract, no cloud API) to prefill format, aspect ratio, sound, region, discs, publisher, extras, and cuts — reviewed and edited before saving, same as everything else in the edition form

### Editing

- Toggle watched status with one click
- Edit notes, personal rating, and Letterboxd rating directly
- "Refresh from TMDB" re-fetches fresh metadata and shows a preview before committing — a title mismatch (wrong TMDB ID) is refused rather than silently overwriting the record
- Add, edit, or delete individual physical editions, with duplicate-edition detection

### Watchlist

Films you want to watch or buy live in a separate view, excluded from the main collection. From there:
- **Seen It** removes the entry from the watchlist without adding it to the collection (this app tracks a *physical* collection, so "watched it on streaming" isn't the same as owning a copy)
- **Bought It** promotes the film into the collection, where physical edition details can then be added

### Safety

- Deleting a film requires typing its title to confirm
- Every destructive change is snapshotted to `film_history` first

---

## Running the Project

### 1. Requirements

Python 3.11+.

```bash
python -m pip install -e ".[dev]"
```

For the disc-packaging photo scan, also install the [Tesseract OCR binary](https://github.com/UB-Mannheim/tesseract/wiki) (Windows build). If it's not on your PATH, set `TESSERACT_CMD` in `.env` to its install location.

### 2. Configure environment variables

Copy `.env.example` to `.env` and fill in:

```
TMDB_BEARER_TOKEN=   # TMDB API Read Access Token
OMDB_API_KEY=        # OMDb API key
```

`DATABASE_PATH` and `POSTER_FOLDER` have sensible defaults and don't need to be changed.

### 3. Run it

Double-click **`Run Program.bat`** (Windows) — it starts the server and opens your browser automatically — or run directly:

```bash
python -m uvicorn backend.main:app --port 8000
```

Then open **http://127.0.0.1:8000**. The SQLite database and poster folder are created automatically on first run.

### 4. Run the tests

```bash
python -m pytest
```

---

## Installing as a PWA on your phone (one-time setup)

The app can be installed on a phone as a standalone app (home-screen icon, no browser chrome), reachable over your home WiFi only - no port forwarding, no remote access. Chrome requires HTTPS for a real install, so this uses [mkcert](https://github.com/FiloSottile/mkcert) to create a locally-trusted certificate for your home network - free, no domain name, no third-party account.

1. **Install mkcert** on the PC running the server (`choco install mkcert`, or download the `.exe` from mkcert's GitHub releases).
2. **Run `mkcert -install`** once - this installs a local root CA into Windows' (and Chrome's) trust store.
3. **Find your PC's LAN IP and hostname**: `ipconfig` for the IP, `hostname` for the name (its mDNS address is `<hostname>.local`).
4. **Generate a cert** from the repo root, covering all the addresses you might use:
   ```bash
   mkcert -cert-file certs/dev-cert.pem -key-file certs/dev-key.pem <lan-ip> <hostname>.local localhost 127.0.0.1
   ```
   Including `<hostname>.local` means the cert keeps working even after your router reassigns the LAN IP.
5. **Trust the CA on your phone**: copy the root CA (find its location with `mkcert -CAROOT`, the file is `rootCA.pem`) to your phone, then Android Settings → Security & privacy → More security settings → Encryption & credentials → Install a certificate → CA certificate. Confirm it's trusted for Wi-Fi/apps.
6. **Run `Run Mobile App Server.bat`** instead of `Run Program.bat` - it binds the server to your LAN with HTTPS.
7. On your phone, on the same WiFi, visit `https://<hostname>.local:8000` in Chrome. No security warning should appear. Use Chrome's install prompt (or ⋮ menu → "Install app"/"Add to Home Screen") to install it.

---

## Data Model

Each film is a row in `films` with normalised child tables for its many-valued data:

```
films
├── genres            (many-to-many via a per-film join table)
├── cast_members       (actor, character, billing order)
├── crew_members       (name, role, sort order — one table, nine roles)
├── cuts                (name, runtime, BBFC rating — e.g. "Theatrical Edition")
└── editions            (format, edition name, packaging, aspect ratio, ...)
    ├── edition_cuts     (which of the film's cuts this edition contains)
    ├── edition_sound
    └── edition_extras
```

Ratings are stored per source (`rating_tmdb`, `rating_imdb`, `rating_rotten_tomatoes`, `rating_letterboxd`, `rating_user`) alongside a precomputed `rating_combined` — the average of whichever external sources are populated, normalised to a 0–10 scale, recalculated whenever a source rating changes. A film's personal rating is always kept separate from that average.

---

## Development History

**v1 — Terminal importer.** A CLI script searched TMDB, let the user pick a result, and printed the metadata.

**v2–v9 — Obsidian integration.** The importer grew to write Markdown notes with YAML frontmatter into an Obsidian vault, add poster downloads and cast/crew data, support updating existing records, track physical editions separately from film metadata, and fix matching bugs uncovered by the real collection — Unicode titles (`Alien` vs `Alien³`), duplicate titles across different films (`Planet of the Apes` 1968 vs 2001), and Windows filename sanitisation.

**v10 — Web app rebuild.** The terminal/Obsidian workflow was replaced entirely with this FastAPI + SQLite application: the 364-film collection was migrated from the Obsidian vault in one pass, then the app grew a REST API, a browser frontend, TMDB-refresh and edit flows, a watchlist, franchise-aware sorting, and a themed UI — while carrying over the matching, sorting, and data-preservation logic the earlier versions had already worked out.

---

## Testing

The pure-function services (title normalisation, sort-key computation, rating aggregation) have unit test coverage under `src/backend/tests/`, including the specific edge cases discovered during real-collection use: `Alien³`, both `Planet of the Apes` entries, numeric-leading titles (`'71`, `10 Cloverfield Lane`, `102 Dalmatians`), and franchise chronological ordering (Captain America, Alien, Bourne).

The rest of the application (API endpoints, database writes, the TMDB refresh/merge logic) has been exercised through manual and scripted end-to-end testing against the real migrated collection rather than an automated integration suite.

---

## Future Improvements

- **Media playback** — the schema already reserves a `media_file_path` column; a range-request streaming endpoint (FastAPI/Starlette supports this natively) would let ripped video files be played directly from the app
- **Packaging for distribution** — Dockerising the app so others could self-host it against their own library, in the spirit of Jellyfin/Plex/Sonarr
- **Native wrapper** — wrapping the frontend with Tauri/Electron for a desktop app icon (the mobile side is done: installable as a PWA over local HTTPS, see above)
- **Browse by franchise** — a dedicated collection/franchise view, now that TMDB collection membership is already captured
- **Restore from history** — `film_history` already snapshots every destructive change; a UI to browse and restore from it would complete the undo story
- **Automated API/integration tests** — extend the current unit-test coverage to the FastAPI routes and database layer

---

## Skills Demonstrated

- REST API design with FastAPI, Pydantic request/response validation, and OpenAPI documentation
- Relational schema design with SQLAlchemy 2.0 (normalised child tables, junction tables, cascading deletes)
- Async Python (httpx-based API clients, async route handlers)
- Frontend development without a framework: DOM manipulation, event delegation, CSS custom properties for theming, responsive layout
- REST client/server integration between a vanilla JS frontend and a JSON API
- Data migration: moving an existing dataset from flat files (Markdown/YAML) into a relational database, with idempotent re-run safety
- Unit testing pure business logic with pytest
- Debugging real framework gotchas surfaced during development — a SQLAlchemy flush-ordering bug (INSERTs before DELETEs within one flush breaking a clear-and-re-add pattern), a CSS cascade bug (author styles silently overriding the `hidden` attribute), and a character-encoding bug in the original API client
- Designing for backward-incompatible schema evolution — every new field added during development was backfilled onto the real, already-populated collection rather than requiring a fresh start

---

## Author

**Sean Dixon**
