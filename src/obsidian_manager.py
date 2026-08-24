import os
import yaml
import re
import unicodedata

from dotenv import load_dotenv


# Load configuration values from the .env file.
load_dotenv()

# Path to the folder containing all Obsidian film notes.
OBSIDIAN_FILMS_FOLDER = os.getenv("OBSIDIAN_FILMS_FOLDER")


def get_film_note_path(filename):
    """Return the full path to a film note inside the Obsidian vault."""

    # Make sure the Films folder has been configured.
    if not OBSIDIAN_FILMS_FOLDER:
        raise ValueError(
            "OBSIDIAN_FILMS_FOLDER was not found. "
            "Check the .env file."
        )

    # Combine the Films folder with the requested filename.
    return os.path.join(
        OBSIDIAN_FILMS_FOLDER,
        filename
    )


def read_film_note(filename):
    """Read and return the contents of an existing Obsidian film note."""

    # Build the complete path to the requested film note.
    file_path = get_film_note_path(filename)

    # Check that the film note exists before trying to open it.
    if not os.path.exists(file_path):
        raise FileNotFoundError(
            f"Film note could not be found: {file_path}"
        )

    # Open and read the Markdown file.
    with open(file_path, "r", encoding="utf-8") as file:
        return file.read()

def split_frontmatter(note_content):
    """Separate YAML frontmatter from the Markdown note body."""

    # Obsidian frontmatter should begin with three dashes.
    if not note_content.startswith("---"):
        raise ValueError("The note does not contain YAML frontmatter.")

    # Split the note into:
    # 1. opening marker
    # 2. YAML content
    # 3. remaining Markdown body
    parts = note_content.split("---", 2)

    if len(parts) < 3:
        raise ValueError("The YAML frontmatter is not formatted correctly.")

    yaml_text = parts[1]
    body = parts[2]

    return yaml_text, body


def parse_frontmatter(note_content):
    """Convert the note's YAML frontmatter into a Python dictionary."""

    yaml_text, body = split_frontmatter(note_content)

    # Convert YAML text into a Python dictionary.
    metadata = yaml.safe_load(yaml_text)

    # If the YAML is empty, use an empty dictionary instead of None.
    if metadata is None:
        metadata = {}

    return metadata, body

def preview_metadata_update(
    metadata,
    details,
    external_ids,
    cast,
    directors,
    writers,
    dop,
    producers,
    editors,
    composers,
    poster_filename,
    bbfc_rating,
    imdb_rating,
    rotten_tomatoes_rating,
):
    """Create a preview of internet-managed metadata updates."""

    updated = metadata.copy()

    # Update basic film information.
    updated["title"] = details.get("title")

    release_date = details.get("release_date", "")

    if release_date:
        updated["year"] = int(release_date[:4])

    # Update external IDs.
    updated["ids"] = {
        "tmdb": details.get("id"),
        "imdb": external_ids.get("imdb_id"),
    }

    # Update genres.
    updated["genres"] = [
        genre["name"]
        for genre in details.get("genres", [])
    ]

    # ---------------------------------------------------------
    # CUTS / BBFC
    # ---------------------------------------------------------

    existing_cuts = metadata.get("cuts", [])

    # Work with copies so we do not unexpectedly alter
    # the original metadata while building the preview.
    updated_cuts = []

    for cut in existing_cuts:
        updated_cut = cut.copy()

        # Only fill a BBFC classification when the existing
        # value is blank. Manually entered values are preserved.
        if not updated_cut.get("bbfc") and bbfc_rating:
            updated_cut["bbfc"] = bbfc_rating

        updated_cuts.append(updated_cut)

    # If an older record somehow has no cuts at all,
    # create a basic theatrical cut using TMDB information.
    if not updated_cuts:
        updated_cuts.append(
            {
                "name": "Theatrical Edition",
                "runtime": details.get("runtime"),
                "bbfc": bbfc_rating,
            }
        )

    updated["cuts"] = updated_cuts

    # Preserve manually entered ratings where we do not yet
    # have an automated source.
    existing_ratings = metadata.get("ratings", {})

    updated["ratings"] = {
        # Use the automatic rating when available.
        # Otherwise preserve the current stored value.
        "imdb": (
                imdb_rating
                if imdb_rating is not None
                else existing_ratings.get("imdb")
            ),

        "rotten_tomatoes": (
            rotten_tomatoes_rating
            if rotten_tomatoes_rating is not None
            else existing_ratings.get(
                "rotten_tomatoes"
            )
        ),

        # Letterboxd remains manual for now.
        "letterboxd": existing_ratings.get(
            "letterboxd"
        ),

        "tmdb": round(
            details.get("vote_average", 0),
            1,
        ),
    }

    # Store the first ten cast members.
    updated["cast"] = [
        {
            "actor": person.get("name"),
            "character": person.get("character"),
        }
        for person in cast[:10]
    ]

    # Update selected crew categories.
    updated["crew"] = {
        "directors": directors,
        "writers": writers,
        "dop": dop,
        "producers": producers,
        "editors": editors,
        "composers": composers,

        # Preserve specialist crew categories that the current
        # importer does not manage.
        "production_design": metadata.get(
            "crew", {}
        ).get("production_design", []),

        "grips": metadata.get(
            "crew", {}
        ).get("grips", []),

        "miscellaneous": metadata.get(
            "crew", {}
        ).get("miscellaneous", []),
    }

    # Store the Obsidian-relative poster path.
    updated["poster"] = poster_filename

    return updated

