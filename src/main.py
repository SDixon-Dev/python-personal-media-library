import yaml
import re
import requests
import unicodedata

from obsidian_manager import (
    create_film_note,
    find_matching_film_note,
    make_safe_filename,
    make_unique_film_filename,
    migrate_metadata,
    normalise_title,
    parse_frontmatter,
    preview_metadata_update,
    read_film_note,
    write_film_note,

)

from tmdb_client import (
    download_poster,
    get_movie_credits,
    get_movie_details,
    get_movie_external_ids,
    get_uk_certification,
    search_movie,
)

from omdb_client import (
    extract_ratings,
    get_omdb_movie,
)

def choose_movie(results):
    """Display search results and allow the user to choose a film."""

    print("\nSearch Results")
    print("------------------------------")

    # Display up to the first 10 results returned by TMDB.
    # Each film is numbered so the user can select one.
    for index, movie in enumerate(results[:10], start=1):

        title = movie.get("title", "Unknown title")
        release_date = movie.get("release_date", "")

        # Extract the year from the release date if one exists.
        year = release_date[:4] if release_date else "Unknown year"

        print(f"{index}. {title} ({year})")

    # Keep asking until the user enters a valid selection.
    while True:
        try:
            choice = int(input("\nSelect a film number: "))

            # Only allow selections that match the displayed results.
            if 1 <= choice <= min(len(results), 10):
                return results[choice - 1]

            print("Please enter a valid film number.")

        except ValueError:
            # This runs if the user enters something that is not a number.
            print("Please enter a number.")

def remove_duplicates(names):
    """Remove duplicate names while preserving their original order."""
    return list(dict.fromkeys(names))

def create_physical_edition(available_cuts):
    """Ask the user for information about a physical film edition."""

    print("\nPhysical Edition")
    print("------------------------------")

    # ---------------------------------------------------------
    # FORMAT
    # ---------------------------------------------------------

    formats = {
        "1": "Blu-ray",
        "2": "DVD",
        "3": "4K UHD Blu-ray",
    }

    print("Select format:")
    print("1. Blu-ray")
    print("2. DVD")
    print("3. 4K UHD Blu-ray")

    while True:
        choice = input("\nChoice: ").strip()

        if choice in formats:
            film_format = formats[choice]
            break

        print("Please select 1, 2 or 3.")

    # ---------------------------------------------------------
    # EDITION NAME
    # ---------------------------------------------------------

    edition_name = input(
        "\nEdition name "
        "(press Enter for Standard Edition): "
    ).strip()

    if not edition_name:
        edition_name = "Standard Edition"

    # ---------------------------------------------------------
    # CUTS
    # ---------------------------------------------------------

    selected_cuts = []

    while True:
        print("\nAvailable cuts:")

        for index, cut in enumerate(available_cuts, start=1):
            runtime = cut.get("runtime")

            if runtime:
                print(
                    f"{index}. {cut['name']} "
                    f"({runtime} minutes)"
                )
            else:
                print(f"{index}. {cut['name']}")

        other_option = len(available_cuts) + 1

        print(f"{other_option}. Add a new cut")

        # Ask the user to select either an existing cut
        # or create a new one.
        while True:
            choice = input(
                "\nSelect a cut included in this edition: "
            ).strip()

            try:
                choice_number = int(choice)

                # Existing cut selected.
                if 1 <= choice_number <= len(available_cuts):
                    cut_name = available_cuts[
                        choice_number - 1
                    ]["name"]

                    if cut_name not in selected_cuts:
                        selected_cuts.append(cut_name)
                    else:
                        print(
                            "That cut has already been added "
                            "to this edition."
                        )

                    break

                # User wants to create a new cut.
                elif choice_number == other_option:

                    cut_name = input(
                        "\nEnter cut name: "
                    ).strip()

                    if not cut_name:
                        print("Cut name cannot be blank.")
                        continue

                    # Ask for the runtime.
                    while True:
                        runtime_input = input(
                            "Runtime in minutes "
                            "(press Enter if unknown): "
                        ).strip()

                        if not runtime_input:
                            runtime = None
                            break

                        try:
                            runtime = int(runtime_input)

                            if runtime > 0:
                                break

                            print(
                                "Runtime must be greater than zero."
                            )

                        except ValueError:
                            print(
                                "Please enter the runtime "
                                "as a number."
                            )

                    # Use the theatrical classification as the default
                    # for newly added cuts.
                    default_bbfc = None

                    if available_cuts:
                        default_bbfc = available_cuts[0].get("bbfc")

                    if default_bbfc:
                        bbfc = input(
                            f"BBFC rating "
                            f"(press Enter for {default_bbfc}): "
                        ).strip()

                        if not bbfc:
                            bbfc = default_bbfc

                    else:
                        bbfc = input(
                            "BBFC rating "
                            "(press Enter if unknown): "
                        ).strip()

                        if not bbfc:
                            bbfc = None

                    # Create the new cut.
                    new_cut = {
                        "name": cut_name,
                        "runtime": runtime,
                        "bbfc": bbfc,
                    }

                    # Add the cut to the film's main cuts list.
                    available_cuts.append(new_cut)

                    # Also associate it with this physical edition.
                    selected_cuts.append(cut_name)

                    print(
                        f"\nAdded new cut: {cut_name}"
                    )

                    break

                else:
                    print("Please select a valid option.")

            except ValueError:
                print("Please enter a number.")

        # -----------------------------------------------------
        # ADD ANOTHER CUT TO THIS DISC/EDITION?
        # -----------------------------------------------------

        while True:
            another_cut = input(
                "\nDoes this edition contain another cut? (y/n): "
            ).strip().lower()

            if another_cut in ["y", "n"]:
                break

            print("Please enter y or n.")

        if another_cut == "n":
            break

    # ---------------------------------------------------------
    # COLLECTION LOCATION
    # ---------------------------------------------------------

    if film_format == "DVD":
        default_location = "DVD Collection"
    else:
        default_location = "Blu-ray Collection"

    location = input(
        f"\nCollection location "
        f"(press Enter for {default_location}): "
    ).strip()

    if not location:
        location = default_location

    # ---------------------------------------------------------
    # BUILD PHYSICAL EDITION
    # ---------------------------------------------------------

    edition = {
        "format": film_format,
        "edition_name": edition_name,
        "packaging": None,
        "cuts": selected_cuts,
        "aspect_ratio": None,
        "sound": [],
        "region": None,
        "discs": None,
        "release_year": None,
        "publisher": None,
        "location": location,
        "extras": [],
    }

    return edition

