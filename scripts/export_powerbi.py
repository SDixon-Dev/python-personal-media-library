# ==============================================================
# EXPORT POWERBI — dumps the live database into CSVs for Power BI
# ==============================================================

"""Export the live media-library database into CSVs for Power BI.

The Power BI dashboard originally read from a one-off Obsidian-based CSV
export (importer/analytics_export.py). That export is now stale - the
underlying app was rebuilt (v10) into a FastAPI/SQLAlchemy/SQLite service,
and the CSV was never reconnected to it. This script reads directly from
the current database instead, so the dashboard reflects the real, current
collection.

It writes three related CSVs rather than one flat table, matching the
database's own normalised shape:

  films.csv    one row per film (the fact table)
  genres.csv   one row per (film, genre) pair - a film has 1-6 genres,
               so this is a bridge table for a many-to-many relationship
               in Power BI, not a single "Primary Genre" column
  editions.csv one row per physical copy owned (a film can have more than
               one edition, e.g. a theatrical Blu-ray and a 4K reissue)

All three share a FilmID column (the database's own films.id) rather than
Title, because titles are not unique in this collection by design (e.g.
two different "Planet of the Apes" films) - see the main README's "Data
Model" section.

It also regenerates dixondatabase/importer/exports/film_library_powerbi.csv
in its original flat shape (see export_legacy_flat_csv) so the existing
page 1 "Home Dashboard" - already built against that exact file - reflects
live data after a plain Refresh in Power BI Desktop, without needing its
Power Query source or any measure rewritten. Use --legacy-path if that
file has moved, or --skip-legacy to skip it.

Usage:
    python scripts/export_powerbi.py [--include-watchlist] [--skip-legacy]

Run from the project root (python-personal-media-library/), or anywhere,
since the database path is resolved relative to this file.
"""

import argparse
import csv
import os
import sqlite3
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


# The database lives at data/media_library.sqlite3, one level up from
# this script (scripts/export_powerbi.py -> project root -> data/).
SCRIPT_DIRECTORY = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIRECTORY.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "media_library.sqlite3"
DB_PATH = Path(os.getenv("MEDIA_LIBRARY_DB_PATH", DEFAULT_DB_PATH))

EXPORT_DIRECTORY = SCRIPT_DIRECTORY.parent / "exports" / "powerbi"
EXPORT_DIRECTORY.mkdir(parents=True, exist_ok=True)

FILMS_EXPORT_FILE = EXPORT_DIRECTORY / "films.csv"
GENRES_EXPORT_FILE = EXPORT_DIRECTORY / "genres.csv"
EDITIONS_EXPORT_FILE = EXPORT_DIRECTORY / "editions.csv"

# The existing "Home Dashboard" page (page 1) was already built against a
# CSV with this exact shape (see importer/analytics_export.py, one level
# up from the dixondatabase project root). Rather than rewiring that
# page's Power Query source and every measure by hand, this script also
# regenerates that same file, from the live database, at its original
# path - so the existing dashboard just needs a Refresh, not a rebuild.
# Override with --legacy-path if the file has moved.
DEFAULT_LEGACY_EXPORT_FILE = (
    PROJECT_ROOT.parent / "importer" / "exports" / "film_library_powerbi.csv"
)

TMDB_BEARER_TOKEN = os.getenv("TMDB_BEARER_TOKEN")
TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w342"
TMDB_API_BASE_URL = "https://api.themoviedb.org/3"


def get_decade(year):
    """Convert a release year into its decade, e.g. 2014 -> 2010."""

    if year is None:
        return None

    return year - (year % 10)


def get_primary_cut(connection, film_id):
    """Return the film's first-recorded cut (runtime, BBFC), if any.

    A film can have multiple cuts (e.g. Theatrical vs Extended). This
    mirrors the old exporter's behaviour of using the first one as the
    "main" cut for a single Runtime/BBFC column on the fact table - the
    full set is still available in the `cuts` table for anyone who wants
    a cuts-level breakdown later.
    """

    row = connection.execute(
        """
        SELECT runtime, bbfc
        FROM cuts
        WHERE film_id = ?
        ORDER BY id
        LIMIT 1
        """,
        (film_id,),
    ).fetchone()

    if row is None:
        return None, None

    return row["runtime"], row["bbfc"]


