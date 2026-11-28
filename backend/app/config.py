import os
from pathlib import Path
from typing import ClassVar
from urllib.parse import urlsplit

from dotenv import dotenv_values
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Ensure local `.env` wins over any preset DATABASE_URL from higher-up environments.
# This prevents the app from accidentally connecting to another project's DB (e.g., ids_db).
env_path = Path(__file__).resolve().parents[1] / ".env"
if env_path.exists():
    env_vals = dotenv_values(env_path)
    env_db = env_vals.get("DATABASE_URL")
    if env_db and os.getenv("DATABASE_URL", "") != env_db:
        os.environ["DATABASE_URL"] = env_db


class Settings(BaseSettings):
    # Load the .env file located at the project root (backend/.env) regardless of current CWD.
    project_root: ClassVar[Path] = Path(__file__).resolve().parents[1]
    model_config = SettingsConfigDict(
        env_file=str(project_root / ".env"),
        env_file_encoding="utf-8",
    )

    # Database
    DATABASE_URL: str

    @field_validator("DATABASE_URL", mode="before")
    def normalize_database_url(cls, v: str) -> str:
        # Prefer psycopg2 for local/dev environments; avoid asyncpg dependency.
        if isinstance(v, str) and v.startswith("postgresql+asyncpg"):
            return v.replace("postgresql+asyncpg", "postgresql")
        return v

    # Auth
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    RESET_TOKEN_EXPIRE_HOURS: int = 1
    BCRYPT_ROUNDS: int = 12

    # Third-party integrations (optional)
    OPENAI_API_KEY: str | None = None
    GROQ_API_KEY: str = ""

    SMTP_HOST: str | None = None
    SMTP_PORT: int | None = None
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None

    # Frontend
    FRONTEND_URL: str = "http://localhost:3000"

    # Supabase Storage (optional)
    SUPABASE_URL: str | None = None
    SUPABASE_SERVICE_KEY: str | None = None
    SUPABASE_BUCKET: str = "resumes"

    # Deployment mode. Local development preserves the existing localhost defaults;
    # beta/production mode rejects unsafe security configuration at startup.
    ENVIRONMENT: str = "development"
    RESUME_UPLOADS_ENABLED: bool = True

    # Dev toggles
    RATE_LIMIT_ENABLED: bool = False
    LOG_LEVEL: str = "DEBUG"

    # Phase 2 — LLM skill extraction. Defaults keep the LLM path ON but it is
    # strictly additive: with no GROQ_API_KEY, or this flag false, or any LLM
    # failure, extraction transparently falls back to the keyword extractor
    # (never worse than the 0.97/0.64 baseline). Flip to false for an instant,
    # deterministic kill-switch.
    LLM_SKILL_EXTRACTION_ENABLED: bool = True
    # Keep every Groq caller on one configurable model. Provider model IDs can
    # change; update this in backend/.env without editing application code.
    LLM_DEFAULT_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    LLM_EXTRACTION_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    LLM_EXTRACTION_TIMEOUT_S: float = 8.0

    # Current low-cost Groq model for structured career analysis. Keep this
    # configurable so a provider model retirement does not break the feature.
    CAREER_ANALYSIS_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"

    # Phase 3 — grounded match explanations. Same shape of guarantee: with no
    # GROQ_API_KEY, this flag false, an LLM failure, or ANY grounding violation,
    # the explanation path serves a deterministic fallback instead. Flip to
    # false for an instant kill-switch (explanations become template-only).
    LLM_EXPLANATION_ENABLED: bool = True
    LLM_EXPLANATION_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"

    # Minimum number of distinct users who must report a listing as closed
    # before the endpoint marks it inactive. Prevents a single (malicious or
    # buggy) client from deactivating listings for everyone.
    REPORT_CLOSURE_QUORUM: int = 3


settings = Settings()


