from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "change-me-in-non-production-use-32-bytes"


def normalize_asyncpg_database_url(value: str) -> str:
    if value.startswith("postgres://"):
        value = value.replace("postgres://", "postgresql+asyncpg://", 1)
    elif value.startswith("postgresql://"):
        value = value.replace("postgresql://", "postgresql+asyncpg://", 1)

    # Managed providers (e.g. Neon) append libpq-only query parameters.
    # SQLAlchemy forwards unknown query arguments to asyncpg.connect(),
    # which rejects channel_binding/sslmode; asyncpg negotiates TLS itself.
    parts = urlsplit(value)
    if parts.query:
        query = [
            (key, item)
            for key, item in parse_qsl(parts.query, keep_blank_values=True)
            if key.lower() not in {"channel_binding", "sslmode"}
        ]
        value = urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )
    return value


class Settings(BaseSettings):
    """Typed application settings.

    Environment variables use the upper-case field name, for example
    ``DATABASE_URL`` and ``ALLOW_REAL_CALLS``.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "MARICO Sales OS"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    app_base_url: str = "http://127.0.0.1:8000"
    frontend_base_url: str = "http://127.0.0.1:3000"
    log_level: str = "INFO"

    # Security
    secret_key: SecretStr = SecretStr(DEFAULT_SECRET)
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "marico"
    jwt_audience: str = "marico-api"
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_ttl_days: int = Field(default=7, ge=1, le=90)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database and queue
    database_url: str = "postgresql+asyncpg://marico:marico@127.0.0.1:5432/marico"
    database_pool_size: int = Field(default=10, ge=1, le=100)
    database_connect_timeout_seconds: int = Field(default=5, ge=1, le=30)
    database_echo: bool = False
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_enabled: bool = True
    redis_connect_timeout_seconds: int = Field(default=5, ge=1, le=30)

    # Platform primitives
    idempotency_ttl_hours: int = Field(default=24, ge=1, le=168)
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_login_per_minute: int = Field(default=20, ge=1, le=1000)
    rate_limit_api_per_minute: int = Field(default=1200, ge=60, le=100000)
    rate_limit_webhook_per_minute: int = Field(default=600, ge=60, le=100000)
    outbox_max_attempts: int = Field(default=5, ge=1, le=100)
    outbox_retry_base_seconds: int = Field(default=30, ge=1, le=3600)
    outbox_consumer_enabled: bool = True
    background_jobs_in_api: bool = True
    outbox_consumer_interval_seconds: float = Field(default=1.0, ge=0.2, le=60)
    outbox_reclaim_after_seconds: int = Field(default=300, ge=30, le=3600)
    callback_scheduler_enabled: bool = True
    callback_scheduler_interval_seconds: float = Field(default=15.0, ge=2, le=300)

    # Locale
    default_timezone: str = "Asia/Kolkata"
    default_currency: str = "INR"

    # Safety policy
    synthetic_dataset_lock: bool = True
    allow_real_calls: bool = False
    call_recording_enabled: bool = False
    recording_policy_approved: bool = False

    # Adapter selection. Safety defaults stay mock/simulated.
    telephony_adapter: str = "mock"
    voice_adapter: str = "mock"
    llm_adapter: str = "mock"
    oms_adapter: str = "simulated"
    storage_adapter: str = "local"

    # Inbound DID bridge. Register owned numbers in the dashboard; this is not
    # a number purchase or a PSTN dialer by itself.
    telephony_public_wss_url: str = ""
    telephony_public_webhook_url: str = ""
    telephony_public_status_url: str = ""
    telephony_public_outbound_url: str = ""
    telephony_outbound_enabled: bool = False
    telephony_outbound_test_allowlist: str = ""
    outbound_max_attempts: int = Field(default=3, ge=1, le=10)
    outbound_retry_minutes: int = Field(default=15, ge=2, le=1440)
    outbound_quiet_start: str = "10:00"
    outbound_quiet_end: str = "19:00"
    twilio_account_sid: SecretStr | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_validate_signature: bool = False

    # Live voice provider (browser audio session, not PSTN telephony).
    sarvam_api_key: SecretStr | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_chat_model: str = "sarvam-105b-conversations"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str = "shubh"
    sarvam_tts_sample_rate: int = 16000
    voice_max_turn_seconds: int = 20
    voice_vad_silence_ms: int = 550
    voice_vad_threshold: float = Field(default=0.010, ge=0.0005, le=0.5)
    voice_no_input_seconds: int = Field(default=15, ge=5, le=120)
    voice_max_call_seconds: int = Field(default=600, ge=60, le=3600)
    voice_realtime_ticket_ttl_seconds: int = Field(default=60, ge=10, le=300)
    voice_max_concurrent_calls: int = 100
    voice_stt_auto_language: bool = True
    voice_streaming_tts: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        normalized = value.upper()
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        if normalized not in allowed:
            msg = f"LOG_LEVEL must be one of {sorted(allowed)}"
            raise ValueError(msg)
        return normalized

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}
        if value not in allowed:
            msg = f"JWT_ALGORITHM must be one of {sorted(allowed)}"
            raise ValueError(msg)
        return value

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key_length(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            msg = "SECRET_KEY must be at least 32 characters"
            raise ValueError(msg)
        return value

    @field_validator("api_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            msg = "API_PREFIX must start with '/'"
            raise ValueError(msg)
        return value.rstrip("/") or "/"

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        return normalize_asyncpg_database_url(value)

    @model_validator(mode="after")
    def enforce_safety_policy(self) -> Settings:
        if self.call_recording_enabled and not self.recording_policy_approved:
            msg = (
                "CALL_RECORDING_ENABLED requires RECORDING_POLICY_APPROVED=true. "
                "Recording stays disabled until policy and legal approval exist."
            )
            raise ValueError(msg)

        if self.is_production and self.secret_key.get_secret_value() == DEFAULT_SECRET:
            msg = "SECRET_KEY must be set to a non-default value in production"
            raise ValueError(msg)

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