def edit_existing_collection(metadata):
    """Allow the user to edit cuts and physical editions for an existing film."""

    print("\nEdit Collection Data")
    print("------------------------------")

    cuts = metadata.get("cuts", [])
    editions = metadata.get("editions", [])

    # -------------------------
    # EDIT CUTS
    # -------------------------

    if cuts:
        print("\nCuts:")

        for index, cut in enumerate(cuts, start=1):
            print(
                f"{index}. {cut.get('name')} "
                f"- Runtime: {cut.get('runtime')} "
                f"- BBFC: {cut.get('bbfc')}"
            )

        while True:
            choice = input(
                "\nSelect a cut to edit "
                "(press Enter to skip): "
            ).strip()

            if not choice:
                break

            try:
                cut_index = int(choice) - 1

                if 0 <= cut_index < len(cuts):
                    cut = cuts[cut_index]

                    runtime = input(
                        f"Runtime in minutes "
                        f"(current: {cut.get('runtime')}): "
                    ).strip()

                    if runtime:
                        cut["runtime"] = int(runtime)

                    bbfc = input(
                        f"BBFC rating "
                        f"(current: {cut.get('bbfc')}): "
                    ).strip()

                    if bbfc:
                        cut["bbfc"] = bbfc

                    break

                print("Please select a valid cut.")

            except ValueError:
                print("Please enter a number.")

    # -------------------------
    # EDIT PHYSICAL EDITIONS
    # -------------------------

    if editions:
        print("\nPhysical Editions:")

        for index, edition in enumerate(editions, start=1):
            print(
                f"{index}. "
                f"{edition.get('format')} - "
                f"{edition.get('edition_name')}"
            )

        while True:
            choice = input(
                "\nSelect an edition to edit "
                "(press Enter to skip): "
            ).strip()

            if not choice:
                break

            try:
                edition_index = int(choice) - 1

                if 0 <= edition_index < len(editions):
                    edition = editions[edition_index]

                    packaging = input(
                        f"Packaging "
                        f"(current: {edition.get('packaging')}): "
                    ).strip()

                    if packaging:
                        edition["packaging"] = packaging

                    aspect_ratio = input(
                        f"Aspect ratio "
                        f"(current: {edition.get('aspect_ratio')}): "
                    ).strip()

                    if aspect_ratio:
                        edition["aspect_ratio"] = aspect_ratio

                    sound = input(
                        "Sound formats "
                        "(comma-separated, press Enter to keep current): "
                    ).strip()

                    if sound:
                        edition["sound"] = [
                            item.strip()
                            for item in sound.split(",")
                        ]

                    region = input(
                        f"Region "
                        f"(current: {edition.get('region')}): "
                    ).strip()

                    if region:
                        edition["region"] = region

                    discs = input(
                        f"Number of discs "
                        f"(current: {edition.get('discs')}): "
                    ).strip()

                    if discs:
                        edition["discs"] = int(discs)

                    release_year = input(
                        f"Release year "
                        f"(current: {edition.get('release_year')}): "
                    ).strip()

                    if release_year:
                        edition["release_year"] = int(release_year)

                    publisher = input(
                        f"Publisher "
                        f"(current: {edition.get('publisher')}): "
                    ).strip()

                    if publisher:
                        edition["publisher"] = publisher

                    location = input(
                        f"Location "
                        f"(current: {edition.get('location')}): "
                    ).strip()

                    if location:
                        edition["location"] = location

                    extras = input(
                        "Extras "
                        "(comma-separated, press Enter to keep current): "
                    ).strip()

                    if extras:
                        edition["extras"] = [
                            item.strip()
                            for item in extras.split(",")
                        ]

                    break

                print("Please select a valid edition.")

            except ValueError:
                print("Please enter a number.")

    return metadata

