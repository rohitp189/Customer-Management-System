"""Password hashing, reset codes and input validation."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets

import bcrypt

SPECIAL_CHARACTERS = "!@#$%^&*()-_=+[]{};:,.?/"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{6,17}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")

# A fixed dummy hash so a login for an unknown user costs the same time as a real one.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def check_password(password: str, password_hash: str | None) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), (password_hash or _DUMMY_HASH).encode("utf-8")) and bool(
            password_hash
        )
    except ValueError:  # malformed hash
        return False


def password_problems(password: str) -> list[str]:
    """Return what is missing from a password (an empty list means it is strong enough)."""
    problems = []
    if len(password) < 8:
        problems.append("at least 8 characters")
    if not any(c.isdigit() for c in password):
        problems.append("a number")
    if not any(c.isupper() for c in password):
        problems.append("an uppercase letter")
    if not any(c.islower() for c in password):
        problems.append("a lowercase letter")
    if not any(c in SPECIAL_CHARACTERS for c in password):
        problems.append("a special character")
    return problems


def new_reset_code() -> str:
    """A random 6-digit code."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().encode("utf-8")).hexdigest()


def code_matches(code: str, code_hash: str) -> bool:
    return hmac.compare_digest(hash_code(code), code_hash)


def temporary_password() -> str:
    """A random password that passes the strength rules."""
    return f"Tmp-{secrets.token_urlsafe(6)}{secrets.randbelow(10)}a!"


def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email.strip()))


def valid_phone(phone: str) -> bool:
    return bool(PHONE_RE.match(phone.strip()))


def valid_username(username: str) -> bool:
    return bool(USERNAME_RE.match(username.strip()))
