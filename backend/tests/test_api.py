from datetime import datetime, timedelta, timezone
import io
import os
from pathlib import Path
import sys
import types

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["AUTH_PROVIDER"] = "local"

from app.auth import providers as auth_providers
from app.config import settings
from app.database import ensure_schema_updates, get_db
from app.main import app, seed_default_categories
from app.models import Base, EmailVerification, PasswordReset, Student


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_market.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine
    )

    Base.metadata.create_all(bind=test_engine)
    ensure_schema_updates(test_engine)
    with TestingSessionLocal() as db:
        seed_default_categories(db)

    old_upload_dir = settings.UPLOAD_DIR
    old_auth_provider = settings.AUTH_PROVIDER
    old_allowed_domains = settings.ALLOWED_EMAIL_DOMAINS
    old_cooldown = settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS

    settings.UPLOAD_DIR = tmp_path / "uploads"
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    settings.AUTH_PROVIDER = "local"
    settings.ALLOWED_EMAIL_DOMAINS = ""
    settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS = 45
    auth_providers._cached_keycloak_provider = None
    auth_providers._cached_keycloak_key = None

    sent_emails: list[dict] = []

    def fake_send_email(
        recipient_email: str,
        full_name: str,
        code: str,
        expires_minutes: int | None = None,
    ) -> None:
        sent_emails.append(
            {
                "type": "verify",
                "to": recipient_email,
                "full_name": full_name,
                "code": code,
                "expires_minutes": expires_minutes,
            }
        )

    def fake_send_reset_email(
        recipient_email: str,
        full_name: str,
        code: str,
        expires_minutes: int | None = None,
    ) -> None:
        sent_emails.append(
            {
                "type": "reset",
                "to": recipient_email,
                "full_name": full_name,
                "code": code,
                "expires_minutes": expires_minutes,
            }
        )

    import app.main as main_mod

    monkeypatch.setattr(main_mod, "send_verification_code_email", fake_send_email)
    monkeypatch.setattr(
        main_mod, "send_password_reset_code_email", fake_send_reset_email
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, test_engine, TestingSessionLocal, sent_emails
    app.dependency_overrides.clear()
    settings.UPLOAD_DIR = old_upload_dir
    settings.AUTH_PROVIDER = old_auth_provider
    settings.ALLOWED_EMAIL_DOMAINS = old_allowed_domains
    settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS = old_cooldown
    auth_providers._cached_keycloak_provider = None
    auth_providers._cached_keycloak_key = None
    test_engine.dispose()


def _register_user(
    client: TestClient,
    email: str = "aibar@kbtu.kz",
    password: str = "Student123!",
    full_name: str = "Aibar Khamitov",
    university: str = "KBTU",
    telegram_handle: str = "aibar_k",
):
    return client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "university_email": email,
            "university": university,
            "password": password,
            "telegram_handle": telegram_handle,
            "remember_me": True,
        },
    )


def test_tables_created_and_categories_seeded(client):
    test_client, test_engine, _, _ = client
    tables = set(inspect(test_engine).get_table_names())
    assert {
        "student",
        "email_verification",
        "password_reset",
        "category",
        "listing",
        "listing_photo",
        "conversation",
        "message",
        "user_session",
        "favorite",
        "listing_report",
    }.issubset(tables)

    student_cols = {c["name"] for c in inspect(test_engine).get_columns("student")}
    assert {"keycloak_sub", "email_verified"}.issubset(student_cols)

    res = test_client.get("/api/categories")
    assert res.status_code == 200
    names = [c["name"] for c in res.json()]
    assert names == ["Books", "Electronics", "Furniture", "Clothes", "Other"]


