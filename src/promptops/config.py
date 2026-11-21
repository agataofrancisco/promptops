"""Application settings with fail-closed demo authentication defaults."""

from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment or an optional .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    demo_mode: bool = False
    demo_viewer_token: SecretStr | None = None
    demo_maintainer_token: SecretStr | None = None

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
