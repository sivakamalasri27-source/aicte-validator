"""Reusable role-based access control dependency for FastAPI routes (prototype-level)."""

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.audit.logger import log_security_event
from backend.app.auth.security import (
    InvalidTokenError,
    TokenExpiredError,
    decode_access_token,
)
from backend.app.auth.users import get_user, sanitize_user

_bearer_scheme = HTTPBearer(auto_error=False)


def client_ip_from_request(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def require_roles(*allowed_roles: str) -> Callable:
    """
    Build a reusable FastAPI dependency requiring a valid Bearer JWT and one of `allowed_roles`.
    Logs 401 and 403 outcomes to the audit log.
    """

    def _dependency(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    ) -> dict:
        ip = client_ip_from_request(request)
        if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
            log_security_event(
                "UNAUTHORIZED_401",
                outcome="401",
                ip=ip,
                details={"path": request.url.path, "reason": "missing_token"},
            )
            raise HTTPException(
                status_code=401,
                detail="Not authenticated.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = credentials.credentials
        try:
            claims = decode_access_token(token)
        except TokenExpiredError as exc:
            log_security_event(
                "UNAUTHORIZED_401",
                outcome="401",
                ip=ip,
                details={"path": request.url.path, "reason": "token_expired"},
            )
            raise HTTPException(
                status_code=401,
                detail=str(exc),
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        except InvalidTokenError as exc:
            log_security_event(
                "UNAUTHORIZED_401",
                outcome="401",
                ip=ip,
                details={"path": request.url.path, "reason": "invalid_token"},
            )
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token.",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

        username = claims.get("sub", "")
        user = get_user(username)
        if user is None or not user.get("active", True):
            log_security_event(
                "UNAUTHORIZED_401",
                outcome="401",
                username=username or None,
                ip=ip,
                details={"path": request.url.path, "reason": "inactive_or_unknown_user"},
            )
            raise HTTPException(
                status_code=401,
                detail="Invalid or inactive user credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        safe_user = sanitize_user(user)
        request.state.authenticated = True

        if allowed_roles and safe_user["role"] not in allowed_roles:
            log_security_event(
                "FORBIDDEN_403",
                outcome="403",
                username=safe_user["username"],
                role=safe_user["role"],
                ip=ip,
                details={"path": request.url.path, "required_roles": list(allowed_roles)},
            )
            raise HTTPException(status_code=403, detail="Insufficient permissions.")

        return safe_user

    return _dependency


def enforce_institution_scope(
    current_user: dict,
    institution_id: str,
    request: Request | None = None,
) -> None:
    """
    Restrict institution users strictly to their linked institution_id.
    Returns 404 (not 403) on mismatch so other institutions' existence is not leaked.
    """
    if current_user.get("role") != "institution":
        return

    own_id = (current_user.get("institution_id") or "").strip().upper()
    if institution_id.strip().upper() != own_id:
        ip = client_ip_from_request(request) if request is not None else None
        log_security_event(
            "TENANT_SCOPE_DENIED",
            outcome="404",
            username=current_user.get("username"),
            role=current_user.get("role"),
            ip=ip,
            institution_id=institution_id,
            details={"path": request.url.path if request is not None else None},
        )
        raise HTTPException(status_code=404, detail="Not found.")
