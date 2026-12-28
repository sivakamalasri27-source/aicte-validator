import os
from pathlib import Path
import tempfile

import pytest

# Prevent pytest startup imports from reading a real developer .env file
os.environ.setdefault(
    "AICTE_ENV_FILE",
    str(Path(tempfile.gettempdir()) / "aicte_validator_pytest_nonexistent.env"),
)

from backend.app import config
from backend.app import main as main_module
from backend.app.agent import graph as agent_graph
from backend.app.alerts import alerts as alerts_module
from backend.app.auth import security as security_module
from backend.app.auth import users as users_module
from backend.app.core import ocr as ocr_module
from backend.app.validation import engine as engine_module
from backend.app.verification import service as verification_service

# Pre-hash test accounts once per test session so every test runs quickly against tmp_path users.json
_TEST_PASSWORD = "Test-Only-Password-99!"
_PREHASHED_TEST_USERS = [
    {
        "username": "admin1",
        "password_hash": users_module.hash_password(_TEST_PASSWORD),
        "role": "admin",
        "institution_id": None,
        "active": True,
    },
    {
        "username": "officer1",
        "password_hash": users_module.hash_password(_TEST_PASSWORD),
        "role": "officer",
        "institution_id": None,
        "active": True,
    },
    {
        "username": "inst_syn0001",
        "password_hash": users_module.hash_password(_TEST_PASSWORD),
        "role": "institution",
        "institution_id": "SYN-0001",
        "active": True,
    },
    {
        "username": "inst_syn0006",
        "password_hash": users_module.hash_password(_TEST_PASSWORD),
        "role": "institution",
        "institution_id": "SYN-0006",
        "active": True,
    },
]


def auth_headers(
    role: str = "officer",
    username: str | None = None,
    institution_id: str | None = None,
) -> dict[str, str]:
    """Build Bearer Authorization headers for authenticated API tests."""
    resolved_user = username or {
        "admin": "admin1",
        "officer": "officer1",
        "institution": "inst_syn0001",
    }.get(role, "officer1")
    token = security_module.create_access_token(
        {
            "username": resolved_user,
            "role": role,
            "institution_id": institution_id,
        }
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def _isolate_data_paths_and_caches(tmp_path, monkeypatch):
    """Redirect alerts, audit, reviews, users, uploads, OCR cache, and .env paths to tmp_path."""
    monkeypatch.setenv("AICTE_ENV_FILE", str(tmp_path / "nonexistent.env"))
    monkeypatch.setenv("JWT_SECRET", "pytest-ephemeral-signing-key-32-bytes")
    monkeypatch.setattr(config, "ALERTS_LOG_PATH", tmp_path / "alerts.jsonl")
    monkeypatch.setattr(alerts_module, "ALERTS_LOG_PATH", tmp_path / "alerts.jsonl")
    monkeypatch.setattr(config, "AUDIT_LOG_PATH", tmp_path / "audit_log.jsonl")
    monkeypatch.setattr(config, "REVIEWS_LOG_PATH", tmp_path / "reviews.jsonl")
    monkeypatch.setattr(config, "USERS_FILE_PATH", tmp_path / "users.json")
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(main_module, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(config, "OCR_CACHE_DIR", tmp_path / "ocr_cache")

    users_module.save_users(_PREHASHED_TEST_USERS, users_path=tmp_path / "users.json")

    security_module.clear_security_state()
    main_module._APPLICATIONS_CACHE.clear()
    ocr_module.clear_ocr_cache()
    engine_module.clear_validation_cache()
    verification_service.clear_verification_cache()
    agent_graph.clear_agent_memory()
    yield
    security_module.clear_security_state()
    main_module._APPLICATIONS_CACHE.clear()
    ocr_module.clear_ocr_cache()
    engine_module.clear_validation_cache()
    verification_service.clear_verification_cache()
    agent_graph.clear_agent_memory()
