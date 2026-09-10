# ==============================================================
# RATINGS — computes the single "Combined" rating shown on every film
# ==============================================================

"""The "Combined" rating shown on every film - a single function, called
from film_service.py every time a film's ratings change (on create, on
manual edit, and on refresh-from-TMDB), so the stored rating_combined
column never drifts out of sync with its inputs."""


def compute_combined_rating(
    *,
    rating_tmdb: float | None,
    rating_imdb: float | None,
    rating_rotten_tomatoes: int | None,
    rating_letterboxd: float | None,
) -> float | None:
    """Average whichever external ratings are populated, normalised to a 0-10 scale.

    - TMDB and IMDb are already 0-10.
    - Rotten Tomatoes is 0-100 -> divide by 10.
    - Letterboxd is 0-5 -> multiply by 2.

    A film missing a source (e.g. no OMDb match) is never penalised - it's
    just averaged over the sources it does have. Returns None if no source
    rating is present at all. The user's personal rating (rating_user) is
    intentionally NOT part of this average - it's a separate, manually
    entered value shown alongside the combined rating, not folded into it.
    """
    normalised: list[float] = []

    if rating_tmdb is not None:
        normalised.append(rating_tmdb)

    if rating_imdb is not None:
        normalised.append(rating_imdb)

    if rating_rotten_tomatoes is not None:
        normalised.append(rating_rotten_tomatoes / 10)

    if rating_letterboxd is not None:
        normalised.append(rating_letterboxd * 2)

    if not normalised:
        return None

    return round(sum(normalised) / len(normalised), 2)
