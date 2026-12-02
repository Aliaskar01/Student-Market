from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
import logging
from typing import Optional

import httpx
import jwt
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.security import (
    create_access_token,
    decode_local_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_password,
)
from app.auth.validators import normalize_email
from app.config import settings
from app.models import Student
from app.services.email_service import is_mailpit_mode

logger = logging.getLogger(__name__)


def _split_full_name(full_name: str) -> tuple[str, str]:
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "Student", "User"
    if len(parts) == 1:
        return parts[0], parts[0]
    return parts[0], " ".join(parts[1:])


class AuthProvider(ABC):
    """Abstract authentication provider supporting Keycloak OIDC and local DB auth."""

    @abstractmethod
    def get_public_config(self) -> dict:
        raise NotImplementedError

    @abstractmethod
    def resolve_access_token(self, token: str, db: Session) -> Student:
        raise NotImplementedError

    @abstractmethod
    def authenticate_credentials(
        self, email: str, password: str, db: Session
    ) -> Student:
        raise NotImplementedError

    def issue_tokens_for_credentials(
        self, email: str, password: str, db: Session
    ) -> tuple[Student, str, str, int]:
        """Authenticate credentials and return (student, access_token, refresh_token, expires_in)."""
        student = self.authenticate_credentials(email, password, db)
        access_token, expires_in = create_access_token(student)
        raw_refresh = generate_refresh_token()
        return student, access_token, raw_refresh, expires_in


