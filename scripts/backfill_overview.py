# ==============================================================
# BACKFILL OVERVIEW — fetch each film's TMDB synopsis
# ==============================================================

"""One-off backfill: fetch each film's synopsis ("overview") from TMDB.

The original terminal importer never fetched or stored this field, so every
film migrated from Obsidian has overview = None. This re-fetches it for any
film that has a tmdb_id but no overview yet.

Usage:
    python -m scripts.backfill_overview
"""

from __future__ import annotations

import asyncio

from backend.clients import tmdb_client
from backend.db import SessionLocal
from backend.models import Film

CONCURRENCY = 5


async def _fetch_one(semaphore: asyncio.Semaphore, film_id: int, tmdb_id: int) -> tuple[int, str | None, str | None]:
    async with semaphore:
        try:
            details = await tmdb_client.get_movie_details(tmdb_id)
            return film_id, details.get("overview") or None, None
        except Exception as error:  # noqa: BLE001 - best-effort backfill, report and move on
            return film_id, None, str(error)


async def run() -> None:
    session = SessionLocal()

    try:
        films = (
            session.query(Film)
            .filter(Film.tmdb_id.isnot(None))
            .filter((Film.overview.is_(None)) | (Film.overview == ""))
            .all()
        )

        if not films:
            print("Nothing to backfill - every film already has an overview.")
            return

        print(f"Backfilling overview for {len(films)} films...")

        semaphore = asyncio.Semaphore(CONCURRENCY)
        tasks = [_fetch_one(semaphore, film.id, film.tmdb_id) for film in films]
        results = await asyncio.gather(*tasks)

        films_by_id = {film.id: film for film in films}
        updated = 0
        failed: list[tuple[str, str]] = []

        for film_id, overview, error in results:
            if error:
                failed.append((films_by_id[film_id].title, error))
                continue
            if overview:
                films_by_id[film_id].overview = overview
                updated += 1

        session.commit()

        print(f"Updated {updated} films.")
        if failed:
            print(f"Failed for {len(failed)} films:")
            for title, error in failed:
                print(f"  - {title}: {error}")
    finally:
        session.close()


if __name__ == "__main__":
    asyncio.run(run())
