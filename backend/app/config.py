import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def normalize_database_url(url: str) -> str:
    """Use the installed psycopg 3 driver for Postgres URLs."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    """Application settings loaded from environment variables."""

    DATABASE_URL: str = normalize_database_url(
        os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@db:5432/student_market",
        )
    )
    APP_PUBLIC_URL: str = os.getenv("APP_PUBLIC_URL", "http://localhost").rstrip("/")
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY", "student-marketplace-dev-secret-key-2026-change-in-prod"
    )
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "14"))
    SESSION_SHORT_EXPIRE_DAYS: int = int(os.getenv("SESSION_SHORT_EXPIRE_DAYS", "1"))

    # Auth provider switch: "keycloak" (OIDC + Admin API) or "local" (PostgreSQL + JWT)
    AUTH_PROVIDER: str = os.getenv("AUTH_PROVIDER", "keycloak").lower()
    KEYCLOAK_SERVER_URL: str = os.getenv("KEYCLOAK_SERVER_URL", "http://keycloak:8080").rstrip("/")
    KEYCLOAK_PUBLIC_URL: str = os.getenv("KEYCLOAK_PUBLIC_URL", "").rstrip("/")
    KEYCLOAK_REALM: str = os.getenv("KEYCLOAK_REALM", "student-marketplace")
    KEYCLOAK_CLIENT_ID: str = os.getenv("KEYCLOAK_CLIENT_ID", "student-market-app")
    KEYCLOAK_CLIENT_SECRET: str = os.getenv("KEYCLOAK_CLIENT_SECRET", "")
    KEYCLOAK_AUDIENCE: str = os.getenv("KEYCLOAK_AUDIENCE", "")
    KEYCLOAK_ADMIN: str = os.getenv("KEYCLOAK_ADMIN", "admin")
    KEYCLOAK_ADMIN_PASSWORD: str = os.getenv("KEYCLOAK_ADMIN_PASSWORD", "admin")
    KC_HOSTNAME: str = os.getenv("KC_HOSTNAME", "localhost")

    # Optional extra allowed university domains (comma-separated, appended to built-in allowlist)
    ALLOWED_EMAIL_DOMAINS: str = os.getenv("ALLOWED_EMAIL_DOMAINS", "")

    # SMTP email delivery (Mailpit locally, STARTTLS/SSL SMTP in production)
    SMTP_HOST: str = os.getenv("SMTP_HOST", "mailpit")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "1025"))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM: str = os.getenv("SMTP_FROM", "Student Market <noreply@studentmarket.local>")
    SMTP_TLS: bool = _env_bool("SMTP_TLS", False)

    # Email OTP policy
    EMAIL_OTP_EXPIRE_MINUTES: int = int(os.getenv("EMAIL_OTP_EXPIRE_MINUTES", "10"))
    EMAIL_OTP_RESEND_COOLDOWN_SECONDS: int = int(
        os.getenv("EMAIL_OTP_RESEND_COOLDOWN_SECONDS", "45")
    )
    EMAIL_OTP_MAX_ATTEMPTS: int = int(os.getenv("EMAIL_OTP_MAX_ATTEMPTS", "5"))

    # CORS origins (comma-separated, or "*" to allow all origins safely)
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")

    # File upload settings for listing photos
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
    FRONTEND_DIST: str = os.getenv("FRONTEND_DIST", "")


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