class LocalDbAuthProvider(AuthProvider):
    """Database-backed email/password + JWT authentication provider."""

    def get_public_config(self) -> dict:
        return {
            "provider": "local",
            "allow_registration": True,
            "require_email_verification": True,
            "smtp_mode": "mailpit" if is_mailpit_mode() else "smtp",
            "password_min_length": 8,
            "allowed_email_examples": [
                "@kbtu.kz",
                "@nu.edu.kz",
                "@sdu.edu.kz",
                ".edu",
                ".edu.kz",
            ],
            "keycloak": None,
        }

    def authenticate_credentials(
        self, email: str, password: str, db: Session
    ) -> Student:
        normalized_email = normalize_email(email)
        student = db.scalar(
            select(Student).where(Student.university_email == normalized_email)
        )
        if not student or not verify_password(password, student.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid university email or password.",
            )
        if not student.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account has been deactivated.",
            )
        return student

    def resolve_access_token(self, token: str, db: Session) -> Student:
        try:
            payload = decode_local_access_token(token)
            student_id = int(payload.get("sub", ""))
        except (jwt.PyJWTError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        student = db.get(Student, student_id)
        if not student or not student.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return student


class KeycloakAuthProvider(AuthProvider):
    """Full Keycloak OIDC + Admin API authentication provider.

    - Authenticates users via Keycloak OIDC token endpoint (`grant_type=password` & `refresh_token`).
    - Provisions verified users via Keycloak Admin REST API with `emailVerified=True`.
    - Validates RS256 access tokens via Keycloak's JWKS endpoint and syncs local PostgreSQL `Student` rows.
    """

    def __init__(self) -> None:
        self._jwks_client: Optional[jwt.PyJWKClient] = None
        self._admin_token: Optional[str] = None
        self._admin_token_expires_at: Optional[datetime] = None

    @property
    def internal_base_url(self) -> str:
        return settings.KEYCLOAK_SERVER_URL.rstrip("/")

    @property
    def realm(self) -> str:
        return settings.KEYCLOAK_REALM

    @property
    def client_id(self) -> str:
        return settings.KEYCLOAK_CLIENT_ID

    @property
    def issuer_url(self) -> str:
        return f"{self.internal_base_url}/realms/{self.realm}"

    @property
    def public_issuer_url(self) -> str:
        if settings.KEYCLOAK_PUBLIC_URL:
            return f"{settings.KEYCLOAK_PUBLIC_URL.rstrip('/')}/realms/{self.realm}"
        return self.issuer_url

    @property
    def token_endpoint(self) -> str:
        return f"{self.issuer_url}/protocol/openid-connect/token"

    @property
    def logout_endpoint(self) -> str:
        return f"{self.issuer_url}/protocol/openid-connect/logout"

    @property
    def jwks_uri(self) -> str:
        return f"{self.issuer_url}/protocol/openid-connect/certs"

    @property
    def admin_users_url(self) -> str:
        return f"{self.internal_base_url}/admin/realms/{self.realm}/users"

    def _get_jwks_client(self, force_refresh: bool = False) -> jwt.PyJWKClient:
        if not self.internal_base_url or not self.realm:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Keycloak OIDC settings are not configured.",
            )
        if self._jwks_client is None or force_refresh:
            self._jwks_client = jwt.PyJWKClient(self.jwks_uri, cache_keys=True, lifespan=300)
        return self._jwks_client

    def get_public_config(self) -> dict:
        return {
            "provider": "keycloak",
            "allow_registration": True,
            "require_email_verification": True,
            "smtp_mode": "mailpit" if is_mailpit_mode() else "smtp",
            "password_min_length": 8,
            "allowed_email_examples": [
                "@kbtu.kz",
                "@nu.edu.kz",
                "@sdu.edu.kz",
                ".edu",
                ".edu.kz",
            ],
            "keycloak": {
                "url": settings.KEYCLOAK_PUBLIC_URL or self.internal_base_url,
                "realm": self.realm,
                "client_id": self.client_id,
                "issuer": self.public_issuer_url,
            },
        }

    def _get_admin_access_token(self) -> str:
        now = datetime.now(timezone.utc)
        if (
            self._admin_token
            and self._admin_token_expires_at
            and now < self._admin_token_expires_at - timedelta(seconds=15)
        ):
            return self._admin_token

        master_token_url = (
            f"{self.internal_base_url}/realms/master/protocol/openid-connect/token"
        )
        try:
            resp = httpx.post(
                master_token_url,
                data={
                    "client_id": "admin-cli",
                    "grant_type": "password",
                    "username": settings.KEYCLOAK_ADMIN,
                    "password": settings.KEYCLOAK_ADMIN_PASSWORD,
                },
                timeout=10.0,
            )
        except httpx.HTTPError as exc:
            logger.exception("Keycloak admin token request failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service (Keycloak) is temporarily unavailable.",
            ) from exc

        if resp.status_code != 200:
            logger.error(
                "Keycloak admin login failed (%s): %s", resp.status_code, resp.text[:300]
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to authenticate with Keycloak Admin API.",
            )

        data = resp.json()
        self._admin_token = data["access_token"]
        expires_in = int(data.get("expires_in", 60))
        self._admin_token_expires_at = now + timedelta(seconds=expires_in)
        return self._admin_token

    def get_user_by_email(self, email: str) -> Optional[dict]:
        """Look up a Keycloak user representation by exact email address."""
        normalized = normalize_email(email)
        admin_token = self._get_admin_access_token()
        try:
            resp = httpx.get(
                self.admin_users_url,
                params={"email": normalized, "exact": "true"},
                headers={"Authorization": f"Bearer {admin_token}"},
                timeout=10.0,
            )
            if resp.status_code == 200:
                for user_obj in resp.json():
                    if normalize_email(user_obj.get("email", "")) == normalized:
                        return user_obj
        except httpx.HTTPError as exc:
            logger.warning("Keycloak email lookup failed: %s", exc)
        return None

    def user_exists_by_email(self, email: str) -> bool:
        """Check whether a user with this email already exists in the Keycloak realm."""
        return self.get_user_by_email(email) is not None

    def create_user(
        self,
        *,
        email: str,
        full_name: str,
        university: str,
        password: str,
    ) -> str:
        """Create an enabled, email-verified user in Keycloak and return its UUID (`sub`)."""
        normalized = normalize_email(email)
        first_name, last_name = _split_full_name(full_name)
        admin_token = self._get_admin_access_token()

        payload = {
            "username": normalized,
            "email": normalized,
            "firstName": first_name,
            "lastName": last_name,
            "enabled": True,
            "emailVerified": True,
            "requiredActions": [],
            "attributes": {"university": [university]},
            "credentials": [
                {
                    "type": "password",
                    "value": password,
                    "temporary": False,
                }
            ],
        }

        try:
            resp = httpx.post(
                self.admin_users_url,
                json=payload,
                headers={"Authorization": f"Bearer {admin_token}"},
                timeout=10.0,
            )
        except httpx.HTTPError as exc:
            logger.exception("Keycloak user creation failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service (Keycloak) is temporarily unavailable.",
            ) from exc

        if resp.status_code == 409:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "An account with this university email already exists.",
                    "field_errors": {
                        "email": "An account with this university email already exists. Please sign in instead."
                    },
                },
            )
        if resp.status_code not in (201, 204):
            logger.error(
                "Keycloak user creation error (%s): %s", resp.status_code, resp.text[:400]
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not provision student account in Keycloak.",
            )

        location = resp.headers.get("Location") or resp.headers.get("location")
        if location and "/users/" in location:
            return location.rstrip("/").split("/")[-1]

        # Fallback query by email if Location header omitted
        lookup = httpx.get(
            self.admin_users_url,
            params={"email": normalized, "exact": "true"},
            headers={"Authorization": f"Bearer {admin_token}"},
            timeout=10.0,
        )
        if lookup.status_code == 200 and lookup.json():
            return lookup.json()[0]["id"]

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Keycloak user was created but its subject ID could not be retrieved.",
        )

    def update_user_profile(
        self,
        *,
        keycloak_sub: str,
        full_name: str,
        email: str,
        university: str,
    ) -> None:
        """Best-effort sync of profile edits back to Keycloak."""
        try:
            first_name, last_name = _split_full_name(full_name)
            admin_token = self._get_admin_access_token()
            httpx.put(
                f"{self.admin_users_url}/{keycloak_sub}",
                json={
                    "email": normalize_email(email),
                    "firstName": first_name,
                    "lastName": last_name,
                    "emailVerified": True,
                    "enabled": True,
                    "attributes": {"university": [university]},
                },
                headers={"Authorization": f"Bearer {admin_token}"},
                timeout=10.0,
            )
        except Exception as exc:
            logger.warning("Keycloak profile sync skipped for %s: %s", keycloak_sub, exc)

    def reset_user_password(self, *, keycloak_sub: str, new_password: str) -> None:
        """Update a user's password in Keycloak via Admin API."""
        admin_token = self._get_admin_access_token()
        try:
            resp = httpx.put(
                f"{self.admin_users_url}/{keycloak_sub}/reset-password",
                json={"type": "password", "value": new_password, "temporary": False},
                headers={"Authorization": f"Bearer {admin_token}"},
                timeout=10.0,
            )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service is temporarily unavailable.",
            ) from exc

        if resp.status_code not in (200, 204):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to update password in Keycloak.",
            )

    def request_password_grant_tokens(self, email: str, password: str) -> dict:
        """Exchange email + password with Keycloak's OIDC token endpoint."""
        normalized = normalize_email(email)
        form = {
            "grant_type": "password",
            "client_id": self.client_id,
            "username": normalized,
            "password": password,
            "scope": "openid profile email",
        }
        if settings.KEYCLOAK_CLIENT_SECRET:
            form["client_secret"] = settings.KEYCLOAK_CLIENT_SECRET

        try:
            resp = httpx.post(self.token_endpoint, data=form, timeout=10.0)
        except httpx.HTTPError as exc:
            logger.exception("Keycloak token request failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service (Keycloak) is temporarily unavailable.",
            ) from exc

        if resp.status_code in (400, 401):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid university email or password.",
            )
        if resp.status_code != 200:
            logger.error(
                "Unexpected Keycloak login status %s: %s", resp.status_code, resp.text[:300]
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to complete sign-in with Keycloak.",
            )

        return resp.json()

    def refresh_tokens(self, refresh_token: str) -> dict:
        """Refresh a Keycloak session using a Keycloak refresh token."""
        form = {
            "grant_type": "refresh_token",
            "client_id": self.client_id,
            "refresh_token": refresh_token,
        }
        if settings.KEYCLOAK_CLIENT_SECRET:
            form["client_secret"] = settings.KEYCLOAK_CLIENT_SECRET

        try:
            resp = httpx.post(self.token_endpoint, data=form, timeout=10.0)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service (Keycloak) is temporarily unavailable.",
            ) from exc

        if resp.status_code in (400, 401):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired or revoked. Please sign in again.",
            )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to refresh Keycloak session.",
            )
        return resp.json()

    def logout_session(self, refresh_token: str) -> None:
        """Best-effort revoke of a single Keycloak session by refresh token."""
        form = {
            "client_id": self.client_id,
            "refresh_token": refresh_token,
        }
        if settings.KEYCLOAK_CLIENT_SECRET:
            form["client_secret"] = settings.KEYCLOAK_CLIENT_SECRET
        try:
            httpx.post(self.logout_endpoint, data=form, timeout=5.0)
        except Exception as exc:
            logger.warning("Keycloak logout call ignored: %s", exc)

    def logout_all_user_sessions(self, keycloak_sub: str) -> None:
        """Best-effort revoke all active Keycloak sessions for a student."""
        try:
            admin_token = self._get_admin_access_token()
            httpx.post(
                f"{self.admin_users_url}/{keycloak_sub}/logout",
                headers={"Authorization": f"Bearer {admin_token}"},
                timeout=5.0,
            )
        except Exception as exc:
            logger.warning("Keycloak logout-all skipped for %s: %s", keycloak_sub, exc)

    def _verify_jwt_claims(self, token: str) -> dict:
        last_error: Optional[Exception] = None
        for attempt in range(2):
            try:
                jwks_client = self._get_jwks_client(force_refresh=(attempt == 1))
                signing_key = jwks_client.get_signing_key_from_jwt(token)
                decode_kwargs: dict = {
                    "algorithms": ["RS256"],
                    "options": {"verify_aud": bool(settings.KEYCLOAK_AUDIENCE)},
                }
                if settings.KEYCLOAK_AUDIENCE:
                    decode_kwargs["audience"] = settings.KEYCLOAK_AUDIENCE

                claims = jwt.decode(token, signing_key.key, **decode_kwargs)
                iss = str(claims.get("iss") or "").rstrip("/")
                expected_suffix = f"/realms/{self.realm}"
                if not iss.endswith(expected_suffix):
                    raise jwt.InvalidIssuerError(
                        f"Token issuer '{iss}' does not match realm '{self.realm}'."
                    )
                return claims
            except jwt.ExpiredSignatureError as exc:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication token has expired. Please sign in again.",
                    headers={"WWW-Authenticate": "Bearer"},
                ) from exc
            except Exception as exc:
                last_error = exc
                if attempt == 0:
                    continue

        logger.debug("Keycloak token verification failed: %s", last_error)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Keycloak token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    def _sync_student_from_claims(self, claims: dict, db: Session) -> Student:
        sub = claims.get("sub")
        if not sub:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Keycloak token missing required subject claim.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        email = normalize_email(
            claims.get("email") or claims.get("preferred_username") or ""
        )

        student = db.scalar(
            select(Student).where(
                or_(
                    Student.keycloak_sub == sub,
                    Student.external_subject_id == sub,
                )
            )
        )
        if not student:
            if not email:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Keycloak token missing required subject or email claims.",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            student = db.scalar(
                select(Student).where(Student.university_email == email)
            )
            if student:
                student.keycloak_sub = sub
                student.external_subject_id = sub
                student.auth_provider = "keycloak"
                if claims.get("email_verified"):
                    student.email_verified = True
                db.commit()
                db.refresh(student)
            else:
                display_name = (
                    claims.get("name")
                    or f"{claims.get('given_name', '')} {claims.get('family_name', '')}".strip()
                    or email.split("@")[0]
                )
                student = Student(
                    full_name=display_name[:150],
                    university_email=email,
                    password_hash=None,
                    university=(claims.get("university") or "University")[:200],
                    auth_provider="keycloak",
                    keycloak_sub=sub,
                    external_subject_id=sub,
                    email_verified=bool(claims.get("email_verified", True)),
                )
                db.add(student)
                db.commit()
                db.refresh(student)

        if not student.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account has been deactivated.",
            )
        return student

    def authenticate_credentials(
        self, email: str, password: str, db: Session
    ) -> Student:
        student, _, _, _ = self.issue_tokens_for_credentials(email, password, db)
        return student

    def issue_tokens_for_credentials(
        self, email: str, password: str, db: Session
    ) -> tuple[Student, str, str, int]:
        token_data = self.request_password_grant_tokens(email, password)
        access_token = token_data["access_token"]
        refresh_token = token_data["refresh_token"]
        expires_in = int(token_data.get("expires_in", settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60))

        claims = self._verify_jwt_claims(access_token)
        student = self._sync_student_from_claims(claims, db)
        return student, access_token, refresh_token, expires_in

    def resolve_access_token(self, token: str, db: Session) -> Student:
        claims = self._verify_jwt_claims(token)
        return self._sync_student_from_claims(claims, db)


_cached_keycloak_provider: Optional[KeycloakAuthProvider] = None
_cached_keycloak_key: Optional[tuple[str, str]] = None


def get_auth_provider() -> AuthProvider:
    global _cached_keycloak_provider, _cached_keycloak_key
    if settings.AUTH_PROVIDER == "keycloak":
        key = (settings.KEYCLOAK_SERVER_URL, settings.KEYCLOAK_REALM)
        if _cached_keycloak_provider is None or _cached_keycloak_key != key:
            _cached_keycloak_provider = KeycloakAuthProvider()
            _cached_keycloak_key = key
        return _cached_keycloak_provider
    return LocalDbAuthProvider()
