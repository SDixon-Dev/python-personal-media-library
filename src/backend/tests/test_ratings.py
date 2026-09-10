# ==============================================================
# TESTS — ratings.compute_combined_rating()
# ==============================================================

"""Tests for services/ratings.py's compute_combined_rating() - checks each
source's scale conversion individually, plus the "average only what's
present" behaviour."""

from backend.services.ratings import compute_combined_rating


def test_all_sources_present():
    # tmdb=8.0, imdb=8.0, rt=90 -> 9.0, letterboxd=4.0 -> 8.0
    result = compute_combined_rating(
        rating_tmdb=8.0,
        rating_imdb=8.0,
        rating_rotten_tomatoes=90,
        rating_letterboxd=4.0,
    )
    assert result == 8.25


def test_only_tmdb_present():
    result = compute_combined_rating(
        rating_tmdb=7.2,
        rating_imdb=None,
        rating_rotten_tomatoes=None,
        rating_letterboxd=None,
    )
    assert result == 7.2


def test_no_sources_present():
    result = compute_combined_rating(
        rating_tmdb=None,
        rating_imdb=None,
        rating_rotten_tomatoes=None,
        rating_letterboxd=None,
    )
    assert result is None


def test_rotten_tomatoes_scaled_from_percentage():
    result = compute_combined_rating(
        rating_tmdb=None,
        rating_imdb=None,
        rating_rotten_tomatoes=50,
        rating_letterboxd=None,
    )
    assert result == 5.0


def test_letterboxd_scaled_from_five_point_scale():
    result = compute_combined_rating(
        rating_tmdb=None,
        rating_imdb=None,
        rating_rotten_tomatoes=None,
        rating_letterboxd=2.5,
    )
    assert result == 5.0