# Fixed display order for the combined "Formats" text (e.g. "Blu-ray, DVD").
# Without this, the order reflects whichever order SQLite happens to
# return edition rows in for a given film - usually but not always the
# order editions were added - so two films with the same two formats can
# end up as "Blu-ray, DVD" and "DVD, Blu-ray": different text, so Power BI
# (and anything else grouping on this column) treats them as two separate
# categories instead of one.
FORMAT_DISPLAY_ORDER = ["4K UHD Blu-ray", "Blu-ray", "DVD"]


def get_format_summary(connection, film_id):
    """Return (formats, has_bluray, has_dvd, both_formats, edition_count)."""

    rows = connection.execute(
        "SELECT format FROM editions WHERE film_id = ?",
        (film_id,),
    ).fetchall()

    formats = list(dict.fromkeys(row["format"] for row in rows if row["format"]))
    formats.sort(
        key=lambda film_format: (
            FORMAT_DISPLAY_ORDER.index(film_format)
            if film_format in FORMAT_DISPLAY_ORDER
            else len(FORMAT_DISPLAY_ORDER)
        )
    )

    has_bluray = any("Blu-ray" in film_format for film_format in formats)
    has_dvd = "DVD" in formats
    both_formats = has_bluray and has_dvd

    return formats, has_bluray, has_dvd, both_formats, len(rows)


def get_poster_url(tmdb_id):
    """Return a web-accessible TMDB poster URL, or "" if unavailable.

    Requires TMDB_BEARER_TOKEN in the environment/.env. Skipped silently
    (not an error) if the token is missing or the request fails, since
    posters aren't required for the ratings/collection/watch-stats pages.
    """

    if not tmdb_id or not TMDB_BEARER_TOKEN:
        return ""

    try:
        import requests

        response = requests.get(
            f"{TMDB_API_BASE_URL}/movie/{tmdb_id}",
            headers={
                "Authorization": f"Bearer {TMDB_BEARER_TOKEN}",
                "accept": "application/json",
            },
            timeout=10,
        )
        response.raise_for_status()

        poster_path = response.json().get("poster_path")

        if not poster_path:
            return ""

        return f"{TMDB_IMAGE_BASE_URL}{poster_path}"

    except Exception as error:
        print(f"Could not retrieve poster URL for TMDB ID {tmdb_id}: {error}")
        return ""


def get_genres(connection, film_id):
    """Return (primary_genre, all_genres_joined) for one film.

    "Primary" is the first genre row inserted for the film (lowest id),
    matching the old Obsidian exporter's behaviour of using genres[0]
    from the order TMDB originally returned them in.
    """

    rows = connection.execute(
        "SELECT name FROM genres WHERE film_id = ? ORDER BY id",
        (film_id,),
    ).fetchall()

    names = [row["name"] for row in rows]

    primary = names[0] if names else ""

    return primary, ", ".join(names)


