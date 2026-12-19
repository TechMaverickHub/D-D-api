"""Settings read from the environment and `.env`; nothing here has a secret default."""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_secret_key: SecretStr
    database_url: str
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: SecretStr = SecretStr("")
    frontend_origin: str = ""  # comma-separated list of allowed origins
    room_code_length: int = 6
    max_players_per_room: int = 4
    docs_enabled: bool = True

    # Argon2id cost; the defaults follow RFC 9106's low-memory profile. Tests lower them.
    argon2_time_cost: int = 3
    argon2_memory_kib: int = 65536

    # Per-key limits inside a sliding window (in-memory: one worker, see architecture.md).
    rate_join_limit: int = 10
    rate_pin_limit: int = 5
    rate_dice_limit: int = 30
    rate_chat_limit: int = 30
    rate_window_seconds: int = 60
    rate_pin_window_seconds: int = 300

    @field_validator("app_secret_key")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("APP_SECRET_KEY must be at least 32 characters")
        return value

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, value: str) -> str:
        # Supabase hands out plain postgres:// URLs; the app uses asyncpg.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value[len(prefix) :]
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.frontend_origin.split(",") if o.strip()]

    @property
    def realtime_enabled(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key.get_secret_value())


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
