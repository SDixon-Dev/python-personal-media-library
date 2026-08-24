import os

import requests
from dotenv import load_dotenv

# Load environment variables stored in the .env file.
# Separates the TMDB token from the source code.
load_dotenv()

# Retrieve the TMDB API Read Access Token from the environment.
TMDB_BEARER_TOKEN = os.getenv("TMDB_BEARER_TOKEN")

# Base address used for all TMDB API requests.
BASE_URL = "https://api.themoviedb.org/3"

# HTTP headers sent with each request to TMDB.
# The bearer token authenticates the application with the API.
HEADERS = {
    "accept": "application/json",
    "Authorization": f"Bearer {TMDB_BEARER_TOKEN}"
}

def search_movie(title):
    """Search TMDB for a movie title."""

    # TMDB endpoint used to search for movies.
    url = f"{BASE_URL}/search/movie"

    # Query parameters are added to the request URL.
    params = {"query": title}

    # Send a GET request to TMDB.
    # A timeout prevents the program waiting indefinitely
    # if TMDB cannot be reached.
    response = requests.get(
        url,
        headers=HEADERS,
        params=params,
        timeout=10
    )

    # Raise an exception if TMDB returns an HTTP error,
    # such as 401 Unauthorized or 404 Not Found.
    response.raise_for_status()

    # Convert the JSON response from TMDB into a Python dictionary.
    data = response.json()

   # Return only the list of matching movie results.
    return data["results"]

def get_movie_details(movie_id):
    """Get detailed info about one TMDB movie"""

    # Build the URL using the unique TMDB movie ID.
    url =f"{BASE_URL}/movie/{movie_id}"

    # Request the detailed movie information from TMDB.
    response = requests.get(
        url,
        headers=HEADERS,
        timeout=10
    )

    # Stop the program and report the error if the request failed.
    response.raise_for_status()

    # Convert and return the JSON response as a Python dictionary.
    return response.json()

def get_movie_external_ids(movie_id):
    """Retrieve external IDs for a specific TMDB movie."""

    # TMDB endpoint containing IDs for other services,
    # including the IMDb ID.
    url = f"{BASE_URL}/movie/{movie_id}/external_ids"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=10,
    )

    response.raise_for_status()

    return response.json()


def get_movie_credits(movie_id):
    """Retrieve cast and crew information for a specific movie."""

    # TMDB endpoint containing the movie's cast and crew.
    url = f"{BASE_URL}/movie/{movie_id}/credits"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=10,
    )

    response.raise_for_status()

    return response.json()

def download_poster(poster_path, movie_id):
    """Download a movie poster into the Obsidian poster folder."""

    # Build the URL for the poster image hosted by TMDB.
    image_url = f"https://image.tmdb.org/t/p/w500{poster_path}"

    # Retrieve the Obsidian poster folder from the .env file.
    poster_folder = os.getenv("OBSIDIAN_POSTER_FOLDER")

    # Stop with a useful error if the folder has not been configured.
    if not poster_folder:
        raise ValueError(
            "OBSIDIAN_POSTER_FOLDER was not found. "
            "Check the .env file."
        )

    # Make sure the poster directory exists.
    os.makedirs(poster_folder, exist_ok=True)

    # Use the unique TMDB ID as the poster filename.
    file_path = os.path.join(
        poster_folder,
        f"{movie_id}.jpg"
    )

    # Download the poster from TMDB.
    response = requests.get(
        image_url,
        timeout=10,
    )

    response.raise_for_status()

    # Save the downloaded image.
    with open(file_path, "wb") as file:
        file.write(response.content)

    return file_path

def get_movie_release_dates(movie_id):
    """Retrieve release dates and certifications for a TMDB movie."""

    # TMDB provides regional release information including
    # certifications such as UK BBFC ratings.
    url = f"{BASE_URL}/movie/{movie_id}/release_dates"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=10,
    )

    response.raise_for_status()

    return response.json()

def get_uk_certification(movie_id):
    """Return the most suitable UK certification for a movie."""

    release_data = get_movie_release_dates(movie_id)

    # Search the regional results for the United Kingdom.
    for region in release_data.get("results", []):

        if region.get("iso_3166_1") != "GB":
            continue

        release_dates = region.get("release_dates", [])

        # Prefer theatrical classifications first.
        # TMDB release types:
        # 2 = Theatrical (limited)
        # 3 = Theatrical
        # 5 = Physical
        preferred_types = [3, 2, 5]

        for release_type in preferred_types:

            for release in release_dates:

                if release.get("type") != release_type:
                    continue

                certification = release.get(
                    "certification",
                    ""
                ).strip()

                if certification:
                    return certification

        # If no preferred release provided a certification,
        # use the first non-empty UK certification available.
        for release in release_dates:

            certification = release.get(
                "certification",
                ""
            ).strip()

            if certification:
                return certification

    return None

def get_movie_release_dates(movie_id):
    """Retrieve regional release dates and certifications from TMDB."""

    url = f"{BASE_URL}/movie/{movie_id}/release_dates"

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=10,
    )

    response.raise_for_status()

    return response.json()


def get_uk_certification(movie_id):
    """Return the most suitable UK BBFC classification for a movie."""

    release_data = get_movie_release_dates(movie_id)

    # Look specifically for United Kingdom release information.
    for region in release_data.get("results", []):

        if region.get("iso_3166_1") != "GB":
            continue

        release_dates = region.get("release_dates", [])

        # Prefer normal theatrical releases first,
        # followed by limited theatrical and physical releases.
        preferred_types = [3, 2, 5]

        for release_type in preferred_types:

            for release in release_dates:

                if release.get("type") != release_type:
                    continue

                certification = release.get(
                    "certification",
                    ""
                ).strip()

                if certification:
                    return certification

        # Fallback: use any UK certification if the preferred
        # release types did not contain one.
        for release in release_dates:

            certification = release.get(
                "certification",
                ""
            ).strip()

            if certification:
                return certification

    # No UK certification was found.
    return None