def editions_match(first, second):
    """Return True when two physical editions look like duplicates."""

    return (
        first.get("format") == second.get("format")
        and first.get("edition_name") == second.get("edition_name")
        and first.get("cuts", []) == second.get("cuts", [])
        and first.get("location") == second.get("location")
    )

def manage_physical_editions(metadata):
    """Add, edit or delete physical editions for an existing film."""

    editions = metadata.get("editions", [])
    cuts = metadata.get("cuts", [])

    while True:
        print("\nPhysical Edition Management")
        print("------------------------------")

        if editions:
            for index, edition in enumerate(editions, start=1):
                print(
                    f"{index}. "
                    f"{edition.get('format')} - "
                    f"{edition.get('edition_name')}"
                )
        else:
            print("No physical editions currently stored.")

        print("\n1. Add physical edition")
        print("2. Edit physical edition")
        print("3. Delete physical edition")
        print("4. Finished")

        choice = input("\nChoice: ").strip()

        # -------------------------
        # ADD
        # -------------------------
        if choice == "1":
            new_edition = create_physical_edition(cuts)

            duplicate = next(
                (
                    existing
                    for existing in editions
                    if editions_match(
                        existing,
                        new_edition,
                    )
                ),
                None,
            )

            if duplicate:
                print(
                    "\nA matching edition already exists."
                )

                confirm = input(
                    "Add it anyway? (y/n): "
                ).strip().lower()

                if confirm != "y":
                    continue

            # Check whether an identical physical edition already exists.
            duplicate = next(
                (
                    existing_edition
                    for existing_edition in editions
                    if editions_match(
                        existing_edition,
                        new_edition,
                    )
                ),
                None,
            )

            if duplicate:
                print("\nA matching physical edition already exists.")
                print("------------------------------")
                print(f"Format: {new_edition.get('format')}")
                print(f"Edition: {new_edition.get('edition_name')}")

                # Allow duplicates deliberately because the user may
                # genuinely own two identical physical copies.
                while True:
                    confirmation = input(
                        "\nAdd another copy anyway? (y/n): "
                    ).strip().lower()

                    if confirmation in ["y", "n"]:
                        break

                    print("Please enter y or n.")

                if confirmation == "y":
                    editions.append(new_edition)
                    print("\nPhysical edition added.")

                else:
                    print("\nDuplicate edition was not added.")

            else:
                editions.append(new_edition)
                print("\nPhysical edition added.")

                print("\nEdition added.")

        # -------------------------
        # EDIT
        # -------------------------
        elif choice == "2":

            if not editions:
                print("\nThere are no editions to edit.")
                continue

            try:
                edition_number = int(
                    input("\nSelect edition number: ")
                )

                if not (
                    1 <= edition_number <= len(editions)
                ):
                    print("Invalid edition number.")
                    continue

            except ValueError:
                print("Please enter a number.")
                continue

            edition = editions[edition_number - 1]

            print(
                "\nPress Enter to keep the current value."
            )

            edition_name = input(
                f"Edition name "
                f"(current: {edition.get('edition_name')}): "
            ).strip()

            if edition_name:
                edition["edition_name"] = edition_name

            packaging = input(
                f"Packaging "
                f"(current: {edition.get('packaging')}): "
            ).strip()

            if packaging:
                edition["packaging"] = packaging

            aspect_ratio = input(
                f"Aspect ratio "
                f"(current: {edition.get('aspect_ratio')}): "
            ).strip()

            if aspect_ratio:
                edition["aspect_ratio"] = aspect_ratio

            sound = input(
                "Sound formats "
                "(comma-separated, Enter to keep current): "
            ).strip()

            if sound:
                edition["sound"] = [
                    value.strip()
                    for value in sound.split(",")
                ]

            region = input(
                f"Region "
                f"(current: {edition.get('region')}): "
            ).strip()

            if region:
                edition["region"] = region

            discs = input(
                f"Discs "
                f"(current: {edition.get('discs')}): "
            ).strip()

            if discs:
                try:
                    edition["discs"] = int(discs)
                except ValueError:
                    print(
                        "Invalid disc count. "
                        "Existing value kept."
                    )

            release_year = input(
                f"Release year "
                f"(current: {edition.get('release_year')}): "
            ).strip()

            if release_year:
                try:
                    edition["release_year"] = int(
                        release_year
                    )
                except ValueError:
                    print(
                        "Invalid year. Existing value kept."
                    )

            publisher = input(
                f"Publisher "
                f"(current: {edition.get('publisher')}): "
            ).strip()

            if publisher:
                edition["publisher"] = publisher

            location = input(
                f"Location "
                f"(current: {edition.get('location')}): "
            ).strip()

            if location:
                edition["location"] = location

            extras = input(
                "Extras "
                "(comma-separated, Enter to keep current): "
            ).strip()

            if extras:
                edition["extras"] = [
                    value.strip()
                    for value in extras.split(",")
                ]

            print("\nEdition updated.")

        # -------------------------
        # DELETE
        # -------------------------
        elif choice == "3":

            if not editions:
                print("\nThere are no editions to delete.")
                continue

            try:
                edition_number = int(
                    input("\nSelect edition number to delete: ")
                )

                if not (
                    1 <= edition_number <= len(editions)
                ):
                    print("Invalid edition number.")
                    continue

            except ValueError:
                print("Please enter a number.")
                continue

            edition = editions[edition_number - 1]

            print(
                f"\nDelete "
                f"{edition.get('format')} - "
                f"{edition.get('edition_name')}?"
            )

            confirm = input(
                "Confirm deletion (y/n): "
            ).strip().lower()

            if confirm == "y":
                deleted = editions.pop(
                    edition_number - 1
                )

                print(
                    f"\nDeleted: "
                    f"{deleted.get('format')} - "
                    f"{deleted.get('edition_name')}"
                )

            else:
                print("\nDeletion cancelled.")

        elif choice == "4":
            break

        else:
            print("Please select 1, 2, 3 or 4.")

    metadata["editions"] = editions

    return metadata

