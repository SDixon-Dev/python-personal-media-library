# ==============================================================
# BACKFILL FRANCHISE SORT — fetch TMDB collections, recompute sort_title
# ==============================================================

"""One-off backfill: fetch each film's TMDB "collection" (franchise) and
recompute sort_title so sequels group together in release order instead of
scattering alphabetically by their own subtitle (e.g. "Captain America:
Civil War" no longer sorts before "...The First Avenger").

The original terminal importer never fetched belongs_to_collection, so every
film migrated from Obsidian has collection_name = None. This re-fetches it
for any film with a tmdb_id, then recomputes sort_title for every film
(collection members and standalones alike) using the new compound key format.

Usage:
    python -m scripts.backfill_franchise_sort
"""

from __future__ import annotations

import asyncio

from backend.clients import tmdb_client
from backend.db import SessionLocal
from backend.models import Film
from backend.services.sort_title import compute_grouping_sort_key

CONCURRENCY = 5


async def _fetch_one(semaphore: asyncio.Semaphore, film_id: int, tmdb_id: int) -> tuple[int, str | None, str | None]:
    async with semaphore:
        try:
            details = await tmdb_client.get_movie_details(tmdb_id)
            collection = details.get("belongs_to_collection")
            return film_id, (collection.get("name") if collection else None), None
        except Exception as error:  # noqa: BLE001 - best-effort backfill, report and move on
            return film_id, None, str(error)


async def run() -> None:
    session = SessionLocal()

    try:
        films = session.query(Film).all()
        with_tmdb_id = [f for f in films if f.tmdb_id is not None]

        print(f"Fetching collection membership for {len(with_tmdb_id)} films...")

        semaphore = asyncio.Semaphore(CONCURRENCY)
        tasks = [_fetch_one(semaphore, f.id, f.tmdb_id) for f in with_tmdb_id]
        results = await asyncio.gather(*tasks)

        films_by_id = {f.id: f for f in films}
        failed: list[tuple[str, str]] = []
        in_franchise = 0

        for film_id, collection_name, error in results:
            if error:
                failed.append((films_by_id[film_id].title, error))
                continue
            films_by_id[film_id].collection_name = collection_name
            if collection_name:
                in_franchise += 1

        # Recompute sort_title for every film, not just ones with a
        # collection - the compound key format changed for everyone.
        for film in films:
            film.sort_title = compute_grouping_sort_key(film.title, film.collection_name, film.year)

        session.commit()

        print(f"Updated sort_title for {len(films)} films ({in_franchise} belong to a TMDB collection).")
        if failed:
            print(f"Failed to fetch collection info for {len(failed)} films (sort_title still recomputed without it):")
            for title, error in failed:
                print(f"  - {title}: {error}")
    finally:
        session.close()


if __name__ == "__main__":
    asyncio.run(run())