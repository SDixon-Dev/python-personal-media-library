# ==============================================================
# EDITION SCAN — local OCR + parsing of disc-case packaging photos
# ==============================================================

"""Best-effort extraction of physical-edition details from photos of a disc
case, via local OCR (Tesseract) + keyword/regex parsing - no cloud API.

This only prefills the edition form; the user reviews and edits before
saving, so a field coming back null/empty (unlabeled or stylised packaging
text Tesseract can't read reliably) is an expected outcome, not a bug.

Two independent stages, chained together by routers/scan.py:
  1. run_ocr()             - photo (bytes) -> raw text, via Tesseract
  2. parse_packaging_text() - raw text -> structured EditionScanOut fields,
                              using nothing but string/regex matching
Splitting them like this means parse_packaging_text() can be unit-tested
with plain hand-written strings (see test_edition_scan.py) without needing
a real image or Tesseract installed.
"""

import io
import re

import pytesseract
from PIL import Image, ImageOps

from backend.config import settings
from backend.schemas import EditionScanOut, PreviewCut

if settings.tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd


def run_ocr(image_bytes: bytes) -> str:
    """OCRs one disc-case photo. Returns "" on any read failure other than a
    missing Tesseract binary, which the caller surfaces explicitly instead."""
    image = Image.open(io.BytesIO(image_bytes))
    image = ImageOps.exif_transpose(image) or image  # undo phone-camera EXIF rotation
    image = image.convert("L")
    image = ImageOps.autocontrast(image)

    # Upscale small photos - Tesseract struggles with the small printed spec
    # text on a case back when the source image is low-resolution.
    if min(image.size) < 1000:
        scale = 1000 / min(image.size)
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.LANCZOS)

    try:
        # PSM 6 ("assume a single uniform block of text") reads a disc
        # case's dense back-cover info table far more reliably than the
        # default fully-automatic layout analysis, which tends to skip that
        # table entirely on a busy cover mixing photos, graphics and prose.
        return pytesseract.image_to_string(image, config="--psm 6")
    except pytesseract.TesseractNotFoundError:
        raise
    except Exception:
        return ""


# --------------------------------------------------------------
# Keyword/pattern tables the extractor functions below search for
# --------------------------------------------------------------
# Each list is "the exact words we expect to see printed on packaging" for
# one field. Adding support for a new value (e.g. a new sound format) is
# usually just adding a line to the relevant list here.

_EDITION_NAME_KEYWORDS = [
    "Criterion Collection",
    "Steelbook",
    "Collector's Edition",
    "Special Edition",
    "Limited Edition",
    "Anniversary Edition",
]

_PACKAGING_KEYWORDS = ["Steelbook", "Digipak", "Slipcover", "Amaray", "Keepcase"]

# Longest/most-specific first, so e.g. "DTS-HD MA" is claimed before bare "DTS".
_SOUND_KEYWORDS = [
    "Dolby Atmos",
    "Dolby TrueHD",
    "DTS-HD Master Audio",
    "DTS-HD MA",
    "DTS-X",
    "DTS",
    "Dolby Digital Plus",
    "Dolby Digital",
    "LPCM",
    "PCM",
]

# A whitelist of real channel configurations, not a loose \d\.\d pattern -
# the loose version matched unrelated decimals on the cover (a rating score,
# a price) and reported them as sound formats, e.g. "8.7", "9.9".
_CHANNEL_PATTERN = re.compile(
    r"\b(1\.0|2\.0|2\.1|3\.1|4\.1|5\.0|5\.1|6\.1|7\.1|9\.1|5\.1\.2|5\.1\.4|7\.1\.2|7\.1\.4|9\.1\.4)\b"
)

_KNOWN_PUBLISHERS = [
    "Criterion",
    "Arrow Video",
    "Second Sight",
    "Eureka",
    "Masters of Cinema",
    "101 Films",
    "StudioCanal",
    "Warner Bros",
    "Universal",
    "Sony Pictures",
    "20th Century",
    "Twentieth Century",
    "Walt Disney",
    "Disney",
    "Paramount",
    "Lionsgate",
    "Shout Factory",
    "Scream Factory",
    "Vinegar Syndrome",
    "Indicator",
    "Powerhouse",
    "BFI",
]

# Each inner list is one cut concept, longest/most-specific variant first -
# the first one that matches is used as the cut's name. Bare "Theatrical"/
# "Extended" are deliberately excluded (unlike the other groups) since they
# false-positive on marketing copy like "Theatrical trailer" or "Theatrical
# posters" that has nothing to do with a named cut of the film.
_CUT_NAME_GROUPS = [
    ["Theatrical Cut", "Theatrical Edition", "Theatrical Version"],
    ["Extended Edition", "Extended Cut", "Extended Version"],
    ["Director's Cut"],
    ["Unrated"],
    ["Ultimate Edition"],
]

_BBFC_TOKENS = {"U", "PG", "12A", "12", "15", "18", "R18"}


# --------------------------------------------------------------
# One small extractor function per EditionScanOut field
# --------------------------------------------------------------
# Each takes the full OCR'd text and returns just that one field (or None/[]
# if it couldn't find a confident match). parse_packaging_text() at the
# bottom of this file calls all of them and assembles the result.


def _extract_format(text: str) -> str | None:
    upper = text.upper()
    if re.search(r"4K\s*(ULTRA\s*HD|UHD)", upper):
        return "4K UHD Blu-ray"
    if re.search(r"BLU[\s-]?RAY", upper):
        return "Blu-ray"
    if re.search(r"\bDVD\b", upper):
        return "DVD"
    return None


def _first_keyword_match(keywords: list[str], text: str) -> str | None:
    for keyword in keywords:
        if re.search(re.escape(keyword), text, re.IGNORECASE):
            return keyword
    return None


