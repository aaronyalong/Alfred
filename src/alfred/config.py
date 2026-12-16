"""Application settings, loaded from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # SecretStr masks the value in repr/logs; read it with .get_secret_value().
    anthropic_api_key: SecretStr | None = None
    alfred_model: str = "claude-opus-5-5"
    # Feedback on interview answers. Haiku matched Opus on coverage and stronger answers in a
    # side-by-side check, at about 1/36 of the cost; the question writer stays on alfred_model.
    alfred_feedback_model: str = "claude-haiku-5-5"
    # Mock interviews: every interviewer reply and the scorecard. A reply is a short chat
    # turn, so speed and price matter more than depth.
    alfred_mock_model: str = "claude-haiku-5-5"
    # Saved vision readings contain course text, so the default lives in git-ignored data/private.
    alfred_cache_dir: Path = Path("data/private/cache")

    # The web app. The default matches the Postgres service in compose.yaml.
    database_url: str = "postgresql+psycopg://alfred:alfred@localhost:5432/alfred"
    # Uploaded files wait here until the worker has parsed them, then they are deleted.
    alfred_upload_dir: Path = Path("data/private/uploads")
    # The built frontend (`npm run build` in web/). If it exists, the API serves it too.
    alfred_web_dir: Path = Path("web/dist")
    # Parser for uploads: "vision" also reads diagrams and formulas, at a cost per flagged page.
    alfred_ingest_engine: str = "vision"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
