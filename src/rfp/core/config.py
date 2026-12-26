from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from rfp.schemas.chunks import ChunkConfig
from rfp.schemas.search import SearchConfig


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True, env_nested_delimiter="__"
    )
    chunking: ChunkConfig = Field(
        default_factory=lambda: ChunkConfig(page_furniture="repeated_v1", table_prose="layout_v1")
    )
    search: SearchConfig = Field(default_factory=SearchConfig)

    app_env: Literal["dev", "test", "prod"] = "dev"
    database_url: SecretStr
    migration_database_url: SecretStr | None = None
    """Owner role for migrations and role setup. The API and workers never need it."""
    db_statement_timeout_seconds: int = Field(default=15, ge=1, le=300)
    redis_url: SecretStr
    qdrant_url: str
    qdrant_api_key: SecretStr = SecretStr("")
    qdrant_collection: str = Field(default="bid_documents", min_length=1)
    storage_backend: Literal["r2", "local"] = "r2"
    local_storage_dir: Path = Path(".cache/storage")
    local_storage_signing_key: SecretStr = SecretStr("")
    """Signs presigned URLs of local storage. The API and workers must share it."""
    r2_account_id: str = ""
    r2_endpoint_url: str = ""
    r2_access_key_id: SecretStr = SecretStr("")
    r2_secret_access_key: SecretStr = SecretStr("")
    r2_bucket_name: str = ""
    r2_region: str = "auto"
    tesseract_cmd: str = Field(default="tesseract", min_length=1)
    ingestion_max_file_bytes: int = Field(default=50 * 1024 * 1024, ge=1024, le=500 * 1024 * 1024)
    ingestion_max_total_bytes: int = Field(default=500 * 1024 * 1024, ge=1024)
    ingestion_max_files: int = Field(default=500, ge=1, le=10000)
    parser_max_pages: int = Field(default=500, ge=1, le=5000)
    parser_timeout_seconds: int = Field(default=300, ge=1, le=3600)
    html_max_nodes: int = Field(default=200000, ge=100)
    ocr_language: str = Field(default="eng", pattern=r"^[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*$")
    ocr_dpi: int = Field(default=200, ge=72, le=400)
    ocr_timeout_seconds: int = Field(default=30, ge=1, le=120)
    ocr_min_text_chars: int = Field(default=40, ge=0, le=10000)
    ocr_min_words: int = Field(default=5, ge=0, le=1000)
    ocr_max_image_pixels: int = Field(default=16000000, ge=10000, le=40000000)
    ocr_force: bool = False
    metadata_type_patterns: dict[str, str] = Field(default_factory=dict)
    ingestion_storage_attempts: int = Field(default=3, ge=1, le=5)
    llm_provider: str = ""
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = ""
    llm_timeout_seconds: float = Field(default=60, ge=1, le=300)
    llm_max_output_tokens: int = Field(default=2500, ge=100, le=16000)
    extraction_max_retries: int = Field(default=2, ge=0, le=5)
    extraction_concurrency: int = Field(default=4, ge=1, le=8)
    extraction_top_k: int = Field(default=12, ge=1, le=50)
    dependency_timeout_seconds: float = Field(default=2, ge=0.1, le=30)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("metadata_type_patterns")
    @classmethod
    def validate_metadata_patterns(cls, value: dict[str, str]) -> dict[str, str]:
        import re

        for name, pattern in value.items():
            if name not in {"bid_page", "rfp", "addendum", "specs", "affidavit", "other"}:
                raise ValueError("Unknown document type in metadata patterns")
            try:
                re.compile(pattern)
            except re.error:
                raise ValueError("Invalid metadata classification pattern") from None
        return value

    @field_validator("migration_database_url", mode="before")
    @classmethod
    def blank_migration_url(cls, value: object) -> object:
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        return None if raw == "" else value

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def validate_database(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        try:
            url = make_url(value.get_secret_value())
            valid = url.drivername == "postgresql+psycopg" and url.host and url.database
        except Exception:
            valid = False
        if not valid:
            raise ValueError("Database URLs must be PostgreSQL psycopg URLs with host and database")
        return value

    @field_validator("redis_url")
    @classmethod
    def validate_redis(cls, value: SecretStr) -> SecretStr:
        url = urlsplit(value.get_secret_value())
        if url.scheme not in {"redis", "rediss"} or not url.hostname:
            raise ValueError("REDIS_URL must use redis or rediss with a host")
        return value

    @field_validator("qdrant_url")
    @classmethod
    def validate_qdrant(cls, value: str) -> str:
        url = urlsplit(value)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("QDRANT_URL must be an HTTP URL without credentials or query")
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_qdrant_auth(self) -> "Settings":
        if self.qdrant_api_key.get_secret_value() and urlsplit(self.qdrant_url).scheme != "https":
            raise ValueError("QDRANT_URL must use HTTPS when QDRANT_API_KEY is configured")
        return self

    @model_validator(mode="after")
    def validate_token_budget(self) -> "Settings":
        if self.chunking.token_counter == "model_tokenizer_v1":
            from rfp.chunking.tokens import model_from_identifier

            if model_from_identifier(self.chunking.tokenizer_identifier) != self.search.dense_model:
                raise ValueError("Chunk tokenizer must belong to SEARCH__DENSE_MODEL")
            if self.chunking.max_tokens > self.search.dense_max_tokens:
                raise ValueError("CHUNKING__MAX_TOKENS must not exceed SEARCH__DENSE_MAX_TOKENS")
        return self

    @model_validator(mode="after")
    def validate_storage_backend(self) -> "Settings":
        if self.storage_backend == "local" and self.app_env == "prod":
            raise ValueError("STORAGE_BACKEND=local is not allowed when APP_ENV=prod")
        return self

    @model_validator(mode="after")
    def validate_r2(self) -> "Settings":
        import re

        if self.r2_account_id and not re.fullmatch(r"[a-fA-F0-9]{32}", self.r2_account_id):
            raise ValueError("R2_ACCOUNT_ID must contain 32 hexadecimal characters")
        if not self.r2_endpoint_url and self.r2_account_id:
            self.r2_endpoint_url = f"https://{self.r2_account_id}.r2.cloudflarestorage.com"
        if self.r2_endpoint_url:
            url = urlsplit(self.r2_endpoint_url)
            if (
                url.scheme != "https"
                or not url.hostname
                or not url.hostname.endswith(".r2.cloudflarestorage.com")
                or url.username
                or url.password
                or url.query
                or url.fragment
                or url.path not in {"", "/"}
                or url.port not in {None, 443}
            ):
                raise ValueError("R2_ENDPOINT_URL must be a Cloudflare R2 HTTPS endpoint")
        return self

    @property
    def migration_url(self) -> SecretStr:
        return self.migration_database_url or self.database_url

    @property
    def r2_configured(self) -> bool:
        return all(
            [
                self.r2_endpoint_url,
                self.r2_bucket_name,
                self.r2_access_key_id.get_secret_value(),
                self.r2_secret_access_key.get_secret_value(),
            ]
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