def write_film_note(filename, metadata, body):
    """Write updated metadata back to an Obsidian film note."""

    # Get the complete path to the film note.
    file_path = get_film_note_path(filename)

    # Convert the Python metadata dictionary back into YAML.
    yaml_text = yaml.safe_dump(
        metadata,
        sort_keys=False,
        allow_unicode=True,
    )

    # Generate a clean Markdown body from the updated metadata.
    generated_body = build_film_details(metadata)

    # Get the poster path stored in the metadata.
    poster_path = metadata.get("poster")

    # Build the Obsidian image embed.
    poster_embed = ""

    if poster_path:
        poster_embed = f"\n![[{poster_path}]]\n"

    # If the poster is not already embedded in the note body,
    # add it before the existing body content.
    if poster_embed.strip() not in body:
        body = poster_embed + body

    # Rebuild the complete Obsidian note.
    note_content = (
        "---\n"
        + yaml_text
        + "---\n\n"
        + generated_body
        + "\n"
    )

    # Create a backup before changing the original file.
    backup_path = file_path + ".backup"

    with open(file_path, "r", encoding="utf-8") as original:
        original_content = original.read()

    with open(backup_path, "w", encoding="utf-8") as backup:
        backup.write(original_content)

    # Write the updated version.
    with open(file_path, "w", encoding="utf-8") as file:
        file.write(note_content)

    return file_path