_ASPECT_RATIO_PATTERNS = [
    r"([0-9]\.[0-9]{1,2})[:.](1)\b",
    r"\b(16)[:.](9)\b",
    r"\b(4)[:.](3)\b",
]


def _find_aspect_ratio(scope: str) -> str | None:
    for pattern in _ASPECT_RATIO_PATTERNS:
        match = re.search(pattern, scope, re.IGNORECASE)
        if match:
            return f"{match.group(1)}:{match.group(2)}"
    return None


def _extract_aspect_ratio(text: str) -> str | None:
    # Tesseract frequently misreads the ratio's colon as a period in small
    # print (e.g. "2.35.1" instead of "2.35:1") - accept either separator
    # and normalise the result back to a colon.
    labelled = re.search(r"Aspect\s*Ratio[:\s]*(.{0,20})", text, re.IGNORECASE)
    if labelled:
        near_label = _find_aspect_ratio(labelled.group(1))
        if near_label:
            return near_label

    return _find_aspect_ratio(text)


def _extract_sound(text: str) -> list[str]:
    found: list[str] = []
    remaining = text

    for keyword in _SOUND_KEYWORDS:
        if re.search(re.escape(keyword), remaining, re.IGNORECASE):
            found.append(keyword)
            # Strip it out so a shorter keyword contained within it (e.g.
            # "DTS" inside "DTS-HD MA") isn't also matched as a separate hit.
            remaining = re.sub(re.escape(keyword), "", remaining, flags=re.IGNORECASE)

    for channel in _CHANNEL_PATTERN.findall(text):
        if channel not in found:
            found.append(channel)

    if re.search(r"\bStereo\b", text, re.IGNORECASE):
        found.append("Stereo")
    if re.search(r"\bMono\b", text, re.IGNORECASE):
        found.append("Mono")

    return found


def _extract_region(text: str) -> str | None:
    if re.search(r"\bregion\s*free\b", text, re.IGNORECASE) or re.search(r"\ball\s*regions?\b", text, re.IGNORECASE):
        return "Region Free"

    match = re.search(r"\bregion\s*([A-C]|[1-6])\b", text, re.IGNORECASE)
    return f"Region {match.group(1).upper()}" if match else None


def _extract_discs(text: str) -> int | None:
    match = re.search(r"\b([0-9]+)\s*[- ]?disc", text, re.IGNORECASE)
    if match:
        return int(match.group(1))

    match = re.search(r"\bdiscs?\s*[:\-]?\s*([0-9]+)\b", text, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _extract_release_year(text: str) -> int | None:
    # Weakest-signal field: can't distinguish the film's own release year
    # from the edition's - the last year printed is a best-effort guess.
    years = re.findall(r"\b(19[0-9]{2}|20[0-9]{2})\b", text)
    return int(years[-1]) if years else None


def _extract_extras(text: str) -> list[str]:
    # Some covers (often the front, on multi-disc sets) list extras under a
    # "2-Disc Set Includes:"-style heading instead of "Special Features".
    heading = re.compile(
        r"^(special features|bonus features|extras|[0-9]+[\s-]*disc\s*set\s*includes)\s*:?\s*$",
        re.IGNORECASE,
    )
    extras: list[str] = []
    collecting = False
    blank_streak = 0

    for line in text.splitlines():
        stripped = line.strip()

        if not collecting:
            if heading.match(stripped):
                collecting = True
            continue

        if not stripped:
            # Tesseract often inserts a spurious blank line between bullet
            # items - tolerate one, but two in a row means the block ended.
            blank_streak += 1
            if blank_streak >= 2:
                break
            continue
        blank_streak = 0

        if stripped.isupper() and len(stripped) > 3:
            break  # hit the next all-caps section heading

        item = re.sub(r"^[•\-*]\s*", "", stripped)
        if item:
            extras.append(item)

    return extras


def _extract_cuts(text: str) -> list[PreviewCut]:
    cuts: list[PreviewCut] = []

    for group in _CUT_NAME_GROUPS:
        match = None
        name = None
        for keyword in group:
            match = re.search(re.escape(keyword), text, re.IGNORECASE)
            if match:
                name = keyword
                break
        if not match:
            continue

        window = text[max(0, match.start() - 60) : min(len(text), match.end() + 60)]

        runtime_match = re.search(r"\b([0-9]{2,3})\s*(?:min|minutes)\b", window, re.IGNORECASE)
        runtime = int(runtime_match.group(1)) if runtime_match else None

        bbfc = None
        bbfc_match = re.search(r"(?:certificate|rated)\s*[:\-]?\s*([A-Za-z0-9]{1,3})", window, re.IGNORECASE)
        if bbfc_match and bbfc_match.group(1).upper() in _BBFC_TOKENS:
            bbfc = bbfc_match.group(1).upper()

        cuts.append(PreviewCut(name=name, runtime=runtime, bbfc=bbfc))

    return cuts


def parse_packaging_text(text: str) -> EditionScanOut:
    """Pure text-in/struct-out parser - no Tesseract/Pillow dependency, so
    it's directly unit-testable against synthetic OCR-like text."""
    if not text or not text.strip():
        return EditionScanOut()

    return EditionScanOut(
        format=_extract_format(text),
        edition_name=_first_keyword_match(_EDITION_NAME_KEYWORDS, text),
        packaging=_first_keyword_match(_PACKAGING_KEYWORDS, text),
        aspect_ratio=_extract_aspect_ratio(text),
        region=_extract_region(text),
        discs=_extract_discs(text),
        release_year=_extract_release_year(text),
        publisher=_first_keyword_match(_KNOWN_PUBLISHERS, text),
        sound=_extract_sound(text),
        extras=_extract_extras(text),
        cuts=_extract_cuts(text),
    )
