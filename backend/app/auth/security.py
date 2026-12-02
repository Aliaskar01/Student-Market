import base64
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.config import settings
from app.models import Student


def ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime is timezone-aware in UTC (handles SQLite naive datetimes cleanly)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except ValueError:
        return False


def _get_fernet() -> Fernet:
    key_bytes = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def encrypt_pending_password(plain_password: str) -> str:
    """Encrypt a pending registration password with authenticated Fernet encryption."""
    token = _get_fernet().encrypt(plain_password.encode("utf-8")).decode("utf-8")
    return f"enc:{token}"


def decrypt_pending_password(stored_value: str) -> str:
    """Decrypt a pending registration password created by encrypt_pending_password."""
    if not stored_value.startswith("enc:"):
        raise ValueError("Pending verification credential cannot be decrypted.")
    raw_token = stored_value.removeprefix("enc:").encode("utf-8")
    try:
        return _get_fernet().decrypt(raw_token).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Pending verification credential is invalid or corrupted.") from exc


def generate_otp_code() -> str:
    """Generate a cryptographically secure 6-digit numeric email verification code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def create_access_token(student: Student) -> tuple[str, int]:
    """Create a short-lived OIDC-compatible JWT access token for a student."""
    expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    now = datetime.now(timezone.utc)
    expire = now + expires_delta

    payload = {
        "sub": str(student.student_id),
        "email": student.university_email,
        "name": student.full_name,
        "role": student.role,
        "provider": student.auth_provider,
        "token_type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    encoded = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded, int(expires_delta.total_seconds())


def decode_local_access_token(token: str) -> dict:
    """Decode and validate a locally issued JWT access token."""
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )
    if payload.get("token_type") != "access":
        raise jwt.InvalidTokenError("Invalid token type.")
    return payload


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Hash a refresh token with SHA-256 before storing or querying in the database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