def build_film_details(metadata):
    """Build a readable Markdown film details section from metadata."""

    lines = []

    # Poster
    poster_path = metadata.get("poster")

    if poster_path:
        lines.append(f"![[{poster_path}|300]]")
        lines.append("")

    # ---------------------------------------------------------
    # BASIC FILM DETAILS
    # ---------------------------------------------------------

    lines.append("## Film Details")
    lines.append("")

    title = metadata.get("title", "")
    year = metadata.get("year", "")
    genres = metadata.get("genres", [])
    ratings = metadata.get("ratings", {})
    film_cuts = metadata.get("cuts", [])

    if title:
        lines.append(f"**Title:** {title}")

    if year:
        lines.append(f"**Year:** {year}")

    if genres:
        lines.append(f"**Genres:** {', '.join(genres)}")

    # ---------------------------------------------------------
    # THEATRICAL CUT
    # ---------------------------------------------------------

    # Find the theatrical cut so its runtime and BBFC
    # classification can be shown as the film's main details.
    theatrical_cut = next(
        (
            cut
            for cut in film_cuts
            if cut.get("name") == "Theatrical Edition"
        ),
        None,
    )

    if theatrical_cut:
        runtime = theatrical_cut.get("runtime")
        bbfc = theatrical_cut.get("bbfc")

        if runtime:
            lines.append(f"**Runtime:** {runtime} minutes")

        if bbfc:
            lines.append(f"**BBFC:** {bbfc}")

    # ---------------------------------------------------------
    # RATINGS
    # ---------------------------------------------------------

    imdb_rating = ratings.get("imdb")
    rotten_tomatoes = ratings.get("rotten_tomatoes")
    letterboxd = ratings.get("letterboxd")
    tmdb_rating = ratings.get("tmdb")

    # Only display the Ratings section if at least
    # one rating is available.
    if any(
        rating is not None
        for rating in [
            imdb_rating,
            rotten_tomatoes,
            letterboxd,
            tmdb_rating,
        ]
    ):
        lines.append("")
        lines.append("### Ratings")
        lines.append("")

        if imdb_rating is not None:
            lines.append(f"**IMDb:** {imdb_rating} / 10")

        if rotten_tomatoes is not None:
            lines.append(
                f"**Rotten Tomatoes:** "
                f"{rotten_tomatoes}%"
            )

        if letterboxd is not None:
            lines.append(
                f"**Letterboxd:** "
                f"{letterboxd} / 5"
            )

        if tmdb_rating is not None:
            lines.append(f"**TMDB:** {tmdb_rating} / 10")

    # Cast
    cast = metadata.get("cast", [])

    # Cast
    cast = metadata.get("cast", [])

    if cast:
        lines.append("")
        lines.append("## Cast")
        lines.append("")

        for person in cast:
            actor = person.get("actor", "Unknown")
            character = person.get("character", "Unknown")

            lines.append(f"- **{actor}** as {character}")

    # Crew
    crew = metadata.get("crew", {})

    lines.append("")
    lines.append("## Crew")
    lines.append("")

    if crew.get("directors"):
        lines.append(
            f"**Director(s):** {', '.join(crew['directors'])}"
        )

    if crew.get("writers"):
        lines.append(
            f"**Writer(s):** {', '.join(crew['writers'])}"
        )

    if crew.get("dop"):
        lines.append(
            f"**Director(s) of Photography:** {', '.join(crew['dop'])}"
        )

    if crew.get("producers"):
        lines.append(
            f"**Producer(s):** {', '.join(crew['producers'])}"
        )

    if crew.get("editors"):
        lines.append(
            f"**Editor(s):** {', '.join(crew['editors'])}"
        )

    if crew.get("composers"):
        lines.append(
            f"**Composer(s):** {', '.join(crew['composers'])}"
        )

    # ---------------------------------------------------------
    # COLLECTION
    # ---------------------------------------------------------
    editions = metadata.get("editions", [])
    film_cuts = metadata.get("cuts", [])

    if editions:
        lines.append("")
        lines.append("## Collection")
        lines.append("")

        for edition in editions:
            format_name = edition.get("format", "Unknown format")
            edition_name = edition.get("edition_name", "")

            heading = format_name

            if edition_name:
                heading += f" — {edition_name}"

            lines.append(f"### {heading}")
            lines.append("")

            edition_cuts = edition.get("cuts", [])

            if edition_cuts:
                lines.append(f"**Cut(s):** {', '.join(edition_cuts)}")

                # Look up each cut referenced by this physical
                # edition in the film's main cuts list.
                for cut_name in edition_cuts:

                    matching_cut = next(
                        (
                            cut
                            for cut in film_cuts
                            if cut.get("name") == cut_name
                        ),
                        None,
                    )

                    if matching_cut:

                        runtime = matching_cut.get("runtime")
                        bbfc = matching_cut.get("bbfc")

                        if runtime:
                            lines.append(
                                f"**Runtime:** {runtime} minutes"
                            )

                        if bbfc:
                            lines.append(
                                f"**BBFC:** {bbfc}"
                            )

            if edition.get("packaging"):
                lines.append(f"**Packaging:** " f"{edition['packaging']}")

            if edition.get("aspect_ratio"):
                lines.append(f"**Aspect Ratio:** " f"{edition['aspect_ratio']}")

            sound = edition.get("sound", [])

            if sound:
                lines.append(f"**Sound:** {', '.join(sound)}")

            if edition.get("region"):
                lines.append(f"**Region:** {edition['region']}")

            if edition.get("discs"):
                lines.append(f"**Discs:** {edition['discs']}")

            if edition.get("release_year"):
                lines.append(
                    f"**Edition Release Year:** "
                    f"{edition['release_year']}"
                )

            if edition.get("publisher"):
                lines.append(
                    f"**Publisher:** "
                    f"{edition['publisher']}"
                )

            if edition.get("location"):
                lines.append(
                    f"**Location:** "
                    f"{edition['location']}"
                )

            extras = edition.get("extras", [])

            if extras:
                lines.append(f"**Extras:** {', '.join(extras)}")

            lines.append("")

    lines.append("## Notes")
    lines.append("")

    return "\n".join(lines)

