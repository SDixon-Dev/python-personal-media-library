import re
import unicodedata


def normalise_title(title: str | None) -> str:
    """Normalise a film title for reliable comparisons.

    Ported as-is from src/obsidian_manager.py. Used both by the Obsidian
    migration script and by the "does this TMDB selection actually match the
    existing record" guard in the refresh flow.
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

    Ported as-is from src/main.py - still needed assembling crew lists from
    TMDB credits, since one person can have multiple credits on the same film.
    """
    return list(dict.fromkeys(names))
