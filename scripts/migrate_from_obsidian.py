"""One-off migration: import existing Obsidian film notes into the new SQLite database.

Usage:
    python -m scripts.migrate_from_obsidian --dry-run   # prints a report, writes nothing
    python -m scripts.migrate_from_obsidian             # actually migrates

Requires OBSIDIAN_FILMS_FOLDER (and ideally OBSIDIAN_POSTER_FOLDER, to also
copy poster images) set in the project's .env file.

Re-running this script is safe: a film already present in the new database
(matched by tmdb_id, or by normalised title+year as a fallback) is skipped,
not duplicated or overwritten.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Import our own settings BEFORE obsidian_manager: obsidian_manager.py calls
# load_dotenv() at import time, which (depending on python-dotenv's version)
# can resolve relative to *its own* file location and pick up src/.env's
# placeholder values into the process environment - and since pydantic-settings
# treats real env vars as higher priority than .env file values, importing
# obsidian_manager first would silently clobber our own settings with junk.
# Instantiating `settings` first avoids that entirely.
from backend.config import settings  # noqa: E402
from backend.db import SessionLocal, init_db  # noqa: E402

# src/obsidian_manager.py is not an installed package - import it directly by path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import obsidian_manager  # noqa: E402
from backend.models import (  # noqa: E402
    CREW_ROLES,
    CastMember,
    Cut,
    Edition,
    EditionCut,
    EditionExtra,
    EditionSound,
    Film,
    Genre,
    CrewMember,
)
from backend.services.ratings import compute_combined_rating  # noqa: E402
from backend.services.sort_title import compute_sort_title  # noqa: E402
from backend.services.text_utils import normalise_title  # noqa: E402


@dataclass
class MigrationReport:
    migrated: list[str] = field(default_factory=list)
    skipped_existing: list[str] = field(default_factory=list)
    skipped_errors: list[tuple[str, str]] = field(default_factory=list)
    posters_copied: int = 0
    posters_missing: list[str] = field(default_factory=list)

    def print_summary(self) -> None:
        print("\n" + "=" * 60)
        print("Migration summary")
        print("=" * 60)
        print(f"Migrated:         {len(self.migrated)}")
        print(f"Already present:  {len(self.skipped_existing)}")
        print(f"Failed to parse:  {len(self.skipped_errors)}")
        print(f"Posters copied:   {self.posters_copied}")
        print(f"Posters missing:  {len(self.posters_missing)}")

        if self.skipped_errors:
            print("\nFiles that failed to parse:")
            for filename, reason in self.skipped_errors:
                print(f"  - {filename}: {reason}")

        if self.posters_missing:
            print("\nFilms with no poster file found:")
            for title in self.posters_missing:
                print(f"  - {title}")


def extract_notes_section(body: str) -> str | None:
    """Pull free-text content out of the Markdown "## Notes" section, if any.

    The old app never parsed this back out of a note - it's manually written
    prose living in the note body. Extracting it here avoids silently losing
    real data the user may have typed into Obsidian.
    """
    marker = "## Notes"
    index = body.find(marker)

    if index == -1:
        return None

    text = body[index + len(marker):].strip()
    return text or None


def find_existing_film(session, *, tmdb_id: int | None, title: str, year: int | None) -> Film | None:
    if tmdb_id is not None:
        existing = session.query(Film).filter(Film.tmdb_id == tmdb_id).one_or_none()
        if existing:
            return existing

    target_title = normalise_title(title)

    for candidate in session.query(Film).filter(Film.year == year).all():
        if normalise_title(candidate.title) == target_title:
            return candidate

    return None


def migrate_one_note(session, filename: str, metadata: dict, body: str, *, dry_run: bool, report: MigrationReport) -> None:
    title = metadata.get("title")

    if not title:
        report.skipped_errors.append((filename, "no title in frontmatter"))
        return

    year = metadata.get("year")
    tmdb_id = (metadata.get("ids") or {}).get("tmdb")

    existing = find_existing_film(session, tmdb_id=tmdb_id, title=title, year=year)
    if existing:
        report.skipped_existing.append(title)
        return

    ratings = metadata.get("ratings") or {}
    rating_tmdb = ratings.get("tmdb")
    rating_imdb = ratings.get("imdb")
    rating_rt = ratings.get("rotten_tomatoes")
    rating_letterboxd = ratings.get("letterboxd")

    film = Film(
        title=title,
        sort_title=compute_sort_title(title),
        year=year,
        tmdb_id=tmdb_id,
        imdb_id=(metadata.get("ids") or {}).get("imdb"),
        rating_tmdb=rating_tmdb,
        rating_imdb=rating_imdb,
        rating_rotten_tomatoes=rating_rt,
        rating_letterboxd=rating_letterboxd,
        rating_combined=compute_combined_rating(
            rating_tmdb=rating_tmdb,
            rating_imdb=rating_imdb,
            rating_rotten_tomatoes=rating_rt,
            rating_letterboxd=rating_letterboxd,
        ),
        watched=bool(metadata.get("watched", False)),
        notes=extract_notes_section(body),
    )

    for genre_name in metadata.get("genres") or []:
        film.genres.append(Genre(name=genre_name))

    for index, person in enumerate(metadata.get("cast") or []):
        film.cast_members.append(
            CastMember(actor=person.get("actor", "Unknown"), character=person.get("character"), billing_order=index)
        )

    crew = metadata.get("crew") or {}
    for role in CREW_ROLES:
        for index, name in enumerate(crew.get(role) or []):
            film.crew_members.append(CrewMember(role=role, name=name, sort_order=index))

    cuts_by_name: dict[str, Cut] = {}
    for cut_data in metadata.get("cuts") or []:
        cut_name = cut_data.get("name")
        if not cut_name:
            continue
        cut = Cut(name=cut_name, runtime=cut_data.get("runtime"), bbfc=cut_data.get("bbfc"))
        film.cuts.append(cut)
        cuts_by_name[cut_name] = cut

    for edition_data in metadata.get("editions") or []:
        edition = Edition(
            format=edition_data.get("format") or "Unknown",
            edition_name=edition_data.get("edition_name") or "Standard Edition",
            packaging=edition_data.get("packaging"),
            aspect_ratio=edition_data.get("aspect_ratio"),
            region=edition_data.get("region"),
            discs=edition_data.get("discs"),
            release_year=edition_data.get("release_year"),
            publisher=edition_data.get("publisher"),
            location=edition_data.get("location"),
        )
        film.editions.append(edition)

        for cut_name in edition_data.get("cuts") or []:
            cut = cuts_by_name.get(cut_name)
            if cut is None:
                # Edition references a cut not present in the film's cuts list.
                # migrate_metadata() normally backfills this, but guard anyway.
                cut = Cut(name=cut_name)
                film.cuts.append(cut)
                cuts_by_name[cut_name] = cut
            edition.cut_links.append(EditionCut(cut=cut))

        for value in edition_data.get("sound") or []:
            edition.sound.append(EditionSound(value=value))

        for value in edition_data.get("extras") or []:
            edition.extras.append(EditionExtra(value=value))

    # Poster: copy from the Obsidian poster folder into the app's own poster storage.
    if tmdb_id is not None and settings.obsidian_poster_folder is not None:
        source_poster = settings.obsidian_poster_folder / f"{tmdb_id}.jpg"

        if source_poster.exists():
            film.poster_path = f"{tmdb_id}.jpg"

            if not dry_run:
                settings.poster_folder.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_poster, settings.poster_folder / f"{tmdb_id}.jpg")

            report.posters_copied += 1
        else:
            report.posters_missing.append(title)
    else:
        report.posters_missing.append(title)

    if not dry_run:
        session.add(film)

    report.migrated.append(title)


def run_migration(*, dry_run: bool) -> MigrationReport:
    if not settings.obsidian_films_folder:
        raise SystemExit(
            "OBSIDIAN_FILMS_FOLDER is not set in .env - point it at your existing Obsidian Films folder."
        )

    if not settings.obsidian_films_folder.is_dir():
        raise SystemExit(f"OBSIDIAN_FILMS_FOLDER does not exist: {settings.obsidian_films_folder}")

    report = MigrationReport()

    if not dry_run:
        init_db()

    session = SessionLocal()

    try:
        note_files = sorted(p for p in settings.obsidian_films_folder.iterdir() if p.suffix == ".md")

        for note_path in note_files:
            content = note_path.read_text(encoding="utf-8")

            try:
                metadata, body = obsidian_manager.parse_frontmatter(content)
                metadata = obsidian_manager.migrate_metadata(metadata)
            except Exception as error:  # noqa: BLE001 - deliberately broad, this is a best-effort migration
                report.skipped_errors.append((note_path.name, str(error)))
                continue

            try:
                migrate_one_note(session, note_path.name, metadata, body, dry_run=dry_run, report=report)
            except Exception as error:  # noqa: BLE001
                report.skipped_errors.append((note_path.name, str(error)))
                session.rollback()

        if not dry_run:
            session.commit()
    finally:
        session.close()

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Report what would happen without writing anything")
    args = parser.parse_args()

    report = run_migration(dry_run=args.dry_run)
    report.print_summary()

    if args.dry_run:
        print("\nDry run only - nothing was written. Re-run without --dry-run to migrate for real.")


if __name__ == "__main__":
    main()