def find_matching_film_note(title, tmdb_id=None, year=None):
    """Find an existing film note using TMDB ID or title and year."""

    if not OBSIDIAN_FILMS_FOLDER:
        raise ValueError(
            "OBSIDIAN_FILMS_FOLDER was not found. "
            "Check the .env file."
        )

    target_title = normalise_title(title)

    for filename in os.listdir(OBSIDIAN_FILMS_FOLDER):

        # Only inspect normal Markdown film notes.
        if not filename.endswith(".md"):
            continue

        file_path = os.path.join(
            OBSIDIAN_FILMS_FOLDER,
            filename,
        )

        try:
            with open(
                file_path,
                "r",
                encoding="utf-8",
            ) as file:
                note_content = file.read()

            metadata, _ = parse_frontmatter(note_content)

        except (ValueError, yaml.YAMLError):
            # Ignore files that do not contain valid film metadata.
            continue

        existing_title = metadata.get("title")
        existing_year = metadata.get("year")

        existing_ids = metadata.get("ids", {})
        existing_tmdb_id = existing_ids.get("tmdb")

        # -----------------------------------------------------
        # PRIMARY MATCH: TMDB ID
        # -----------------------------------------------------

        # If both records contain a TMDB ID, this is the most
        # reliable way to decide whether they represent the
        # same film.
        if tmdb_id is not None and existing_tmdb_id is not None:

            if str(existing_tmdb_id) == str(tmdb_id):
                return filename

            # Different TMDB IDs mean these are definitely
            # different films, even if their titles are identical.
            continue

        # -----------------------------------------------------
        # FALLBACK MATCH: TITLE + YEAR
        # -----------------------------------------------------

        # Older records may not contain a TMDB ID.
        # In that case compare both title and release year.
        if normalise_title(existing_title) == target_title:

            if year is not None and existing_year is not None:

                if int(existing_year) == int(year):
                    return filename

            # If no year information exists at all, fall back
            # to the title alone for backwards compatibility.
            elif year is None and existing_year is None:
                return filename

    return None

    # Normalise the title so punctuation differences do not matter.
    def normalise(value):
        if not value:
            return ""

        import re

        value = value.lower()
        value = re.sub(r"[^a-z0-9]+", " ", value)

        return " ".join(value.split())

    target_title = normalise(title)

    # Check every Markdown file inside the Films folder.
    for filename in os.listdir(OBSIDIAN_FILMS_FOLDER):

        if not filename.endswith(".md"):
            continue

        file_path = os.path.join(
            OBSIDIAN_FILMS_FOLDER,
            filename
        )

        try:
            with open(file_path, "r", encoding="utf-8") as file:
                note_content = file.read()

            metadata, _ = parse_frontmatter(note_content)

            existing_title = metadata.get("title")

            if normalise(existing_title) == target_title:
                return filename

        except (ValueError, yaml.YAMLError):
            # Ignore files that do not contain valid film frontmatter.
            continue

    return None

def create_film_note(filename, metadata):
    """Create a new Obsidian film note using the supplied metadata."""

    file_path = get_film_note_path(filename)

    # Prevent accidental overwriting of an existing note.
    if os.path.exists(file_path):
        raise FileExistsError(
            f"Film note already exists: {file_path}"
        )

    # Convert metadata into YAML.
    yaml_text = yaml.safe_dump(
        metadata,
        sort_keys=False,
        allow_unicode=True,
    )

    # Build the visible Markdown body.
    body = build_film_details(metadata)

    note_content = (
        "---\n"
        + yaml_text
        + "---\n\n"
        + body
        + "\n"
    )

    with open(file_path, "w", encoding="utf-8") as file:
        file.write(note_content)

    return file_path

def make_safe_filename(title):
    """Convert a film title into a Windows-safe Markdown filename."""

    safe_title = title

    # Replace characters that commonly separate parts of a title
    # with a consistently spaced hyphen.
    safe_title = safe_title.replace(":", " - ")

    # Remove/replace the remaining characters that Windows
    # does not allow in filenames.
    invalid_characters = '<>"/\\|?*'

    for character in invalid_characters:
        safe_title = safe_title.replace(character, "-")

    # Remove repeated spaces and unnecessary whitespace.
    safe_title = " ".join(safe_title.split())

    return f"{safe_title}.md"