_MINIMUM_JWT_SECRET_LENGTH = 32
_UNSAFE_JWT_SECRETS = {
    "secret",
    "jwt_secret",
    "change-me",
    "change_me",
    "changeme",
    "development",
    "development-secret",
    "dev-secret",
    "test-secret",
    "your-secret",
    "your-secret-key",
}
class ConfigurationError(ValueError):
    """Raised when a beta/production deployment has unsafe configuration."""


def _is_beta_or_production(environment: str) -> bool:
    return environment.strip().lower() in {"beta", "production", "prod"}


def _is_localhost_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin.strip().rstrip("/"))
    except ValueError:
        return False
    hostname = (parsed.hostname or "").lower().rstrip(".")
    return parsed.scheme == "http" and hostname in {"localhost", "127.0.0.1", "::1"}


def get_allowed_origins(config: Settings | None = None) -> list[str]:
    """Return environment-appropriate CORS origins without exposing config values."""
    current = config or settings
    origins = [current.FRONTEND_URL]
    if not _is_beta_or_production(current.ENVIRONMENT):
        origins.extend(
            [
                "http://localhost:5173",
                "http://localhost:3000",
            ]
        )
    return list(dict.fromkeys(origin for origin in origins if origin))


def validate_security_configuration(config: Settings | None = None) -> None:
    """
    Reject unsafe configuration before a beta/production app serves requests.

    Error messages contain setting names and safe remediation guidance only; they
    never include configured values such as secrets or connection strings.
    """
    current = config or settings
    if not _is_beta_or_production(current.ENVIRONMENT):
        return

    errors: list[str] = []
    jwt_secret = (current.JWT_SECRET or "").strip()
    if len(jwt_secret) < _MINIMUM_JWT_SECRET_LENGTH:
        errors.append(f"JWT_SECRET must be at least {_MINIMUM_JWT_SECRET_LENGTH} characters")
    if jwt_secret.lower() in _UNSAFE_JWT_SECRETS:
        errors.append("JWT_SECRET must not be a known development/default secret")

    if not (current.DATABASE_URL or "").strip():
        errors.append("DATABASE_URL is required")
    else:
        try:
            database_url = urlsplit(current.DATABASE_URL)
            if database_url.scheme not in {"postgresql", "postgres"}:
                errors.append("DATABASE_URL must use PostgreSQL")
            if not database_url.hostname:
                errors.append("DATABASE_URL must include a database host")
        except ValueError:
            errors.append("DATABASE_URL is invalid")

    if not current.RATE_LIMIT_ENABLED:
        errors.append("RATE_LIMIT_ENABLED must be true")

    if (current.LOG_LEVEL or "").strip().upper() == "DEBUG":
        errors.append("LOG_LEVEL must not be DEBUG")

    frontend_url = (current.FRONTEND_URL or "").strip()
    if not frontend_url:
        errors.append("FRONTEND_URL is required")
    elif _is_localhost_origin(frontend_url):
        errors.append("FRONTEND_URL must not be a localhost origin")

    if current.RESUME_UPLOADS_ENABLED:
        if not (current.SUPABASE_URL or "").strip():
            errors.append("SUPABASE_URL is required when resume uploads are enabled")
        if not (current.SUPABASE_SERVICE_KEY or "").strip():
            errors.append("SUPABASE_SERVICE_KEY is required when resume uploads are enabled")
        if not (current.SUPABASE_BUCKET or "").strip():
            errors.append("SUPABASE_BUCKET is required when resume uploads are enabled")

    if errors:
        raise ConfigurationError("Unsafe deployment configuration: " + "; ".join(errors))


def should_run_create_all(config: Settings | None = None) -> bool:
    """
    Determine whether Base.metadata.create_all() should run at startup.

    In development, create_all() is safe: it only creates tables that don't
    exist yet (CREATE TABLE IF NOT EXISTS semantics). In production, we must
    rely on Alembic migrations exclusively to avoid any schema mutations.

    Returns True only for development environments.
    """
    current = config or settings
    return not _is_beta_or_production(current.ENVIRONMENT)
