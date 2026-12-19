from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Paths are relative to where the app is started (apps/api).
        # .env lives at the repo root; files that don't exist are skipped,
        # so in Azure the values come from real environment variables instead.
        env_file=("../../.env", ".env"),
        extra="ignore",
        # Never echo setting values (passwords, URLs) in validation errors.
        hide_input_in_errors=True,
    )

    database_url: str
    # Send the session cookie over HTTPS only. Keep true everywhere except local
    # development over plain http (set COOKIE_SECURE=false in your .env).
    cookie_secure: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
