# ==============================================================
# TEXT UTILS — small, generic string helpers shared by other services
# ==============================================================

"""Small, generic string helpers shared by a couple of other services.
Nothing in here knows about films, editions, or the database - it's pure
text manipulation, kept separate so it's easy to find and easy to unit test
(see backend/tests/test_text_utils.py)."""

import re
import unicodedata


def normalise_title(title: str | None) -> str:
    """Normalise a film title for reliable comparisons.

    Used by the "does this TMDB search result actually match a film already
    in the collection" check in the refresh flow (film_service.py) - two
    titles that only differ by punctuation, capitalisation, or special
    characters (e.g. "Alien³" vs "Alien 3") should still count as the same film.
    """
    if not title:
        return ""

    # Convert compatible Unicode characters to standard forms, e.g. Alien³ -> Alien3.
    title = unicodedata.normalize("NFKC", title)
    title = title.lower()
    title = re.sub(r"[^a-z0-9]+", " ", title)

    return " ".join(title.split())


def remove_duplicates(names: list[str]) -> list[str]:
    """Remove duplicate names while preserving their original order.

    Used when assembling crew lists from TMDB credits, since one person can
    have multiple credits on the same film (e.g. both "writer" and
    "director") and would otherwise be listed twice.
    """
    return list(dict.fromkeys(names))
