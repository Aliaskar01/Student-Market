import difflib
import re
from typing import Optional

from app.config import settings

EMAIL_REGEX = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$"
)

RECOGNIZED_UNIVERSITY_DOMAINS: tuple[str, ...] = (
    "kbtu.kz",
    "nu.edu.kz",
    "sdu.edu.kz",
    "kaznu.kz",
    "satbayev.university",
    "iitu.edu.kz",
    "astanait.edu.kz",
    "narxoz.kz",
    "kimep.kz",
    "kimap.kz",
)

RECOGNIZED_DOMAIN_SUFFIXES: tuple[str, ...] = (
    ".edu",
    ".edu.kz",
)

COMMON_DOMAIN_TYPOS: dict[str, str] = {
    "kbta.kz": "kbtu.kz",
    "kbtu.kx": "kbtu.kz",
    "kbtu.com": "kbtu.kz",
    "kbtu.ru": "kbtu.kz",
    "kbt.kz": "kbtu.kz",
    "ktbu.kz": "kbtu.kz",
    "kbti.kz": "kbtu.kz",
    "nu.kz": "nu.edu.kz",
    "nu.edu.kx": "nu.edu.kz",
    "sdu.kz": "sdu.edu.kz",
    "sdu.edu.kx": "sdu.edu.kz",
    "kaznu.edu": "kaznu.kz",
    "kazny.kz": "kaznu.kz",
    "iitu.kz": "iitu.edu.kz",
    "iitu.edu.kx": "iitu.edu.kz",
    "astanait.kz": "astanait.edu.kz",
    "satbaev.university": "satbayev.university",
    "satbayev.kz": "satbayev.university",
    "narhoz.kz": "narxoz.kz",
    "kimep.edu.kz": "kimep.kz",
}

PERSONAL_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "mail.ru",
        "inbox.ru",
        "bk.ru",
        "list.ru",
        "yandex.ru",
        "yandex.kz",
        "ya.ru",
        "yahoo.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "rambler.ru",
    }
)


def normalize_email(email: str) -> str:
    """Normalize an email address by stripping whitespace and lowercasing."""
    return (email or "").strip().lower()


def _get_allowed_rules() -> tuple[list[str], list[str]]:
    """Return (exact_domains, suffixes) combining built-in university rules with env overrides."""
    exact_domains = list(RECOGNIZED_UNIVERSITY_DOMAINS)
    suffixes = list(RECOGNIZED_DOMAIN_SUFFIXES)

    extra_raw = settings.ALLOWED_EMAIL_DOMAINS.strip()
    if extra_raw:
        for item in extra_raw.split(","):
            rule = item.strip().lower()
            if not rule:
                continue
            if rule.startswith("."):
                if rule not in suffixes:
                    suffixes.append(rule)
            else:
                cleaned = rule.lstrip("@")
                if cleaned not in exact_domains:
                    exact_domains.append(cleaned)
    return exact_domains, suffixes


def _suggest_university_domain(domain: str, exact_domains: list[str]) -> Optional[str]:
    if domain in COMMON_DOMAIN_TYPOS:
        return COMMON_DOMAIN_TYPOS[domain]
    matches = difflib.get_close_matches(domain, exact_domains, n=1, cutoff=0.72)
    return matches[0] if matches else None


def validate_registration_email(email: str) -> str:
    """Validate that an email is syntactically valid and belongs to an approved university domain."""
    normalized = normalize_email(email)
    if not normalized:
        raise ValueError(
            "Please enter your university email address (e.g., name@kbtu.kz or name@nu.edu.kz)."
        )
    if len(normalized) > 255 or "@" not in normalized or not EMAIL_REGEX.match(normalized):
        raise ValueError(
            "Please enter a valid university email address (e.g., name@kbtu.kz or name@nu.edu.kz)."
        )

    domain = normalized.split("@", 1)[1]
    exact_domains, suffixes = _get_allowed_rules()

    is_allowed = any(
        domain == d or domain.endswith(f".{d}") for d in exact_domains
    ) or any(domain.endswith(suf) for suf in suffixes)

    if not is_allowed:
        if domain in PERSONAL_EMAIL_DOMAINS:
            raise ValueError(
                f"Personal email domain (@{domain}) is not accepted. "
                "Please use an official university student email "
                "(e.g., name@kbtu.kz, name@nu.edu.kz, or .edu.kz)."
            )

        suggestion = _suggest_university_domain(domain, exact_domains)
        if suggestion:
            raise ValueError(
                f"Invalid university email domain (@{domain}). "
                f"Did you mean @{suggestion}? "
                "Please use an official student email (e.g., name@kbtu.kz, name@nu.edu.kz, or .edu.kz)."
            )

        raise ValueError(
            f"Invalid university email domain (@{domain}). "
            "Please use an official student email (e.g., name@kbtu.kz, name@nu.edu.kz, or .edu.kz)."
        )

    return normalized


def validate_password_strength(password: str) -> str:
    """Validate password strength for registration and password changes."""
    if not password:
        raise ValueError("Please enter a password.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 characters.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include at least one letter and one number.")
    return password


def normalize_telegram_handle(handle: str | None) -> str | None:
    """Clean up optional Telegram username (strips leading @ and whitespace)."""
    if handle is None:
        return None
    cleaned = handle.strip()
    if not cleaned:
        return None
    if cleaned.startswith("https://t.me/"):
        cleaned = cleaned.removeprefix("https://t.me/")
    if cleaned.startswith("@"):
        cleaned = cleaned[1:]
    if not re.match(r"^[A-Za-z0-9_]{3,64}$", cleaned):
        raise ValueError(
            "Telegram handle must be 3–64 characters using only letters, numbers, or underscores."
        )
    return f"@{cleaned}"


def validate_registration_fields(
    *,
    full_name: str,
    university_email: str,
    university: str,
    password: str,
    confirm_password: Optional[str] = None,
    require_confirm_password: bool = True,
    telegram_handle: Optional[str] = None,
) -> tuple[dict[str, Optional[str]], dict[str, str]]:
    """Validate all registration form inputs and return (cleaned_data, field_errors)."""
    field_errors: dict[str, str] = {}
    cleaned: dict[str, Optional[str]] = {}

    stripped_name = (full_name or "").strip()
    if len(stripped_name) < 2:
        field_errors["full_name"] = "Please enter your full name (at least 2 characters)."
    elif len(stripped_name) > 150:
        field_errors["full_name"] = "Full name must be 150 characters or fewer."
    else:
        cleaned["full_name"] = stripped_name

    stripped_uni = (university or "").strip()
    if len(stripped_uni) < 2:
        field_errors["university"] = (
            "Please enter your university name (e.g., KBTU or Nazarbayev University)."
        )
    elif len(stripped_uni) > 200:
        field_errors["university"] = "University name must be 200 characters or fewer."
    else:
        cleaned["university"] = stripped_uni

    try:
        cleaned["email"] = validate_registration_email(university_email)
    except ValueError as exc:
        field_errors["email"] = str(exc)

    try:
        cleaned["password"] = validate_password_strength(password or "")
    except ValueError as exc:
        field_errors["password"] = str(exc)

    if require_confirm_password or confirm_password is not None:
        if not confirm_password:
            field_errors["confirm_password"] = "Please confirm your password."
        elif password != confirm_password:
            field_errors["confirm_password"] = (
                "Passwords do not match. Please enter the same password in both fields."
            )

    try:
        cleaned["telegram_handle"] = normalize_telegram_handle(telegram_handle)
    except ValueError as exc:
        field_errors["telegram_handle"] = str(exc)

    return cleaned, field_errors
