# ==============================================================
# TESTS — edition_scan.parse_packaging_text()
# ==============================================================

"""Tests for services/edition_scan.py's parse_packaging_text() - hand-written
strings standing in for real OCR output, one test per extracted field, plus
regression tests at the bottom for specific bugs found while testing against
real photographed disc covers (see each test's comment for what it guards against)."""

from backend.services.edition_scan import parse_packaging_text


def test_format_detection():
    assert parse_packaging_text("4K ULTRA HD + BLU-RAY").format == "4K UHD Blu-ray"
    assert parse_packaging_text("BLU-RAY™").format == "Blu-ray"
    assert parse_packaging_text("DVD VIDEO").format == "DVD"
    assert parse_packaging_text("no format printed here").format is None


def test_edition_name_keyword_match():
    result = parse_packaging_text("LIMITED STEELBOOK EDITION")
    assert result.edition_name == "Steelbook"
    assert parse_packaging_text("Plain old case").edition_name is None


def test_aspect_ratio_prefers_labelled_match():
    result = parse_packaging_text("Picture: 1.33:1\nAspect Ratio: 2.39:1")
    assert result.aspect_ratio == "2.39:1"


def test_aspect_ratio_tolerates_colon_misread_as_period():
    # Tesseract commonly misreads the ratio's colon as a period in small
    # print, e.g. "2.35.1" instead of "2.35:1".
    result = parse_packaging_text("Aspect Ratio\n2.35.1\nANAMORPHIC WIDESCREEN")
    assert result.aspect_ratio == "2.35:1"


def test_sound_avoids_double_counting_substring_keywords():
    result = parse_packaging_text("Audio: English DTS-HD MA 5.1 | Dolby Atmos")
    assert "DTS-HD MA" in result.sound
    assert "Dolby Atmos" in result.sound
    assert "DTS" not in result.sound  # shouldn't spuriously double-match inside "DTS-HD MA"
    assert "5.1" in result.sound


def test_sound_ignores_unrelated_decimal_numbers():
    # A rating score or similar decimal elsewhere on the cover must not be
    # mistaken for a channel configuration - only real ones (e.g. 5.1, 7.1)
    # should be picked up.
    result = parse_packaging_text("IMDb rating: 8.7\nUser score 9.9\nDolby Digital 5.1")
    assert result.sound == ["Dolby Digital", "5.1"]
    assert "8.7" not in result.sound
    assert "9.9" not in result.sound


def test_region_detection():
    assert parse_packaging_text("REGION B").region == "Region B"
    assert parse_packaging_text("Region Free").region == "Region Free"
    assert parse_packaging_text("no region text").region is None


def test_discs_count():
    assert parse_packaging_text("2 DISC SET").discs == 2
    assert parse_packaging_text("Discs: 3").discs == 3
    assert parse_packaging_text("no disc count here").discs is None


def test_extras_block_extraction():
    text = "SPECIAL FEATURES\n- Commentary\n- Deleted Scenes\n\nOTHER SECTION"
    result = parse_packaging_text(text)
    assert result.extras == ["Commentary", "Deleted Scenes"]


def test_extras_recognizes_disc_set_includes_heading():
    # Some front covers list extras under "2-Disc Set Includes:" instead of
    # a "Special Features" heading.
    text = "2-Disc Set Includes:\nExclusive Deleted Scenes\nGeorge Lucas Commentary\n\nOTHER SECTION"
    result = parse_packaging_text(text)
    assert result.extras == ["Exclusive Deleted Scenes", "George Lucas Commentary"]


def test_publisher_recognizes_spelled_out_twentieth_century():
    assert parse_packaging_text("Distributed by Twentieth Century Fox").publisher == "Twentieth Century"


def test_extras_tolerates_single_blank_line_between_bullets():
    # Tesseract sometimes inserts a stray blank line between OCR'd bullet
    # items - one shouldn't end the block early, only two in a row should.
    text = "SPECIAL FEATURES\n- Commentary\n\n- Deleted Scenes\n\n\nOTHER SECTION"
    result = parse_packaging_text(text)
    assert result.extras == ["Commentary", "Deleted Scenes"]


def test_cuts_ignore_theatrical_as_marketing_copy():
    # "Theatrical trailer"/"Theatrical posters" are bonus-feature bullet
    # points, not a named cut of the film - bare "Theatrical" alone (unlike
    # "Theatrical Cut"/"Theatrical Edition") must not be treated as a cut.
    text = "Theatrical teaser and launch trailer and 15 TV spots\nTheatrical posters and print campaign"
    result = parse_packaging_text(text)
    assert result.cuts == []


def test_cut_with_runtime_and_bbfc():
    text = "THEATRICAL CUT\nRunning Time: 131 min\nCertificate: 15"
    result = parse_packaging_text(text)
    assert len(result.cuts) == 1
    assert result.cuts[0].name == "Theatrical Cut"
    assert result.cuts[0].runtime == 131
    assert result.cuts[0].bbfc == "15"


def test_empty_and_garbage_input_returns_all_null():
    for text in ("", "   ", "asdkjhaskjdh 293840"):
        result = parse_packaging_text(text)
        assert result.format is None
        assert result.edition_name is None
        assert result.sound == []
        assert result.extras == []
        assert result.cuts == []
