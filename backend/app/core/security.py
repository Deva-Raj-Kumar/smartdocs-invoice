"""Security helpers for password hashing and safe storage paths."""

import hashlib
import hmac
import secrets
from pathlib import Path


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a per-user random salt."""
    salt = secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        200_000,
    ).hex()
    return f"pbkdf2_sha256$200000${salt}${derived}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algorithm, iterations_str, salt, expected_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
    except ValueError:
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(derived, expected_hex)


def resolve_safe_upload_path(upload_dir: Path, stored_filename: str) -> Path:
    """Resolve a stored filename strictly inside upload_dir, blocking path traversal."""
    base = upload_dir.resolve()
    candidate = (base / Path(stored_filename).name).resolve()
    if candidate.parent != base:
        raise ValueError("Invalid file path outside upload directory.")
    return candidate
