# ==============================================================
# SORT TITLE — computes the franchise-aware, article-stripped sort key
# ==============================================================

"""Computes the hidden `sort_title` column every Film row stores (see
models.py) - never shown to the user, only used to order the browse grid
sensibly. Two things a plain alphabetical sort on `title` gets wrong that
this fixes:

  1. Articles: "The Batman" should sort at "B", not "T".
  2. Numbers: "12 Strong" should sort by the *value* 12, not the character
     "1" - otherwise "102 Dalmatians" (starts with "1") sorts before
     "12 Strong" (starts with "1" too, but the next character "0" < "2").
  3. Franchises: "Captain America: Civil War" should sit next to its own
     prequels/sequels in release order, not scattered alphabetically by
     each film's own subtitle.

compute_sort_title() handles the first two on any single title.
compute_grouping_sort_key() builds on it to handle the third, using TMDB's
"collection" grouping - with a manual opt-out list for collections that
don't actually make a good visual grouping (see _UNGROUPED_COLLECTIONS).
Whichever one film_service.py calls, the result is written to sort_title
by services/film_service.py whenever a film is created or refreshed.
"""

import re

_LEADING_ARTICLE = re.compile(r"^(the|a|an)\s+(\S.*)$", re.IGNORECASE)

# Leading punctuation (e.g. the apostrophe in "'71"), then a run of digits.
_LEADING_NUMBER = re.compile(r"^[^0-9A-Za-z]*(\d+)(.*)$")

# Wide enough that no realistic film title's leading number overflows it.
_NUMBER_PAD_WIDTH = 10


def compute_sort_title(title: str) -> str:
    """Compute a sort key so browsing orders titles the way a person expects.

    The film's actual title is never changed - this only feeds the sort_title
    column used for ordering:
    - Strips a leading article ("The Batman" -> "Batman"), but "A" (nothing
      left after the article) is left alone rather than sorting as "".
    - Numerically-leading titles ("'71", "10 Cloverfield Lane", "12 Strong",
      "102 Dalmatians") are zero-padded so they sort by numeric value (10 <
      12 < 71 < 102) instead of as plain strings, where "102..." < "12..."
      because '0' < '2' in the second character.
    """
    if not title:
        return ""

    working = title.strip()

    article_match = _LEADING_ARTICLE.match(working)
    if article_match:
        working = article_match.group(2).strip()

    number_match = _LEADING_NUMBER.match(working)
    if number_match:
        number = int(number_match.group(1))
        remainder = number_match.group(2).strip()
        return f"{number:0{_NUMBER_PAD_WIDTH}d} {remainder}".strip()

    return working


# TMDB collection names follow the pattern "X Collection" (e.g. "Alien
# Collection", "The Bourne Collection"). Stripping the suffix and running it
# through the same article/number handling as a normal title means a
# franchise groups at the same alphabetical spot its first film would occupy
# on its own - "The Bourne Collection" -> "Bourne", right where "The Bourne
# Identity" already sorted.
_COLLECTION_SUFFIX = re.compile(r"\s+Collection\s*$", re.IGNORECASE)

# Separates the three parts of the compound sort key below. Never appears in
# real text, so it can't accidentally collide with a title or collection name.
_KEY_SEPARATOR = "\x1f"

# Sentinel so a collection film with no known year sorts after its dated
# siblings, instead of before everything at "0000".
_UNKNOWN_YEAR_KEY = "9999"

# TMDB's "belongs_to_collection" is a mixed bag: sometimes it's a same-series
# sequel run (Bourne, Alien, Captain America) where grouping under the
# collection is exactly right, and sometimes it isn't a good visual grouping:
# - "The Space Odyssey Series" doesn't share any wording with "2001: A Space
#   Odyssey", so grouping by it strips the film's leading "2001" and moves it
#   from the numbered-titles cluster to the "S" section instead.
# - "Man of Steel Collection" links every DC Extended Universe film sharing
#   Superman (Man of Steel, Batman v Superman, ...) rather than a same-title
#   sequel run, which is a real TMDB relationship but not one this collection
#   wants adjacent while browsing.
# - "Prometheus Collection" (Prometheus, Alien: Covenant) is TMDB's own
#   separate collection from "Alien Collection" (Alien, Aliens, ...) - not
#   an exception to the Alien grouping, just its own ungrouped collection.
# - "James Bond Collection" spans 25+ films across six decades and several
#   actors - not the same-title sequel run this grouping is meant for, so
#   each Bond film sorts by its own title instead of clustering together.
# Add a collection name here (matched case-insensitively) to opt it out of
# grouping - its films then sort purely by their own title, as if they had
# no collection at all.
_UNGROUPED_COLLECTIONS = {
    "the space odyssey series",
    "man of steel collection",
    "prometheus collection",
    "james bond collection",
}


def compute_grouping_sort_key(title: str, collection_name: str | None, year: int | None) -> str:
    """Compound sort key that keeps a franchise's films together, in release
    order, instead of scattered by each sequel's own subtitle.

    Without this, "Captain America: Civil War" (C) sorts before "Captain
    America: The First Avenger" (T) and "...The Winter Soldier" (T) - right,
    alphabetically, but not how anyone actually wants to browse a franchise.

    Standalone films (no TMDB collection, or a collection listed in
    _UNGROUPED_COLLECTIONS) are unaffected: the grouping key falls back to
    compute_sort_title(title), identical to before this function existed.
    """
    ungrouped = not collection_name or collection_name.strip().lower() in _UNGROUPED_COLLECTIONS

    if not ungrouped:
        group_key = compute_sort_title(_COLLECTION_SUFFIX.sub("", collection_name).strip())
        year_key = f"{year:04d}" if year else _UNKNOWN_YEAR_KEY
    else:
        group_key = compute_sort_title(title)
        year_key = _UNKNOWN_YEAR_KEY

    return _KEY_SEPARATOR.join([group_key, year_key, compute_sort_title(title)])
