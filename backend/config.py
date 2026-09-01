from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of app configuration, loaded once from the environment/.env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    tmdb_bearer_token: str = ""
    omdb_api_key: str = ""

    database_path: Path = Path("data/media_library.sqlite3")
    poster_folder: Path = Path("data/posters")

    # Only needed when running scripts/migrate_from_obsidian.py.
    obsidian_films_folder: Path | None = None
    obsidian_poster_folder: Path | None = None

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"


settings = Settings()
