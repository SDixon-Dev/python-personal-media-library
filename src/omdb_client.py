import os

import requests
from dotenv import load_dotenv


# Load values stored in the .env file.
load_dotenv()

# Retrieve the OMDb API key without storing it directly
# inside the source code.
OMDB_API_KEY = os.getenv("OMDB_API_KEY")

BASE_URL = "https://www.omdbapi.com/"


def get_omdb_movie(imdb_id):
    """Retrieve OMDb information using a film's IMDb ID."""

    if not OMDB_API_KEY:
        raise ValueError(
            "OMDB_API_KEY was not found. "
            "Check the .env file."
        )

    # Query by IMDb ID rather than title.
    # This avoids accidentally retrieving the wrong film.
    params = {
        "apikey": OMDB_API_KEY,
        "i": imdb_id,
    }

    response = requests.get(
        BASE_URL,
        params=params,
        timeout=10,
    )

    response.raise_for_status()

    data = response.json()

    # OMDb may return HTTP 200 even when the movie lookup
    # itself failed, so check its Response field too.
    if data.get("Response") == "False":
        raise ValueError(
            f"OMDb error: {data.get('Error', 'Unknown error')}"
        )

    return data


def extract_ratings(omdb_data):
    """Extract IMDb and Rotten Tomatoes ratings from OMDb data."""

    imdb_rating = omdb_data.get("imdbRating")

    # OMDb represents missing values as "N/A".
    if imdb_rating == "N/A":
        imdb_rating = None
    elif imdb_rating is not None:
        imdb_rating = float(imdb_rating)

    rotten_tomatoes = None

    # OMDb returns ratings as a list containing a source
    # and its corresponding value.
    for rating in omdb_data.get("Ratings", []):

        if rating.get("Source") == "Rotten Tomatoes":

            value = rating.get("Value", "")

            # Convert values such as "94%" into integer 94.
            if value.endswith("%"):
                rotten_tomatoes = int(
                    value.rstrip("%")
                )

    return {
        "imdb": imdb_rating,
        "rotten_tomatoes": rotten_tomatoes,
    }