from backend.services.sort_title import compute_grouping_sort_key, compute_sort_title


def test_strips_leading_the():
    assert compute_sort_title("The Batman") == "Batman"


def test_strips_leading_a():
    assert compute_sort_title("A Quiet Place") == "Quiet Place"


def test_strips_leading_an():
    assert compute_sort_title("An American Werewolf in London") == "American Werewolf in London"


def test_no_leading_article_is_unchanged():
    assert compute_sort_title("Alien") == "Alien"


def test_does_not_strip_mid_word_a():
    # "Alien" starts with "A" but is not the word "A " - must not be stripped.
    assert compute_sort_title("Alien3") == "Alien3"


def test_bare_article_title_is_not_emptied():
    assert compute_sort_title("A") == "A"


def test_empty_title():
    assert compute_sort_title("") == ""


def test_leading_whitespace_is_trimmed():
    assert compute_sort_title("  The Batman  ") == "Batman"


def test_numeric_titles_sort_by_value_not_lexicographically():
    titles = ["102 Dalmatians", "12 Strong", "10 Cloverfield Lane", "'71"]
    ordered = sorted(titles, key=compute_sort_title)
    assert ordered == ["10 Cloverfield Lane", "12 Strong", "'71", "102 Dalmatians"]


def test_apostrophe_prefixed_number():
    assert compute_sort_title("'71") == "0000000071"


def test_number_with_remainder_keeps_remainder_for_stable_ordering():
    assert compute_sort_title("12 Strong") == "0000000012 Strong"


def test_pure_numeric_title():
    assert compute_sort_title("1917") == "0000001917"


def test_letter_leading_title_is_not_treated_as_numeric():
    assert compute_sort_title("8 Mile") == "0000000008 Mile"
    assert compute_sort_title("Alien") == "Alien"


def test_franchise_films_sort_chronologically_not_alphabetically():
    films = [
        ("Captain America: Civil War", "Captain America Collection", 2016),
        ("Captain America: The First Avenger", "Captain America Collection", 2011),
        ("Captain America: The Winter Soldier", "Captain America Collection", 2014),
    ]
    ordered = sorted(films, key=lambda f: compute_grouping_sort_key(f[0], f[1], f[2]))
    assert [f[0] for f in ordered] == [
        "Captain America: The First Avenger",
        "Captain America: The Winter Soldier",
        "Captain America: Civil War",
    ]


def test_franchise_groups_at_its_own_alphabetical_position():
    # "Alien" (standalone-looking title) and its franchise siblings should
    # all land together, right where "Alien" would sort on its own.
    films = [
        ("Alien: Covenant", "Alien Collection", 2017),
        ("Alien", "Alien Collection", 1979),
        ("Aliens", "Alien Collection", 1986),
        ("Alien³", "Alien Collection", 1992),
        ("Alien Resurrection", "Alien Collection", 1997),
    ]
    ordered = sorted(films, key=lambda f: compute_grouping_sort_key(f[0], f[1], f[2]))
    assert [f[0] for f in ordered] == [
        "Alien",
        "Aliens",
        "Alien³",
        "Alien Resurrection",
        "Alien: Covenant",
    ]


def test_collection_name_the_prefix_is_stripped_for_grouping():
    # "The Bourne Collection" should group at "Bourne", matching where
    # "The Bourne Identity" would already sort under normal article-stripping.
    key = compute_grouping_sort_key("The Bourne Identity", "The Bourne Collection", 2002)
    assert key.startswith("Bourne\x1f")


def test_standalone_film_falls_back_to_plain_title_grouping():
    # No collection at all -> behaves exactly like compute_sort_title did before.
    key = compute_grouping_sort_key("The Batman", None, 2022)
    assert key.split("\x1f")[0] == "Batman"


def test_unrelated_titles_still_interleave_correctly_around_a_franchise():
    films = [
        ("Alien vs. Predator", None, 2004),
        ("Alien", "Alien Collection", 1979),
        ("Aliens", "Alien Collection", 1986),
        ("All Quiet on the Western Front", None, 2022),
    ]
    ordered = sorted(films, key=lambda f: compute_grouping_sort_key(f[0], f[1], f[2]))
    assert [f[0] for f in ordered] == [
        "Alien",
        "Aliens",
        "Alien vs. Predator",
        "All Quiet on the Western Front",
    ]
