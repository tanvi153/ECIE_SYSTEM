"""
Cryptographic & Session Security Utilities for E-CIE.

Uses `bcrypt` for salted password hashing and `secrets.token_urlsafe` + SHA-256
for opaque revocable server-side session tokens (raw tokens are never stored in DB).
"""

import hashlib
import secrets

import bcrypt

MAX_BCRYPT_BYTES = 72


def hash_password(plain_password: str) -> str:
    """Hashes a plaintext password with bcrypt and a fresh random salt."""
    raw = plain_password.encode("utf-8")
    if len(raw) == 0:
        raise ValueError("Password cannot be empty.")
    if len(raw) > MAX_BCRYPT_BYTES:
        raise ValueError(f"Password must not exceed {MAX_BCRYPT_BYTES} UTF-8 bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verifies a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    raw = plain_password.encode("utf-8")
    if len(raw) > MAX_BCRYPT_BYTES:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except ValueError:
        return False


def generate_session_token() -> str:
    """Generates a cryptographically secure 256-bit opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    """Returns the hex SHA-256 digest of a raw session token for DB lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
