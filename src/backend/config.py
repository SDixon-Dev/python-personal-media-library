# ==============================================================
# CONFIG — typed app settings, loaded once from env vars / .env
# ==============================================================

"""App configuration - one place every setting is read from, instead of
scattering `os.environ.get(...)` calls around the codebase.

Values come from environment variables or a local `.env` file (see
`.env.example` for the full list); anything not set falls back to the
default given below. Other files use this by importing the shared
`settings` object at the bottom, e.g. `from backend.config import settings`.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of app configuration, loaded once from the environment/.env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # API credentials for the external services this app talks to.
    tmdb_bearer_token: str = ""
    omdb_api_key: str = ""
    # Path to the Tesseract OCR executable, used by services/edition_scan.py
    # to read text off photographed disc packaging.
    tesseract_cmd: str = ""

    database_path: Path = Path("data/media_library.sqlite3")
    poster_folder: Path = Path("data/posters")

    @property
    def database_url(self) -> str:
        """The SQLAlchemy connection string built from database_path above."""
        return f"sqlite:///{self.database_path}"


# Imported everywhere else in the app as `from backend.config import settings` -
# constructing it here means the .env file is only ever read once, at import time.
settings = Settings()