def migrate_metadata(metadata):
    """Update older film metadata to the current schema."""

    # Ensure cuts exists.
    if "cuts" not in metadata or metadata["cuts"] is None:
        metadata["cuts"] = []

    # Ensure editions exists.
    if "editions" not in metadata or metadata["editions"] is None:
        metadata["editions"] = []

    # Make sure every cut has the expected fields.
    for cut in metadata["cuts"]:
        cut.setdefault("name", None)
        cut.setdefault("runtime", None)
        cut.setdefault("bbfc", None)

    # Make sure every physical edition has the current fields.
    for edition in metadata["editions"]:
        edition.setdefault("format", None)
        edition.setdefault("edition_name", "Standard Edition")
        edition.setdefault("packaging", None)
        edition.setdefault("cuts", [])
        edition.setdefault("aspect_ratio", None)
        edition.setdefault("sound", [])
        edition.setdefault("region", None)
        edition.setdefault("discs", None)
        edition.setdefault("release_year", None)
        edition.setdefault("publisher", None)
        edition.setdefault("location", None)
        edition.setdefault("extras", [])

    # ---------------------------------------------------------
    # ENSURE EDITION CUTS EXIST IN THE MAIN CUTS LIST
    # ---------------------------------------------------------

    # Collect the names of all cuts already defined for the film.
    existing_cut_names = {
        cut.get("name")
        for cut in metadata["cuts"]
        if cut.get("name")
    }

    # Check every physical edition.
    for edition in metadata["editions"]:

        for cut_name in edition.get("cuts", []):

            # If an edition references a cut that does not yet
            # exist in the main cuts list, create it.
            if cut_name not in existing_cut_names:

                metadata["cuts"].append(
                    {
                        "name": cut_name,
                        "runtime": None,
                        "bbfc": None,
                    }
                )

                existing_cut_names.add(cut_name)

    # Ensure ratings has the current structure.
    ratings = metadata.setdefault("ratings", {})

    ratings.setdefault("imdb", None)
    ratings.setdefault("rotten_tomatoes", None)
    ratings.setdefault("letterboxd", None)
    ratings.setdefault("tmdb", None)

    # Ensure external IDs exist.
    ids = metadata.setdefault("ids", {})

    ids.setdefault("tmdb", None)
    ids.setdefault("imdb", None)

    # Ensure cast exists.
    metadata.setdefault("cast", [])

    # Ensure crew exists with all current categories.
    crew = metadata.setdefault("crew", {})

    crew.setdefault("directors", [])
    crew.setdefault("writers", [])
    crew.setdefault("dop", [])
    crew.setdefault("producers", [])
    crew.setdefault("editors", [])
    crew.setdefault("composers", [])
    crew.setdefault("production_design", [])
    crew.setdefault("grips", [])
    crew.setdefault("miscellaneous", [])

    metadata.setdefault("watched", False)
    metadata.setdefault("date_added", None)
    metadata.setdefault("poster", None)
    metadata.setdefault("tags", ["movie"])
    return metadata

def normalise_title(title):
    """Normalise a film title for reliable comparisons."""

    if not title:
        return ""

    # Convert compatible Unicode characters to standard forms.
    # For example: Alien³ -> Alien3
    title = unicodedata.normalize("NFKC", title)

    # Convert to lowercase.
    title = title.lower()

    # Replace punctuation with spaces.
    title = re.sub(r"[^a-z0-9]+", " ", title)

    # Remove repeated whitespace.
    return " ".join(title.split())

def make_unique_film_filename(title, year=None):
    """Create a safe film filename and add the year if needed."""

    # First try the normal title-only filename.
    filename = make_safe_filename(title)

    file_path = os.path.join(
        OBSIDIAN_FILMS_FOLDER,
        filename,
    )

    # If that filename does not already exist, use it.
    if not os.path.exists(file_path):
        return filename

    # If another film already uses the same filename,
    # add the release year to distinguish it.
    if year is not None:
        return make_safe_filename(
            f"{title} ({year})"
        )

    # Fallback if no year is available.
    return filename