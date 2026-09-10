# ==============================================================
# TESTS — text_utils: normalise_title() and remove_duplicates()
# ==============================================================

"""Tests for services/text_utils.py's two small string helpers."""

from backend.services.text_utils import normalise_title, remove_duplicates


def test_unicode_superscript_is_normalised():
    # Alien vs Alien³ must NOT normalise to the same string - they are different films.
    assert normalise_title("Alien") == "alien"
    assert normalise_title("Alien³") == "alien3"
    assert normalise_title("Alien") != normalise_title("Alien³")


def test_punctuation_becomes_spaces():
    assert normalise_title("The Lord of the Rings: The Two Towers") == (
        "the lord of the rings the two towers"
    )


def test_case_and_whitespace_insensitive():
    assert normalise_title("  Planet   of the Apes  ") == "planet of the apes"


def test_none_and_empty():
    assert normalise_title(None) == ""
    assert normalise_title("") == ""


def test_remove_duplicates_preserves_order():
    assert remove_duplicates(["Bob", "Alice", "Bob", "Carol"]) == ["Bob", "Alice", "Carol"]