def export_legacy_flat_csv(connection, include_watchlist, fetch_posters, output_path):
    """Write a CSV matching the original film_library_powerbi.csv exactly.

    Same column names, same order, same True/False text for booleans, as
    importer/analytics_export.py used to produce from the Obsidian vault -
    just sourced from the live database instead. This is what lets the
    existing page 1 dashboard pick up current data with a plain Refresh,
    with no Power Query or measure changes needed.
    """

    query = "SELECT * FROM films"

    if not include_watchlist:
        query += " WHERE is_watchlist = 0"

    films = connection.execute(query).fetchall()

    fieldnames = [
        "Title",
        "Year",
        "Decade",
        "Primary Genre",
        "Genres",
        "Runtime",
        "BBFC",
        "IMDb",
        "Rotten Tomatoes",
        "Letterboxd",
        "TMDB",
        "Watched",
        "Has Blu-ray",
        "Has DVD",
        "Both Formats",
        "Formats",
        "Edition Count",
        "TMDB ID",
        "IMDb ID",
        "Poster",
        "Poster URL",
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()

        for film in films:
            runtime, bbfc = get_primary_cut(connection, film["id"])
            primary_genre, all_genres = get_genres(connection, film["id"])
            formats, has_bluray, has_dvd, both_formats, edition_count = get_format_summary(
                connection, film["id"]
            )

            poster_url = (
                get_poster_url(film["tmdb_id"]) if fetch_posters else ""
            )

            writer.writerow(
                {
                    "Title": film["title"],
                    "Year": film["year"],
                    "Decade": get_decade(film["year"]),
                    "Primary Genre": primary_genre,
                    "Genres": all_genres,
                    "Runtime": runtime,
                    "BBFC": bbfc,
                    "IMDb": film["rating_imdb"],
                    "Rotten Tomatoes": film["rating_rotten_tomatoes"],
                    "Letterboxd": film["rating_letterboxd"],
                    "TMDB": film["rating_tmdb"],
                    "Watched": bool(film["watched"]),
                    "Has Blu-ray": has_bluray,
                    "Has DVD": has_dvd,
                    "Both Formats": both_formats,
                    "Formats": ", ".join(formats),
                    "Edition Count": edition_count,
                    "TMDB ID": film["tmdb_id"],
                    "IMDb ID": film["imdb_id"],
                    "Poster": "",
                    "Poster URL": poster_url,
                }
            )

    return len(films)


def export_films(connection, include_watchlist, fetch_posters):
    """Write films.csv - one row per film, the fact table."""

    query = "SELECT * FROM films"

    if not include_watchlist:
        query += " WHERE is_watchlist = 0"

    films = connection.execute(query).fetchall()

    fieldnames = [
        "FilmID",
        "Title",
        "Year",
        "Decade",
        "Runtime",
        "BBFC",
        "IMDb",
        "RottenTomatoes",
        "Letterboxd",
        "TMDB",
        "UserRating",
        "CombinedRating",
        "Watched",
        "IsWatchlist",
        "HasBluray",
        "HasDVD",
        "BothFormats",
        "Formats",
        "EditionCount",
        "CollectionName",
        "TMDBID",
        "IMDBID",
        "PosterURL",
    ]

    with FILMS_EXPORT_FILE.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()

        for film in films:
            runtime, bbfc = get_primary_cut(connection, film["id"])
            formats, has_bluray, has_dvd, both_formats, edition_count = get_format_summary(
                connection, film["id"]
            )

            poster_url = (
                get_poster_url(film["tmdb_id"]) if fetch_posters else ""
            )

            writer.writerow(
                {
                    "FilmID": film["id"],
                    "Title": film["title"],
                    "Year": film["year"],
                    "Decade": get_decade(film["year"]),
                    "Runtime": runtime,
                    "BBFC": bbfc,
                    "IMDb": film["rating_imdb"],
                    "RottenTomatoes": film["rating_rotten_tomatoes"],
                    "Letterboxd": film["rating_letterboxd"],
                    "TMDB": film["rating_tmdb"],
                    "UserRating": film["rating_user"],
                    "CombinedRating": film["rating_combined"],
                    "Watched": bool(film["watched"]),
                    "IsWatchlist": bool(film["is_watchlist"]),
                    "HasBluray": has_bluray,
                    "HasDVD": has_dvd,
                    "BothFormats": both_formats,
                    "Formats": ", ".join(formats),
                    "EditionCount": edition_count,
                    "CollectionName": film["collection_name"],
                    "TMDBID": film["tmdb_id"],
                    "IMDBID": film["imdb_id"],
                    "PosterURL": poster_url,
                }
            )

    return len(films)


def export_genres(connection, include_watchlist):
    """Write genres.csv - a (FilmID, Genre) bridge table.

    Load this as its own table in Power BI with a many-to-one
    relationship to films.csv on FilmID. A genre-level visual (e.g.
    average CombinedRating by genre) then correctly counts a film
    toward every genre it belongs to, not just a single "primary" one.
    """

    query = """
        SELECT genres.film_id AS film_id, genres.name AS genre
        FROM genres
        JOIN films ON films.id = genres.film_id
    """

    if not include_watchlist:
        query += " WHERE films.is_watchlist = 0"

    rows = connection.execute(query).fetchall()

    with GENRES_EXPORT_FILE.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["FilmID", "Genre"])
        writer.writeheader()

        for row in rows:
            writer.writerow({"FilmID": row["film_id"], "Genre": row["genre"]})

    return len(rows)