def test_university_email_domain_validation_and_field_errors(client):
    test_client, _, _, _ = client

    # Typo domain @kbta.kz -> explicit error & @kbtu.kz suggestion
    typo_res = test_client.post(
        "/api/auth/register/request-code",
        json={
            "full_name": "Bolat Zhakanov",
            "university_email": "bolat@kbta.kz",
            "university": "KBTU",
            "password": "Password1",
            "confirm_password": "Password1",
        },
    )
    assert typo_res.status_code == 400
    detail = typo_res.json()["detail"]
    assert "field_errors" in detail
    assert "email" in detail["field_errors"]
    assert "@kbta.kz" in detail["field_errors"]["email"]
    assert "@kbtu.kz" in detail["field_errors"]["email"]

    # Personal email @gmail.com rejected clearly
    personal_res = test_client.post(
        "/api/auth/register/request-code",
        json={
            "full_name": "Bolat Zhakanov",
            "university_email": "bolat@gmail.com",
            "university": "KBTU",
            "password": "Password1",
            "confirm_password": "Password1",
        },
    )
    assert personal_res.status_code == 400
    p_detail = personal_res.json()["detail"]
    assert "@gmail.com" in p_detail["field_errors"]["email"]
    assert "official" in p_detail["field_errors"]["email"].lower()

    # Multiple field-level errors returned together
    multi_res = test_client.post(
        "/api/auth/register/request-code",
        json={
            "full_name": "A",
            "university_email": "not-an-email",
            "university": "",
            "password": "short",
            "confirm_password": "different",
        },
    )
    assert multi_res.status_code == 400
    fe = multi_res.json()["detail"]["field_errors"]
    assert {"full_name", "university", "email", "password", "confirm_password"}.issubset(
        fe.keys()
    )


def test_two_step_email_otp_registration_and_resend(client):
    test_client, _, SessionFactory, sent_emails = client

    req = test_client.post(
        "/api/auth/register/request-code",
        json={
            "full_name": "Aliaskar Yeszhanov",
            "university_email": "Aliaskar@KBTU.KZ",
            "university": "KBTU",
            "password": "Password1",
            "confirm_password": "Password1",
            "telegram_handle": "@aliaskar_pm",
            "remember_me": True,
        },
    )
    assert req.status_code == 200
    req_data = req.json()
    assert req_data["status"] == "code_sent"
    assert req_data["email"] == "aliaskar@kbtu.kz"
    assert len(sent_emails) == 1
    code = sent_emails[0]["code"]
    assert len(code) == 6 and code.isdigit()

    # Verify stored password in email_verification is encrypted, not plaintext
    with SessionFactory() as db:
        pending = db.scalar(
            select(EmailVerification).where(EmailVerification.email == "aliaskar@kbtu.kz")
        )
        assert pending is not None
        assert pending.password_hash.startswith("enc:")
        assert "Password1" not in pending.password_hash

    # Resend immediately blocked by cooldown
    cooldown_hit = test_client.post(
        "/api/auth/register/resend-code",
        json={"university_email": "aliaskar@kbtu.kz"},
    )
    assert cooldown_hit.status_code == 429

    # Wrong OTP increments attempts and reports remaining attempts
    wrong = test_client.post(
        "/api/auth/register/verify-code",
        json={"university_email": "aliaskar@kbtu.kz", "code": "000000" if code != "000000" else "999999"},
    )
    assert wrong.status_code == 400
    assert "4 attempts remaining" in wrong.json()["detail"]["field_errors"]["code"]

    # Simulate cooldown expiry and resend fresh code
    with SessionFactory() as db:
        pending = db.scalar(
            select(EmailVerification).where(
                EmailVerification.email == "aliaskar@kbtu.kz",
                EmailVerification.is_used.is_(False),
            )
        )
        pending.created_at = datetime.now(timezone.utc) - timedelta(seconds=60)
        db.commit()

    resent = test_client.post(
        "/api/auth/register/resend-code",
        json={"university_email": "aliaskar@kbtu.kz"},
    )
    assert resent.status_code == 200
    assert len(sent_emails) == 2
    fresh_code = sent_emails[-1]["code"]

    # Verify with fresh code creates student, scrubs pending password, and logs in immediately
    verified = test_client.post(
        "/api/auth/register/verify-code",
        json={"university_email": "aliaskar@kbtu.kz", "code": fresh_code},
    )
    assert verified.status_code == 201
    auth_data = verified.json()
    assert auth_data["access_token"]
    assert auth_data["refresh_token"]
    assert auth_data["user"]["university_email"] == "aliaskar@kbtu.kz"
    assert auth_data["user"]["email_verified"] is True
    assert auth_data["user"]["telegram_handle"] == "@aliaskar_pm"

    # Reusing the same code fails
    reused = test_client.post(
        "/api/auth/register/verify-code",
        json={"university_email": "aliaskar@kbtu.kz", "code": fresh_code},
    )
    assert reused.status_code == 400

    # Pending record scrubbed
    with SessionFactory() as db:
        pending = db.scalar(
            select(EmailVerification).where(EmailVerification.email == "aliaskar@kbtu.kz")
        )
        assert pending.is_used is True
        assert pending.password_hash == "[verified]"


