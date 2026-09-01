from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of app configuration, loaded once from the environment/.env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    tmdb_bearer_token: str = ""
    omdb_api_key: str = ""

    database_path: Path = Path("data/media_library.sqlite3")
    poster_folder: Path = Path("data/posters")

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"


settings = Settings()