def export_editions(connection, include_watchlist):
    """Write editions.csv - one row per physical copy owned."""

    query = """
        SELECT editions.*
        FROM editions
        JOIN films ON films.id = editions.film_id
    """

    if not include_watchlist:
        query += " WHERE films.is_watchlist = 0"

    rows = connection.execute(query).fetchall()

    fieldnames = [
        "FilmID",
        "Format",
        "EditionName",
        "Packaging",
        "AspectRatio",
        "Region",
        "Discs",
        "ReleaseYear",
        "Publisher",
        "Location",
    ]

    with EDITIONS_EXPORT_FILE.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow(
                {
                    "FilmID": row["film_id"],
                    "Format": row["format"],
                    "EditionName": row["edition_name"],
                    "Packaging": row["packaging"],
                    "AspectRatio": row["aspect_ratio"],
                    "Region": row["region"],
                    "Discs": row["discs"],
                    "ReleaseYear": row["release_year"],
                    "Publisher": row["publisher"],
                    "Location": row["location"],
                }
            )

    return len(rows)


def main():
    """Generate the Power BI dataset from the live database."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--include-watchlist",
        action="store_true",
        help="Include films on the watchlist (not yet owned), flagged via IsWatchlist.",
    )
    parser.add_argument(
        "--fetch-posters",
        action="store_true",
        help="Look up a web-accessible poster URL per film via the TMDB API "
        "(requires TMDB_BEARER_TOKEN). Slower - one request per film.",
    )
    parser.add_argument(
        "--legacy-path",
        type=Path,
        default=DEFAULT_LEGACY_EXPORT_FILE,
        help="Where to write the page-1-compatible flat CSV "
        f"(default: {DEFAULT_LEGACY_EXPORT_FILE}).",
    )
    parser.add_argument(
        "--skip-legacy",
        action="store_true",
        help="Don't write the page-1-compatible flat CSV, only the new "
        "films/genres/editions tables.",
    )
    args = parser.parse_args()

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found at {DB_PATH}. "
            "Set MEDIA_LIBRARY_DB_PATH if it lives somewhere else."
        )

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row

    print("\nPower BI Export (live database)")
    print("--------------------------------")
    print(f"Database: {DB_PATH}")

    film_count = export_films(connection, args.include_watchlist, args.fetch_posters)
    genre_count = export_genres(connection, args.include_watchlist)
    edition_count = export_editions(connection, args.include_watchlist)

    legacy_count = None
    if not args.skip_legacy:
        legacy_count = export_legacy_flat_csv(
            connection, args.include_watchlist, args.fetch_posters, args.legacy_path
        )

    connection.close()

    print(f"Films exported:    {film_count}  -> {FILMS_EXPORT_FILE}")
    print(f"Genre rows:        {genre_count}  -> {GENRES_EXPORT_FILE}")
    print(f"Edition rows:      {edition_count}  -> {EDITIONS_EXPORT_FILE}")

    if legacy_count is not None:
        print(f"Legacy flat CSV:   {legacy_count}  -> {args.legacy_path}")
        print(
            "\nThis overwrote the file page 1 already reads from, in the "
            "same shape it already expects - open the dashboard in Power "
            "BI Desktop and click Refresh (Home ribbon). No Power Query "
            "or measure changes should be needed."
        )

    print(
        "\nFor pages 2-4: Get Data > Text/CSV for films.csv/genres.csv/"
        "editions.csv, then in Model view relate genres.FilmID and "
        "editions.FilmID to films.FilmID (many-to-one, single direction)."
    )


if __name__ == "__main__":
    main()