def run_movie_search():
    """Run one complete movie search/edit from the APIs and Databases."""

    # Ask the user which film they want to search for.
    title = input("Enter a film title: ")

    # Search TMDB using the supplied title.
    results = search_movie(title)

    # Stop if TMDB did not return any matching films.
    if not results:
        print("No films found.")
        return

    # Allow the user to choose the correct film
    # rather than automatically using the first result.
    movie = choose_movie(results)

    # Extract the unique TMDB movie ID from the selected result.
    movie_id = movie["id"]

    # Retrieve more detailed information about the selected film.
    details = get_movie_details(movie_id)

    # Retrieve the UK BBFC classification.
    bbfc_rating = get_uk_certification(movie_id)

    # Retrieve the film's external IDs, such as its IMDb ID.
    external_ids = get_movie_external_ids(movie_id)

    # Retrieve cast and crew information from TMDB.
    credits = get_movie_credits(movie_id)

    print("\nFilm Found")
    print("------------------------------")

    print(f"Title: {details['title']}")

    release_date = details.get("release_date", "")

    if release_date:
        print(f"Year: {release_date[:4]}")

    print(f"TMDB ID: {details['id']}")

    # Retrieve the IMDb ID from TMDB's external IDs response.
    imdb_id = external_ids.get("imdb_id")

    # ---------------------------------------------------------
    # EXTERNAL RATINGS
    # ---------------------------------------------------------

    imdb_rating = None
    rotten_tomatoes_rating = None

    if imdb_id:
        try:
            omdb_data = get_omdb_movie(imdb_id)
            external_ratings = extract_ratings(omdb_data)

            imdb_rating = external_ratings["imdb"]

            rotten_tomatoes_rating = external_ratings["rotten_tomatoes"]

        except (requests.RequestException, ValueError) as error:
            print(
                f"Could not retrieve OMDb ratings: {error}"
            )

    # TMDB vote_average is the site's user rating out of 10.
    tmdb_rating = details.get("vote_average")

    print(f"Runtime: {details.get('runtime')} minutes")

    print(f"BBFC Rating: {bbfc_rating or 'Not found'}")

    print(f"IMDb ID: {imdb_id}")

    print(
        f"IMDb Rating: "
        f"{imdb_rating if imdb_rating is not None else 'Not found'}"
    )

    print(
        f"Rotten Tomatoes: "
        f"{str(rotten_tomatoes_rating) + '%' if rotten_tomatoes_rating is not None else 'Not found'}"
    )

    print(f"TMDB Rating: {tmdb_rating:.1f}/10")

    # Extract genre names from the genre dictionaries.
    genres = [
        genre["name"]
        for genre in details.get("genres", [])
    ]

    print(f"Genres: {', '.join(genres)}")

    # Retrieve the relative TMDB poster path.
    poster_path = details.get("poster_path")

    print(f"Poster path: {poster_path}")

    # Download the poster if TMDB provides one.
    if poster_path:
        downloaded_poster = download_poster(poster_path, movie_id)

        print(f"Downloaded poster: {downloaded_poster}")

    else:
        print("No poster available.")


    print("\nCast")
    print("------------------------------")

    # TMDB returns cast members in billing order.
    # For now, display the first 10 actors.
    cast = credits.get("cast", [])

    for person in cast[:10]:
        actor_name = person.get("name", "Unknown")
        character = person.get("character", "Unknown")

        print(f"{actor_name} as {character}")

    # Retrieve the full crew list from TMDB.
    crew = credits.get("crew", [])

    # Create separate lists for the crew roles
    # that we want to store in the media library.
    directors = []
    writers = []
    dop = []
    producers = []
    editors = []
    composers = []

    # Loop through every crew member returned by TMDB.
    for person in crew:
        name = person.get("name")
        job = person.get("job")

        # Add directors to the directors list.
        if job == "Director":
            directors.append(name)

        # TMDB can describe writing credits using several job names.
        elif job in ["Writer", "Screenplay", "Story"]:
            writers.append(name)

        # Add the principal cinematographer.
        elif job == "Director of Photography":
            dop.append(name)

        # Include common producer roles.
        elif job in ["Producer", "Executive Producer"]:
            producers.append(name)

        # Add film editors.
        elif job == "Editor":
            editors.append(name)

        # Add the main film composer.
        elif job == "Original Music Composer":
            composers.append(name)

    print("\nCrew")
    print("------------------------------")

    # Remove duplicate names that may appear because a person
    # can have multiple credits on the same film.
    directors = remove_duplicates(directors)
    writers = remove_duplicates(writers)
    dop = remove_duplicates(dop)
    producers = remove_duplicates(producers)
    editors = remove_duplicates(editors)
    composers = remove_duplicates(composers)

    print(f"Director(s): {', '.join(directors)}")
    print(f"Writer(s): {', '.join(writers)}")
    print(f"Director(s) of Photography: {', '.join(dop)}")
    print(f"Producer(s): {', '.join(producers)}")
    print(f"Editor(s): {', '.join(editors)}")
    print(f"Composer(s): {', '.join(composers)}")


    print("\nObsidian Update Preview")
    print("------------------------------")

    # Extract the release year for more reliable film matching.
    release_date = details.get("release_date", "")

    film_year = (
        int(release_date[:4])
        if release_date
        else None
    )

    # Look for an existing Obsidian record.
    # TMDB ID is used as the primary identifier,
    # with title + year as a fallback.
    film_filename = find_matching_film_note(
        title=details.get("title"),
        tmdb_id=details.get("id"),
        year=film_year,
    )

    # ---------------------------------------------------------
    # NEW FILM
    # ---------------------------------------------------------
    if not film_filename:
        print(
            f"No existing Obsidian note found for "
            f"{details.get('title')}."
        )

        while True:
            confirmation = input(
                "\nCreate a new film note? (y/n): "
            ).strip().lower()

            if confirmation == "y":
                break

            elif confirmation == "n":
                print("\nCreation cancelled.")
                return

            else:
                print("Please enter y or n.")

        # Build the new film's filename.
        film_filename = make_unique_film_filename(
            title=details.get("title"),
            year=film_year,
        )

        # Build metadata using information retrieved from TMDB.
        new_metadata = {
            "title": details.get("title"),

            "year": (
                int(details.get("release_date")[:4])
                if details.get("release_date")
                else None
            ),

            "ids": {
                "tmdb": details.get("id"),
                "imdb": external_ids.get("imdb_id"),
            },

            "genres": [
                genre["name"]
                for genre in details.get("genres", [])
            ],

            "ratings": {
                "imdb": imdb_rating,
                "rotten_tomatoes": rotten_tomatoes_rating,
                "letterboxd": None,
                "tmdb": round(
                    details.get("vote_average", 0),
                    1,
                ),
            },

            "cuts": [
                {
                    "name": "Theatrical Edition",
                    "runtime": details.get("runtime"),
                    "bbfc": bbfc_rating,
                }
            ],

            # Physical collection information remains blank
            # because TMDB cannot know which copy the user owns.
            "editions": [],

            "watched": False,
            "date_added": None,

            "cast": [
                {
                    "actor": person.get("name"),
                    "character": person.get("character"),
                }
                for person in cast[:10]
            ],

            "crew": {
                "directors": directors,
                "writers": writers,
                "dop": dop,
                "producers": producers,
                "editors": editors,
                "composers": composers,
                "production_design": [],
                "grips": [],
                "miscellaneous": [],
            },

            "poster": f"Assets & Posters/{movie_id}.jpg",

            "tags": [
                "movie"
            ],
        }

        # ---------------------------------------------------------
        # PHYSICAL COLLECTION
        # ---------------------------------------------------------

        # Ask whether this film is part of the physical collection.
        while True:
            owns_physical_copy = input(
                "\nDo you own a physical copy of this film? (y/n): "
            ).strip().lower()

            if owns_physical_copy in ["y", "n"]:
                break

            print("Please enter y or n.")

        if owns_physical_copy == "y":

            # Allow multiple physical copies of the same film.
            while True:

                edition = create_physical_edition(
                    new_metadata["cuts"]
                )

                duplicate = next(
                    (
                        existing
                        for existing in new_metadata["editions"]
                        if editions_match(existing, edition)
                    ),
                    None,
                )

                if duplicate:
                    print("\nA matching physical edition already exists:")
                    print(
                        f"{edition.get('format')} - "
                        f"{edition.get('edition_name')}"
                    )

                    while True:
                        choice = input(
                            "\nAdd it anyway? (y/n): "
                        ).strip().lower()

                        if choice in ["y", "n"]:
                            break

                        print("Please enter y or n.")

                    if choice == "y":
                        new_metadata["editions"].append(edition)

                else:
                    new_metadata["editions"].append(edition)


                while True:
                    another = input(
                        "\nAdd another physical edition? (y/n): "
                    ).strip().lower()

                    if another in ["y", "n"]:
                        break

                    print("Please enter y or n.")

                if another == "n":
                    break

        # Now create the Obsidian note using all of the
        # metadata collected above.
        created_path = create_film_note(
            film_filename,
            new_metadata,
        )

        print("\nFilm note created successfully.")
        print("------------------------------")
        print(f"Created note: {created_path}")
        print(
            "You can now add your DVD/Blu-ray "
            "edition information in Obsidian."
        )

        # Stop because this was a new film.
        return

    # ---------------------------------------------------------
    # EXISTING FILM
    # ---------------------------------------------------------

    print(f"Existing note found: {film_filename}")

    # Read the matching film note.
    note = read_film_note(film_filename)

    # Parse the current Obsidian note into metadata and Markdown body.
    metadata, body = parse_frontmatter(note)

    # Upgrade older records to the current schema.
    metadata = migrate_metadata(metadata)

    # Make sure the selected TMDB film matches the existing
    # Obsidian note before preparing an update.
    existing_title = metadata.get("title")
    selected_title = details.get("title")

    while True:
        edit_choice = input(
            "\nEdit collection-specific data before saving? (y/n): "
        ).strip().lower()

        if edit_choice in ["y", "n"]:
            break

        print("Please enter y or n.")

    if edit_choice == "y":
        metadata = edit_existing_collection(metadata)

    while True:
        manage_editions = input(
            "\nManage physical editions? (y/n): "
        ).strip().lower()

        if manage_editions in ["y", "n"]:
            break

        print("Please enter y or n.")

    if manage_editions == "y":
        metadata = manage_physical_editions(metadata)

    if normalise_title(existing_title) != normalise_title(selected_title):
        print("\nUpdate cancelled.")
        print("------------------------------")
        print(f"Obsidian note: {existing_title}")
        print(f"Selected TMDB film: {selected_title}")
        print("The selected film does not match the Obsidian note.")
        return

    # Build the poster path as Obsidian should store it.
    poster_filename = f"Assets & Posters/{movie_id}.jpg"

    # Create a preview without modifying the file.
    updated_metadata = preview_metadata_update(
        metadata=metadata,
        details=details,
        external_ids=external_ids,
        cast=cast,
        directors=directors,
        writers=writers,
        dop=dop,
        producers=producers,
        editors=editors,
        composers=composers,
        poster_filename=poster_filename,
        bbfc_rating=bbfc_rating,
        imdb_rating=imdb_rating,
        rotten_tomatoes_rating=rotten_tomatoes_rating,
    )

    # Display the proposed YAML so we can inspect it safely.
    print(
        yaml.safe_dump(
            updated_metadata,
            sort_keys=False,
            allow_unicode=True,
        )
    )

    # Ask for confirmation before modifying the Obsidian note.
    while True:
        confirmation = input(
            "\nSave this update to the Obsidian note? (y/n): "
        ).strip().lower()

        if confirmation == "y":
            saved_path = write_film_note(
                film_filename,
                updated_metadata,
                body,
            )

            print("\nUpdate successful.")
            print("------------------------------")
            print(f"Updated note: {saved_path}")
            print("A backup of the original note was also created.")
            break

        elif confirmation == "n":
            print("\nUpdate cancelled. No changes were made.")
            break

        else:
            print("Please enter y or n.")

def main():
    """Run the Personal Media Library Manager."""

    print("\nPersonal Media Library Manager")
    print("------------------------------")

    while True:
        # Run one complete film search/import/update.
        run_movie_search()

        # Ask whether the user wants to search again.
        while True:
            another = input(
                "\nSearch for another film? (y/n): "
            ).strip().lower()

            if another in ["y", "n"]:
                break

            print("Please enter y or n.")

        # Exit the program if the user is finished.
        if another == "n":
            print("\nProgram closed.")
            break

if __name__ == "__main__":
    main()