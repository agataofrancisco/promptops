"""Application settings with fail-closed demo authentication defaults.

Variaveis (prefixo PROMPTOPS_): DEMO_MODE, DEMO_VIEWER_TOKEN, DEMO_MAINTAINER_TOKEN,
DATABASE_URL, GATES_PATH, TASK_MODULE, CORS_ORIGINS. Ver README.md.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration loaded from environment or an optional .env file."""

    model_config = SettingsConfigDict(
        env_prefix="PROMPTOPS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    demo_mode: bool = False
    demo_viewer_token: SecretStr | None = None
    demo_maintainer_token: SecretStr | None = None

    database_url: str = Field(default=f"sqlite:///{REPO_ROOT / 'data' / 'promptops.sqlite3'}")
    gates_path: Path = REPO_ROOT / "config" / "gates.yaml"
    task_module: str = "targets.support_app"
    repo_root: Path = REPO_ROOT
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:15273"])

    @model_validator(mode="after")
    def validate_demo_tokens(self) -> "Settings":
        viewer = self.demo_viewer_token.get_secret_value() if self.demo_viewer_token else None
        maintainer = (
            self.demo_maintainer_token.get_secret_value() if self.demo_maintainer_token else None
        )
        if (viewer is None) != (maintainer is None):
            raise ValueError("both demo tokens must be configured together")
        if viewer is not None and (not viewer.strip() or not maintainer or not maintainer.strip()):
            raise ValueError("configured demo tokens must not be empty")
        if viewer is not None and viewer == maintainer:
            raise ValueError("demo viewer and maintainer tokens must differ")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return the cached process settings."""

    return Settings()
