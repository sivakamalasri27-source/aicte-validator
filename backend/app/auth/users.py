"""Prototype-level file-backed user store and Argon2 password hashing."""

import json
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from backend.app import config

ALLOWED_ROLES = ("admin", "officer", "institution")

_PASSWORD_HASHER = PasswordHasher()


def _resolve_users_path(users_path: Path | None) -> Path:
    return Path(users_path) if users_path is not None else Path(config.USERS_FILE_PATH)


def hash_password(password: str) -> str:
    """Hash a plaintext password using argon2-cffi (never store plaintext passwords)."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2 hash safely."""
    if not password or not password_hash:
        return False
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def sanitize_user(user: dict) -> dict:
    """Return user fields safe for API responses (strips password_hash)."""
    return {
        "username": user["username"],
        "role": user["role"],
        "institution_id": user.get("institution_id"),
        "active": bool(user.get("active", True)),
    }


def load_users(users_path: Path | None = None) -> list[dict]:
    """Load user records from data/users.json."""
    path = _resolve_users_path(users_path)
    if not path.is_file():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        return []
    return raw


def save_users(users: list[dict], users_path: Path | None = None) -> None:
    """Persist user records cleanly to JSON."""
    path = _resolve_users_path(users_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(users, indent=2) + "\n", encoding="utf-8")


def get_user(username: str, users_path: Path | None = None) -> dict | None:
    """Look up a single user record by exact username."""
    for user in load_users(users_path=users_path):
        if user.get("username") == username:
            return user
    return None


def list_public_users(users_path: Path | None = None) -> list[dict]:
    """Return all users without password hashes."""
    return [sanitize_user(u) for u in load_users(users_path=users_path)]