def test_keycloak_provider_otp_login_and_jwks_verification(client, monkeypatch):
    test_client, _, SessionFactory, sent_emails = client

    # Generate ephemeral RSA keypair to sign real RS256 Keycloak-style JWTs
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    settings.AUTH_PROVIDER = "keycloak"
    settings.KEYCLOAK_SERVER_URL = "http://keycloak:8080"
    settings.KEYCLOAK_REALM = "student-marketplace"
    settings.KEYCLOAK_CLIENT_ID = "student-market-app"
    auth_providers._cached_keycloak_provider = None
    auth_providers._cached_keycloak_key = None

    kc_users: dict[str, dict] = {}

    def make_kc_jwt(sub: str, email: str, name: str, issuer: str | None = None) -> str:
        now = datetime.now(timezone.utc)
        payload = {
            "sub": sub,
            "email": email,
            "preferred_username": email,
            "name": name,
            "email_verified": True,
            "iss": issuer or "http://keycloak:8080/realms/student-marketplace",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=30)).timestamp()),
        }
        return jwt.encode(
            payload, private_key, algorithm="RS256", headers={"kid": "test-kid-1"}
        )

    class FakeResponse:
        def __init__(self, status_code: int, json_data=None, headers=None, text_val=""):
            self.status_code = status_code
            self._json = json_data
            self.headers = headers or {}
            self.text = text_val

        def json(self):
            return self._json

    def fake_httpx_post(url: str, data=None, json=None, headers=None, timeout=10.0):
        if "/realms/master/protocol/openid-connect/token" in url:
            return FakeResponse(200, {"access_token": "kc-admin-token", "expires_in": 60})

        if url.endswith("/admin/realms/student-marketplace/users"):
            email = json["email"].lower()
            if email in kc_users:
                return FakeResponse(409, {"errorMessage": "User exists"})
            sub = f"kc-uuid-{len(kc_users) + 1}"
            kc_users[email] = {
                "id": sub,
                "email": email,
                "name": f"{json['firstName']} {json['lastName']}".strip(),
                "password": json["credentials"][0]["value"],
                "emailVerified": json["emailVerified"],
                "enabled": json["enabled"],
            }
            return FakeResponse(201, headers={"Location": f"{url}/{sub}"})

        if "/realms/student-marketplace/protocol/openid-connect/token" in url:
            if data.get("grant_type") == "password":
                u = kc_users.get((data.get("username") or "").lower())
                if not u or u["password"] != data.get("password"):
                    return FakeResponse(401, {"error": "invalid_grant"})
                return FakeResponse(
                    200,
                    {
                        "access_token": make_kc_jwt(u["id"], u["email"], u["name"]),
                        "refresh_token": f"kc-refresh-{u['id']}-1",
                        "expires_in": 1800,
                    },
                )
            if data.get("grant_type") == "refresh_token":
                for u in kc_users.values():
                    if data.get("refresh_token", "").startswith(f"kc-refresh-{u['id']}"):
                        return FakeResponse(
                            200,
                            {
                                "access_token": make_kc_jwt(u["id"], u["email"], u["name"]),
                                "refresh_token": f"kc-refresh-{u['id']}-2",
                                "expires_in": 1800,
                            },
                        )
                return FakeResponse(400, {"error": "invalid_grant"})

        if "/protocol/openid-connect/logout" in url:
            return FakeResponse(204)

        return FakeResponse(404)

    def fake_httpx_get(url: str, params=None, headers=None, timeout=10.0):
        if url.endswith("/admin/realms/student-marketplace/users"):
            email = (params or {}).get("email", "").lower()
            found = [kc_users[email]] if email in kc_users else []
            return FakeResponse(200, found)
        return FakeResponse(404)

    class FakeJWKClient:
        def get_signing_key_from_jwt(self, token: str):
            return types.SimpleNamespace(key=public_key)

    monkeypatch.setattr(auth_providers.httpx, "post", fake_httpx_post)
    monkeypatch.setattr(auth_providers.httpx, "get", fake_httpx_get)
    monkeypatch.setattr(
        auth_providers.KeycloakAuthProvider,
        "_get_jwks_client",
        lambda self, force_refresh=False: FakeJWKClient(),
    )

    # 1. Request OTP & verify -> provisions user in Keycloak + Postgres
    req = test_client.post(
        "/api/auth/register/request-code",
        json={
            "full_name": "Azamat QA",
            "university_email": "azamat@nu.edu.kz",
            "university": "Nazarbayev University",
            "password": "Password1",
            "confirm_password": "Password1",
        },
    )
    assert req.status_code == 200
    code = sent_emails[-1]["code"]

    ver = test_client.post(
        "/api/auth/register/verify-code",
        json={"university_email": "azamat@nu.edu.kz", "code": code},
    )
    assert ver.status_code == 201
    v_data = ver.json()
    assert v_data["user"]["auth_provider"] == "keycloak"
    assert v_data["user"]["keycloak_sub"] == "kc-uuid-1"
    assert v_data["user"]["email_verified"] is True
    assert kc_users["azamat@nu.edu.kz"]["emailVerified"] is True
    assert kc_users["azamat@nu.edu.kz"]["enabled"] is True

    # 2. Protected route accepts valid Keycloak RS256 JWT
    me = test_client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {v_data['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["keycloak_sub"] == "kc-uuid-1"

    # 3. Protected route rejects forged / wrong-realm tokens with 401
    wrong_realm_token = make_kc_jwt(
        "kc-uuid-1",
        "azamat@nu.edu.kz",
        "Azamat QA",
        issuer="http://keycloak:8080/realms/other-realm",
    )
    assert (
        test_client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {wrong_realm_token}"}
        ).status_code
        == 401
    )
    assert (
        test_client.get(
            "/api/auth/me", headers={"Authorization": "Bearer totally.invalid.token"}
        ).status_code
        == 401
    )

    # 4. Login via Keycloak OIDC endpoint
    bad_login = test_client.post(
        "/api/auth/login",
        json={"university_email": "azamat@nu.edu.kz", "password": "WrongPassword1"},
    )
    assert bad_login.status_code == 401

    good_login = test_client.post(
        "/api/auth/login",
        json={"university_email": "azamat@nu.edu.kz", "password": "Password1"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["university_email"] == "azamat@nu.edu.kz"

    # 5. Stored local student row has NULL password_hash (Keycloak holds credentials)
    with SessionFactory() as db:
        st = db.scalar(select(Student).where(Student.university_email == "azamat@nu.edu.kz"))
        assert st.password_hash is None
        assert st.keycloak_sub == "kc-uuid-1"


def test_registration_login_refresh_logout_and_sessions(client):
    test_client, _, _, _ = client

    # Reject weak password
    weak = _register_user(test_client, email="weak@kbtu.kz", password="short")
    assert weak.status_code == 400

    # Reject invalid email syntax
    bad_email = _register_user(test_client, email="not-an-email", password="Password1")
    assert bad_email.status_code == 400

    # Valid registration with university email domain
    reg = _register_user(test_client, email="aibar@kbtu.kz", password="Password1")
    assert reg.status_code == 201
    data = reg.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert "password_hash" not in data["user"]
    assert data["user"]["university_email"] == "aibar@kbtu.kz"
    assert data["user"]["telegram_handle"] == "@aibar_k"

    # Duplicate registration blocked
    dup = _register_user(test_client, email="AIBAR@kbtu.kz", password="Password1")
    assert dup.status_code == 409

    # Wrong password blocked
    bad_login = test_client.post(
        "/api/auth/login",
        json={"university_email": "aibar@kbtu.kz", "password": "WrongPassword1"},
    )
    assert bad_login.status_code == 401

    # Valid login works
    login = test_client.post(
        "/api/auth/login",
        json={"university_email": "aibar@kbtu.kz", "password": "Password1"},
    )
    assert login.status_code == 200
    tokens = login.json()

    # Access protected /api/auth/me
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = test_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Aibar Khamitov"

    # Refresh rotates token
    ref = test_client.post(
        "/api/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert ref.status_code == 200
    rotated = ref.json()
    assert rotated["refresh_token"] != tokens["refresh_token"]

    # Old refresh token cannot be reused
    reused = test_client.post(
        "/api/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert reused.status_code == 401

    # Logout revokes session
    out = test_client.post(
        "/api/auth/logout",
        json={"refresh_token": rotated["refresh_token"]},
    )
    assert out.status_code == 200

    after_logout = test_client.post(
        "/api/auth/refresh",
        json={"refresh_token": rotated["refresh_token"]},
    )
    assert after_logout.status_code == 401


def test_unauthenticated_users_cannot_perform_protected_actions(client):
    test_client, _, _, _ = client

    assert test_client.get("/api/auth/me").status_code == 401
    assert test_client.get("/api/listings/my").status_code == 401
    assert test_client.get("/api/favorites").status_code == 401
    assert test_client.get("/api/chats").status_code == 401
    assert test_client.post("/api/chats/start", json={"seller_id": 1}).status_code == 401
    assert test_client.get("/api/chats/1/messages").status_code == 401
    assert (
        test_client.post(
            "/api/listings",
            json={"title": "Test", "price": 1000, "category_id": 1},
        ).status_code
        == 401
    )
    assert test_client.patch("/api/listings/1", json={"title": "Hacked"}).status_code == 401
    assert test_client.delete("/api/listings/1").status_code == 401
    assert test_client.post("/api/favorites/1").status_code == 401
    assert (
        test_client.post("/api/listings/1/reports", json={"reason": "Spam"}).status_code
        == 401
    )


def test_listings_ownership_photos_favorites_reports_and_privacy(client):
    test_client, _, _, _ = client

    seller_res = _register_user(
        test_client, email="seller@kbtu.kz", full_name="Seller One"
    ).json()
    buyer_res = _register_user(
        test_client, email="buyer@nu.edu.kz", full_name="Buyer Two"
    ).json()
    seller_headers = {"Authorization": f"Bearer {seller_res['access_token']}"}
    buyer_headers = {"Authorization": f"Bearer {buyer_res['access_token']}"}

    create1 = test_client.post(
        "/api/listings",
        headers=seller_headers,
        json={
            "title": "Calculus Book",
            "description": "Clean textbook for Math 101",
            "price": 12000,
            "category_id": 1,
            "condition": "Good",
            "status": "Active",
        },
    )
    assert create1.status_code == 201
    listing1 = create1.json()
    assert listing1["seller_id"] == seller_res["user"]["student_id"]
    assert listing1["category_name"] == "Books"

    create2 = test_client.post(
        "/api/listings",
        headers=seller_headers,
        json={
            "title": "Study Lamp",
            "description": "LED desk lamp",
            "price": 5000,
            "category_id": 3,
            "condition": "New",
            "status": "Active",
        },
    )
    assert create2.status_code == 201

    fake_png = io.BytesIO(b"\x89PNG\r\n\x1a\nfakeimagedata")
    upload = test_client.post(
        f"/api/listings/{listing1['listing_id']}/photos",
        headers=seller_headers,
        files={"file": ("book.png", fake_png, "image/png")},
    )
    assert upload.status_code == 201
    photo = upload.json()
    assert photo["image_reference"].startswith("/api/uploads/")

    # Both /api/uploads/<name> and /uploads/<name> serve cleanly
    assert test_client.get(photo["image_reference"]).status_code == 200
    assert (
        test_client.get(photo["image_reference"].removeprefix("/api")).status_code == 200
    )

    assert (
        test_client.patch(
            f"/api/listings/{listing1['listing_id']}",
            headers=buyer_headers,
            json={"price": 1},
        ).status_code
        == 403
    )
    assert (
        test_client.delete(
            f"/api/listings/{listing1['listing_id']}", headers=buyer_headers
        ).status_code
        == 403
    )

    guest_detail = test_client.get(f"/api/listings/{listing1['listing_id']}").json()
    assert guest_detail["contact_requires_auth"] is True
    assert guest_detail["seller_contact"] is None
    assert guest_detail["seller"]["full_name"] == "Seller One"

    buyer_detail = test_client.get(
        f"/api/listings/{listing1['listing_id']}", headers=buyer_headers
    ).json()
    assert buyer_detail["contact_requires_auth"] is False
    assert buyer_detail["seller_contact"]["university_email"] == "seller@kbtu.kz"

    sorted_asc = test_client.get("/api/listings?sort=price_asc").json()
    assert [float(x["price"]) for x in sorted_asc] == [5000.0, 12000.0]

    filtered_search = test_client.get("/api/listings?search=Calculus&category_id=1").json()
    assert len(filtered_search) == 1
    assert filtered_search[0]["title"] == "Calculus Book"

    fav = test_client.post(
        f"/api/favorites/{listing1['listing_id']}", headers=buyer_headers
    )
    assert fav.status_code == 200
    assert fav.json()["is_favorited"] is True
    assert len(test_client.get("/api/favorites", headers=buyer_headers).json()) == 1

    rep = test_client.post(
        f"/api/listings/{listing1['listing_id']}/reports",
        headers=buyer_headers,
        json={"reason": "Misleading", "details": "Wrong edition listed"},
    )
    assert rep.status_code == 201

    upd = test_client.patch(
        f"/api/listings/{listing1['listing_id']}",
        headers=seller_headers,
        json={"price": 11000, "status": "Sold"},
    )
    assert upd.status_code == 200
    assert len(test_client.get("/api/listings").json()) == 1
    assert len(test_client.get("/api/listings/my", headers=seller_headers).json()) == 2

    dele = test_client.delete(
        f"/api/listings/{listing1['listing_id']}", headers=seller_headers
    )
    assert dele.status_code == 200


def test_buyer_seller_chat_isolation_product_attachment_and_websocket(client):
    test_client, _, _, _ = client

    seller = _register_user(
        test_client, email="seller@kbtu.kz", full_name="Seller User"
    ).json()
    buyer_a = _register_user(
        test_client, email="buyer_a@nu.edu.kz", full_name="Buyer Alpha"
    ).json()
    buyer_b = _register_user(
        test_client, email="buyer_b@sdu.edu.kz", full_name="Buyer Beta"
    ).json()

    seller_h = {"Authorization": f"Bearer {seller['access_token']}"}
    buyer_a_h = {"Authorization": f"Bearer {buyer_a['access_token']}"}
    buyer_b_h = {"Authorization": f"Bearer {buyer_b['access_token']}"}

    # Seller posts a listing
    listing = test_client.post(
        "/api/listings",
        headers=seller_h,
        json={
            "title": "MacBook Air M1",
            "description": "Great condition",
            "price": 250000,
            "category_id": 2,
            "condition": "Like new",
            "status": "Active",
        },
    ).json()

    # Cannot message yourself
    self_chat = test_client.post(
        "/api/chats/start",
        headers=seller_h,
        json={"seller_id": seller["user"]["student_id"], "listing_id": listing["listing_id"]},
    )
    assert self_chat.status_code == 400

    # Buyer A starts chat with Seller from listing
    start_a = test_client.post(
        "/api/chats/start",
        headers=buyer_a_h,
        json={"seller_id": seller["user"]["student_id"], "listing_id": listing["listing_id"]},
    )
    assert start_a.status_code == 200
    conv_a = start_a.json()
    assert conv_a["listing"]["listing_id"] == listing["listing_id"]
    assert conv_a["listing"]["title"] == "MacBook Air M1"

    # Re-starting chat between same pair returns exact same conversation_id
    start_a_again = test_client.post(
        "/api/chats/start",
        headers=seller_h,
        json={"seller_id": buyer_a["user"]["student_id"]},
    )
    assert start_a_again.json()["conversation_id"] == conv_a["conversation_id"]

    # Buyer B starts a strictly separate chat with Seller
    start_b = test_client.post(
        "/api/chats/start",
        headers=buyer_b_h,
        json={"seller_id": seller["user"]["student_id"], "listing_id": listing["listing_id"]},
    )
    assert start_b.status_code == 200
    conv_b = start_b.json()
    assert conv_b["conversation_id"] != conv_a["conversation_id"]

    # Buyer A sends message referencing listing
    msg_a = test_client.post(
        f"/api/chats/{conv_a['conversation_id']}/messages",
        headers=buyer_a_h,
        json={"content": "Hi, is the MacBook still available?", "listing_id": listing["listing_id"]},
    )
    assert msg_a.status_code == 201
    msg_a_data = msg_a.json()
    assert msg_a_data["listing"]["title"] == "MacBook Air M1"
    assert float(msg_a_data["listing"]["price"]) == 250000.0

    # Buyer B sends a message in their own separate chat
    msg_b = test_client.post(
        f"/api/chats/{conv_b['conversation_id']}/messages",
        headers=buyer_b_h,
        json={"content": "Can we meet near KBTU?", "listing_id": listing["listing_id"]},
    )
    assert msg_b.status_code == 201

    # Strict isolation: Buyer B gets 403 trying to read or post in Buyer A's chat
    assert (
        test_client.get(
            f"/api/chats/{conv_a['conversation_id']}/messages", headers=buyer_b_h
        ).status_code
        == 403
    )
    assert (
        test_client.post(
            f"/api/chats/{conv_a['conversation_id']}/messages",
            headers=buyer_b_h,
            json={"content": "Intruder message"},
        ).status_code
        == 403
    )

    # Seller sees 2 separate conversations & 2 total unread messages
    seller_convs = test_client.get("/api/chats", headers=seller_h).json()
    assert len(seller_convs) == 2
    assert test_client.get("/api/chats/unread-count", headers=seller_h).json()["unread_count"] == 2

    # Seller reads Buyer A's chat -> marks incoming read -> unread drops to 1
    msgs_a = test_client.get(
        f"/api/chats/{conv_a['conversation_id']}/messages", headers=seller_h
    ).json()
    assert len(msgs_a) == 1
    assert msgs_a[0]["content"] == "Hi, is the MacBook still available?"
    assert msgs_a[0]["is_read"] is True
    assert test_client.get("/api/chats/unread-count", headers=seller_h).json()["unread_count"] == 1

    # WebSocket authenticates & receives real-time new_message broadcasts
    with test_client.websocket_connect(
        f"/api/ws/chats?token={buyer_a['access_token']}"
    ) as ws:
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}

        # Seller replies -> Buyer A receives live WS event
        reply = test_client.post(
            f"/api/chats/{conv_a['conversation_id']}/messages",
            headers=seller_h,
            json={"content": "Yes! Available today at 5pm."},
        )
        assert reply.status_code == 201
        ws_event = ws.receive_json()
        assert ws_event["type"] == "new_message"
        assert ws_event["conversation_id"] == conv_a["conversation_id"]
        assert ws_event["message"]["content"] == "Yes! Available today at 5pm."


def test_password_reset_otp_flow_and_session_revocation(client):
    test_client, _, SessionFactory, sent_emails = client

    reg = _register_user(
        test_client, email="bolat@kbtu.kz", password="OldPassword1", full_name="Bolat Dev"
    )
    assert reg.status_code == 201
    old_refresh = reg.json()["refresh_token"]

    # Unknown account gives clear 404 email error
    missing = test_client.post(
        "/api/auth/password-reset/request-code",
        json={"university_email": "nobody@kbtu.kz"},
    )
    assert missing.status_code == 404
    assert "email" in missing.json()["detail"]["field_errors"]

    # Request reset code for registered user
    req = test_client.post(
        "/api/auth/password-reset/request-code",
        json={"university_email": "bolat@kbtu.kz"},
    )
    assert req.status_code == 200
    assert req.json()["status"] == "code_sent"
    reset_email = [m for m in sent_emails if m["type"] == "reset"][-1]
    code = reset_email["code"]
    assert len(code) == 6 and code.isdigit()

    # Cooldown enforced on immediate resend
    assert (
        test_client.post(
            "/api/auth/password-reset/resend-code",
            json={"university_email": "bolat@kbtu.kz"},
        ).status_code
        == 429
    )

    # Wrong code returns remaining attempts
    bad_code = "000000" if code != "000000" else "999999"
    wrong = test_client.post(
        "/api/auth/password-reset/confirm",
        json={
            "university_email": "bolat@kbtu.kz",
            "code": bad_code,
            "new_password": "NewPassword2",
            "confirm_password": "NewPassword2",
        },
    )
    assert wrong.status_code == 400
    assert "4 attempts remaining" in wrong.json()["detail"]["field_errors"]["code"]

    # Mismatched passwords caught cleanly
    mismatch = test_client.post(
        "/api/auth/password-reset/confirm",
        json={
            "university_email": "bolat@kbtu.kz",
            "code": code,
            "new_password": "NewPassword2",
            "confirm_password": "DifferentPassword2",
        },
    )
    assert mismatch.status_code == 400
    assert "confirm_password" in mismatch.json()["detail"]["field_errors"]

    # Expire cooldown and resend fresh code
    with SessionFactory() as db:
        row = db.scalar(
            select(PasswordReset).where(
                PasswordReset.email == "bolat@kbtu.kz", PasswordReset.is_used.is_(False)
            )
        )
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=60)
        db.commit()

    resent = test_client.post(
        "/api/auth/password-reset/resend-code",
        json={"university_email": "bolat@kbtu.kz"},
    )
    assert resent.status_code == 200
    fresh_code = [m for m in sent_emails if m["type"] == "reset"][-1]["code"]

    # Confirm reset with fresh code
    done = test_client.post(
        "/api/auth/password-reset/confirm",
        json={
            "university_email": "bolat@kbtu.kz",
            "code": fresh_code,
            "new_password": "NewPassword2",
            "confirm_password": "NewPassword2",
        },
    )
    assert done.status_code == 200
    assert done.json()["status"] == "password_reset"

    # Old password fails, new password succeeds, old refresh token revoked
    assert (
        test_client.post(
            "/api/auth/login",
            json={"university_email": "bolat@kbtu.kz", "password": "OldPassword1"},
        ).status_code
        == 401
    )
    assert (
        test_client.post(
            "/api/auth/login",
            json={"university_email": "bolat@kbtu.kz", "password": "NewPassword2"},
        ).status_code
        == 200
    )
    assert (
        test_client.post(
            "/api/auth/refresh", json={"refresh_token": old_refresh}
        ).status_code
        == 401
    )


def test_legacy_four_table_schema_evolves_without_data_loss(tmp_path):
    legacy_db = tmp_path / "legacy.db"
    legacy_engine = create_engine(
        f"sqlite:///{legacy_db}", connect_args={"check_same_thread": False}
    )
    with legacy_engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE student ("
                "student_id INTEGER PRIMARY KEY, "
                "full_name VARCHAR, "
                "university_email VARCHAR UNIQUE, "
                "password_hash VARCHAR, "
                "university VARCHAR)"
            )
        )
        conn.execute(
            text("CREATE TABLE category (category_id INTEGER PRIMARY KEY, name VARCHAR)")
        )
        conn.execute(
            text(
                "INSERT INTO student (student_id, full_name, university_email, password_hash, university) "
                "VALUES (1, 'Legacy Student', 'legacy@uni.edu', 'hash', 'KBTU')"
            )
        )
        conn.execute(text("INSERT INTO category (category_id, name) VALUES (1, 'Books')"))

    Base.metadata.create_all(bind=legacy_engine)
    ensure_schema_updates(legacy_engine)

    tables = set(inspect(legacy_engine).get_table_names())
    assert {
        "email_verification",
        "conversation",
        "message",
        "user_session",
        "favorite",
        "listing_report",
    }.issubset(tables)
    student_cols = {c["name"] for c in inspect(legacy_engine).get_columns("student")}
    assert {
        "telegram_handle",
        "auth_provider",
        "keycloak_sub",
        "external_subject_id",
        "email_verified",
        "is_active",
    }.issubset(student_cols)
    with legacy_engine.connect() as conn:
        row = conn.execute(
            text("SELECT full_name FROM student WHERE student_id = 1")
        ).fetchone()
        assert row is not None and row[0] == "Legacy Student"
    legacy_engine.dispose()
