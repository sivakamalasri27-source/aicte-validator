import os

import httpx

DEFAULT_TIMEOUT = 30.0
_AUTH_TOKEN: str | None = None


def set_auth_token(token: str | None) -> None:
    """Set the Bearer JWT sent on subsequent API client requests."""
    global _AUTH_TOKEN
    _AUTH_TOKEN = token


def get_base_url() -> str:
    """Read backend base URL from environment variable API_BASE_URL."""
    return os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def _request(
    method: str,
    path: str,
    params: dict | None = None,
    json_body: dict | None = None,
    files: dict | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[dict | None, str | None]:
    """Execute an HTTP request and return (data, friendly_error_message)."""
    url = f"{get_base_url()}{path}"
    headers = {"Authorization": f"Bearer {_AUTH_TOKEN}"} if _AUTH_TOKEN else None
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.request(
                method=method,
                url=url,
                params=params,
                json=json_body,
                files=files,
                headers=headers,
            )
    except httpx.TimeoutException:
        return None, f"Request timed out after {int(timeout)}s calling {method} {path}."
    except httpx.RequestError as exc:
        return None, f"Could not reach API endpoint {method} {path}: {exc}"

    if resp.status_code >= 400:
        detail = ""
        try:
            payload = resp.json()
            detail = payload.get("detail") or str(payload)
        except Exception:
            detail = resp.text.strip()
        if resp.status_code == 401 and path != "/auth/login":
            return None, f"SESSION_EXPIRED: {detail}"
        return None, f"API error {resp.status_code} on {method} {path}: {detail}"

    try:
        return resp.json(), None
    except ValueError:
        return None, f"Invalid JSON response from {method} {path}."


def get_health() -> tuple[dict | None, str | None]:
    return _request("GET", "/health", timeout=5.0)


def login(username: str, password: str) -> tuple[dict | None, str | None]:
    return _request(
        "POST",
        "/auth/login",
        json_body={"username": username, "password": password},
    )


def get_me() -> tuple[dict | None, str | None]:
    return _request("GET", "/auth/me")


def get_admin_users() -> tuple[dict | None, str | None]:
    return _request("GET", "/admin/users")


def get_applications(
    dataset: str,
    reference_date: str,
    refresh: bool = False,
) -> tuple[dict | None, str | None]:
    return _request(
        "GET",
        "/applications",
        params={
            "dataset": dataset,
            "reference_date": reference_date,
            "refresh": str(refresh).lower(),
        },
    )


def extract_application(
    institution_id: str,
    dataset: str = "clean",
) -> tuple[dict | None, str | None]:
    return _request(
        "GET",
        f"/applications/{institution_id}/extract",
        params={"dataset": dataset},
    )


def validate_application(
    institution_id: str,
    dataset: str,
    reference_date: str,
    verify: bool = False,
) -> tuple[dict | None, str | None]:
    return _request(
        "GET",
        f"/applications/{institution_id}/validate",
        params={
            "dataset": dataset,
            "reference_date": reference_date,
            "verify": str(verify).lower(),
        },
    )


def verify_application(
    institution_id: str,
    dataset: str,
    reference_date: str,
) -> tuple[dict | None, str | None]:
    return _request(
        "GET",
        f"/applications/{institution_id}/verify",
        params={
            "dataset": dataset,
            "reference_date": reference_date,
        },
    )


def get_reviews(institution_id: str | None = None) -> tuple[dict | None, str | None]:
    params = {"institution_id": institution_id} if institution_id else None
    return _request("GET", "/reviews", params=params)


def post_review(
    institution_id: str,
    decision: str,
    reviewer: str = "",
    comment: str = "",
    finding_id: str | None = None,
    rule_id: str | None = None,
    document_id: str | None = None,
) -> tuple[dict | None, str | None]:
    return _request(
        "POST",
        "/reviews",
        json_body={
            "institution_id": institution_id,
            "finding_id": finding_id,
            "rule_id": rule_id,
            "document_id": document_id,
            "decision": decision,
            "comment": comment,
            "reviewer": reviewer,
        },
    )


def get_alerts(
    institution_id: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    dataset: str | None = None,
    reference_date: str | None = None,
) -> tuple[dict | None, str | None]:
    params = {}
    if institution_id:
        params["institution_id"] = institution_id
    if status and status != "all":
        params["status"] = status
    if severity and severity != "all":
        params["severity"] = severity
    if dataset:
        params["dataset"] = dataset
    if reference_date:
        params["reference_date"] = reference_date
    return _request("GET", "/alerts", params=params or None)


def get_alerts_summary(
    dataset: str | None = None,
    reference_date: str | None = None,
    status: str | None = None,
) -> tuple[dict | None, str | None]:
    params = {}
    if dataset:
        params["dataset"] = dataset
    if reference_date:
        params["reference_date"] = reference_date
    if status and status != "all":
        params["status"] = status
    return _request("GET", "/alerts/summary", params=params or None)


def resolve_alert(alert_id: str) -> tuple[dict | None, str | None]:
    return _request("POST", f"/alerts/{alert_id}/resolve")


def generate_alerts(dataset: str, reference_date: str) -> tuple[dict | None, str | None]:
    return _request(
        "POST",
        "/alerts/generate",
        params={"dataset": dataset, "reference_date": reference_date},
    )


def get_audit(
    institution_id: str | None = None,
    limit: int = 50,
) -> tuple[dict | None, str | None]:
    params: dict = {"limit": limit}
    if institution_id:
        params["institution_id"] = institution_id
    return _request("GET", "/audit", params=params)


def get_rag_status() -> tuple[dict | None, str | None]:
    return _request("GET", "/rag/status")


def ask_rag(
    question: str,
    mode: str = "extractive",
    retriever: str = "hybrid",
) -> tuple[dict | None, str | None]:
    return _request(
        "POST",
        "/rag/ask",
        json_body={
            "question": question,
            "mode": mode,
            "retriever": retriever,
        },
    )


def extract_uploaded_pdf(
    filename: str,
    file_bytes: bytes,
) -> tuple[dict | None, str | None]:
    return _request(
        "POST",
        "/extract",
        files={"file": (filename, file_bytes, "application/pdf")},
    )


def chat_agent(
    institution_id: str,
    question: str,
    dataset: str = "clean",
    reference_date: str | None = None,
) -> tuple[dict | None, str | None]:
    payload: dict = {
        "institution_id": institution_id,
        "question": question,
        "dataset": dataset,
    }
    if reference_date:
        payload["reference_date"] = reference_date
    return _request("POST", "/agent/chat", json_body=payload)
