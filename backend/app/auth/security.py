"""Prototype-level JWT, brute-force lockout, and per-IP rate limiting controls."""

from datetime import datetime, timedelta, timezone
import os
import secrets
import time

import jwt

from backend.app import config

_DISALLOWED_DEFAULT_SECRETS = {
    "",
    "changeme",
    "secret",
    "default",
    "jwt-secret",
    "your-secret-key",
    "replace-me",
}

_DEV_EPHEMERAL_SECRET: str | None = None

# In-memory brute-force lockout and per-IP rate limit trackers (prototype-level only)
_FAILED_ATTEMPTS: dict[str, list[float]] = {}
_LOCKED_UNTIL: dict[str, float] = {}
_RATE_BUCKETS: dict[tuple[str, str], list[float]] = {}


class TokenExpiredError(Exception):
    """Raised when a JWT has passed its expiration timestamp."""


class InvalidTokenError(Exception):
    """Raised when a JWT is missing, malformed, or fails signature verification."""


def clear_security_state() -> None:
    """Reset in-memory lockout and rate-limit buckets (used in tests)."""
    _FAILED_ATTEMPTS.clear()
    _LOCKED_UNTIL.clear()
    _RATE_BUCKETS.clear()


def get_jwt_secret() -> str:
    """
    Resolve the JWT signing key from JWT_SECRET.
    Refuses missing or weak default secrets unless DEBUG mode is enabled.
    """
    global _DEV_EPHEMERAL_SECRET
    secret = os.environ.get("JWT_SECRET", "").strip()
    if secret.lower() not in _DISALLOWED_DEFAULT_SECRETS:
        return secret

    if config.is_debug_mode():
        if _DEV_EPHEMERAL_SECRET is None:
            _DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(32)
        return _DEV_EPHEMERAL_SECRET

    raise RuntimeError(
        "JWT_SECRET is not set. For local use run: python scripts/setup_local_env.py   "
        "For deployment set JWT_SECRET as a secret."
    )


def create_access_token(user: dict, expires_minutes: int | None = None) -> str:
    """Issue a short-lived HS256 JWT for an authenticated user."""
    secret = get_jwt_secret()
    ttl_minutes = (
        expires_minutes
        if expires_minutes is not None
        else int(os.environ.get("JWT_EXPIRE_MINUTES", str(config.JWT_EXPIRE_MINUTES)))
    )
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user["username"],
        "role": user["role"],
        "institution_id": user.get("institution_id"),
        "iat": now,
        "exp": now + timedelta(minutes=ttl_minutes),
    }
    return jwt.encode(payload, secret, algorithm=config.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Validate and decode a Bearer JWT, distinguishing expiry from other failures."""
    secret = get_jwt_secret()
    try:
        return jwt.decode(token, secret, algorithms=[config.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError("Authentication token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid authentication token.") from exc


def is_user_locked(username: str, now: float | None = None) -> bool:
    """Return True if the username is currently within a failed-login lockout window."""
    ts = now if now is not None else time.monotonic()
    until = _LOCKED_UNTIL.get(username, 0.0)
    if ts < until:
        return True
    if username in _LOCKED_UNTIL:
        _LOCKED_UNTIL.pop(username, None)
    return False


def record_failed_login(username: str, now: float | None = None) -> bool:
    """
    Record a failed login attempt for `username`.
    Locks the username for 10 minutes after 5 failures in a 10-minute window.
    Returns True if this failure triggered a lockout.
    """
    ts = now if now is not None else time.monotonic()
    window = config.AUTH_LOCKOUT_SECONDS
    recent = [t for t in _FAILED_ATTEMPTS.get(username, []) if ts - t <= window]
    recent.append(ts)
    _FAILED_ATTEMPTS[username] = recent

    if len(recent) >= config.AUTH_MAX_FAILED_ATTEMPTS:
        _LOCKED_UNTIL[username] = ts + window
        _FAILED_ATTEMPTS[username] = []
        return True
    return False


def clear_failed_logins(username: str) -> None:
    """Clear failed login counters after a successful authentication."""
    _FAILED_ATTEMPTS.pop(username, None)
    _LOCKED_UNTIL.pop(username, None)


def check_rate_limit(route_path: str, client_ip: str, now: float | None = None) -> bool:
    """
    Simple in-memory sliding-window per-IP rate limit check (prototype-level).
    Returns True if allowed, False if the limit for `route_path` is exceeded.
    """
    limit = config.RATE_LIMIT_MAX_REQUESTS.get(route_path)
    if not limit:
        return True

    ts = now if now is not None else time.monotonic()
    window = config.RATE_LIMIT_WINDOW_SECONDS
    key = (route_path, client_ip)
    recent = [t for t in _RATE_BUCKETS.get(key, []) if ts - t <= window]
    if len(recent) >= limit:
        _RATE_BUCKETS[key] = recent
        return False

    recent.append(ts)
    _RATE_BUCKETS[key] = recent
    return True
