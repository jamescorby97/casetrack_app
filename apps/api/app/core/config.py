from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import SecretStr, field_validator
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
    # Key that encrypts advisers' 2FA secrets in the database. From Key Vault in
    # Azure. Generate one with:
    #   uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    # SecretStr keeps it out of logs and error messages.
    totp_encryption_key: SecretStr

    @field_validator("totp_encryption_key")
    @classmethod
    def _must_be_a_valid_fernet_key(cls, value: SecretStr) -> SecretStr:
        try:
            Fernet(value.get_secret_value())
        except ValueError:
            raise ValueError(
                "TOTP_ENCRYPTION_KEY is not a valid key (see config.py)"
            ) from None
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
