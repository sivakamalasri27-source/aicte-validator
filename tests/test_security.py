import json
import os
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pymupdf
import pytest

from backend.app import config as config_module
from backend.app import main as main_module
from backend.app.audit import logger as audit_logger
from backend.app.auth import security as security_module
from backend.app.auth import users as users_module
from scripts.create_demo_users import create_demo_users
from scripts.purge_uploads import purge_old_uploads
from scripts.setup_local_env import DEMO_PASSWORD_KEYS, setup_local_env
from tests.conftest import _TEST_PASSWORD, auth_headers

client = TestClient(main_module.app)


def _valid_pdf_bytes(text: str = "AICTE Test Document Content", pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"{text} page {i + 1}")
    raw = doc.tobytes()
    doc.close()
    return raw


def _setup_tiny_datasets(tmp_path: Path, monkeypatch) -> Path:
    clean_dir = tmp_path / "mini_clean"
    for inst_id, name, valid_until in (
        ("SYN-0001", "Aurora Valley Institute of Technology", "29/05/2027"),
        ("SYN-0006", "Falcon Crest Institute of Management", "08/05/2026"),
    ):
        num = inst_id.split("-")[1]
        folder = clean_dir / inst_id
        folder.mkdir(parents=True, exist_ok=True)
        for fname, lines in (
            (
                "affidavit.pdf",
                [f"Institution Name: {name}", f"Institution ID: {inst_id}", "Document Date: 15/05/2026", f"Reference No: AFF-2026-{num}"],
            ),
            (
                "land_document.pdf",
                [f"Institution Name: {name}", f"Institution ID: {inst_id}", "Document Date: 20/05/2026", "Land Area: 3.5 acres", f"Reference No: LND-2026-{num}"],
            ),
            (
                "building_cert.pdf",
                [f"Institution Name: {name}", f"Institution ID: {inst_id}", "Document Date: 10/06/2026", f"Reference No: BLD-2026-{num}"],
            ),
            (
                "fire_noc.pdf",
                [f"Institution Name: {name}", f"Institution ID: {inst_id}", "Document Date: 02/05/2026", f"Valid Until: {valid_until}", f"Reference No: FIR-2026-{num}"],
            ),
        ):
            doc = pymupdf.open()
            page = doc.new_page()
            y = 72
            for ln in lines:
                page.insert_text((72, y), ln)
                y += 18
            doc.save(folder / fname)
            doc.close()

    monkeypatch.setattr(
        config_module,
        "DATASET_DIRS",
        {"clean": clean_dir, "noisy": clean_dir, "holdout": clean_dir},
    )
    return clean_dir


def test_jwt_secret_required_outside_debug(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("DEBUG", "false")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        security_module.get_jwt_secret()

    # Default placeholder secrets are also rejected
    monkeypatch.setenv("JWT_SECRET", "changeme")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        security_module.get_jwt_secret()

    # Test startup refusal via FastAPI lifespan
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        with TestClient(main_module.app):
            pass

    # DEBUG=true permits startup with ephemeral per-process dev key
    monkeypatch.setenv("DEBUG", "true")
    with TestClient(main_module.app) as dbg_client:
        assert dbg_client.get("/health").status_code == 200


def test_demo_users_script_hashes_passwords_no_plaintext(tmp_path):
    users_file = tmp_path / "demo_users.json"
    records = create_demo_users(users_path=users_file)
    assert len(records) == 6
    raw_text = users_file.read_text(encoding="utf-8")
    parsed = json.loads(raw_text)
    roles = {u["role"] for u in parsed}
    assert roles == {"admin", "officer", "institution"}
    inst_ids = {u["institution_id"] for u in parsed if u["role"] == "institution"}
    assert inst_ids == {"SYN-0001", "SYN-0006", "SYN-0016"}
    for u in parsed:
        assert u["password_hash"].startswith("$argon2")
        assert "password" not in {k for k in u if k != "password_hash"}


def test_login_lockout_and_token_expiry():
    # Successful login returns JWT and sanitized user
    ok_resp = client.post(
        "/auth/login",
        json={"username": "officer1", "password": _TEST_PASSWORD},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert "access_token" in body
    assert body["user"]["username"] == "officer1"
    assert "password_hash" not in body["user"]
    assert "password" not in body["user"]

    # Wrong password uses generic error and locks after 5 failures
    for _ in range(5):
        bad = client.post("/auth/login", json={"username": "officer1", "password": "wrong"})
        assert bad.status_code == 401
        assert bad.json()["detail"] == "Invalid username or password"

    # 6th attempt even with CORRECT password stays locked with same generic message
    locked = client.post("/auth/login", json={"username": "officer1", "password": _TEST_PASSWORD})
    assert locked.status_code == 401
    assert locked.json()["detail"] == "Invalid username or password"

    # Expired token rejected with 401
    expired_token = security_module.create_access_token(
        {"username": "officer1", "role": "officer", "institution_id": None},
        expires_minutes=-1,
    )
    me_resp = client.get("/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert me_resp.status_code == 401
    assert "expired" in me_resp.json()["detail"].lower()


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/auth/me"),
        ("GET", "/admin/users"),
        ("POST", "/upload"),
        ("POST", "/extract"),
        ("GET", "/applications"),
        ("GET", "/applications/SYN-0001/extract"),
        ("GET", "/applications/SYN-0001/validate"),
        ("GET", "/applications/SYN-0001/verify"),
        ("GET", "/alerts"),
        ("GET", "/alerts/summary"),
        ("POST", "/alerts/generate"),
        ("POST", "/alerts/abc123/resolve"),
        ("GET", "/reviews"),
        ("POST", "/reviews"),
        ("GET", "/audit"),
        ("POST", "/rag/ask"),
        ("POST", "/rag/reindex"),
        ("POST", "/agent/chat"),
    ],
)
def test_all_protected_endpoints_return_401_without_token(method, path):
    resp = client.request(method, path)
    assert resp.status_code == 401


def test_role_matrix_and_institution_isolation(tmp_path, monkeypatch):
    _setup_tiny_datasets(tmp_path, monkeypatch)
    monkeypatch.setattr(main_module, "ingest_handbook", lambda: {"status": "ok", "chunks": 0})

    inst_headers = auth_headers("institution", username="inst_syn0001", institution_id="SYN-0001")
    officer_headers = auth_headers("officer", username="officer1")
    admin_headers = auth_headers("admin", username="admin1")

    # /health is public; /docs & /openapi.json are gated behind DEBUG
    assert client.get("/health").status_code == 200
    monkeypatch.setenv("DEBUG", "false")
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    monkeypatch.setenv("DEBUG", "true")
    assert client.get("/openapi.json").status_code == 200

    # Institution user: own SYN-0001 allowed; another institution gets 404 (not 403)
    assert client.get("/applications/SYN-0001/extract?dataset=clean", headers=inst_headers).status_code == 200
    assert client.get("/applications/SYN-0001/validate?dataset=clean", headers=inst_headers).status_code == 200
    assert client.get("/applications/SYN-0001/verify?dataset=clean", headers=inst_headers).status_code == 200
    assert client.get("/alerts", headers=inst_headers).status_code == 200
    assert client.get("/alerts?institution_id=SYN-0001", headers=inst_headers).status_code == 200
    assert client.get("/reviews", headers=inst_headers).status_code == 200
    assert client.get("/reviews?institution_id=SYN-0001", headers=inst_headers).status_code == 200

    assert client.get("/applications/SYN-0006/extract?dataset=clean", headers=inst_headers).status_code == 404
    assert client.get("/applications/SYN-0006/validate?dataset=clean", headers=inst_headers).status_code == 404
    assert client.get("/applications/SYN-0006/verify?dataset=clean", headers=inst_headers).status_code == 404
    assert client.get("/alerts?institution_id=SYN-0006", headers=inst_headers).status_code == 404
    assert client.get("/reviews?institution_id=SYN-0006", headers=inst_headers).status_code == 404

    # Institution user gets 403 on officer/admin endpoints
    assert client.get("/applications?dataset=clean", headers=inst_headers).status_code == 403
    assert client.get("/alerts/summary", headers=inst_headers).status_code == 403
    assert client.post("/alerts/generate?dataset=clean", headers=inst_headers).status_code == 403
    assert client.post("/alerts/missingid/resolve", headers=inst_headers).status_code == 403
    assert client.post("/reviews", headers=inst_headers, json={
        "institution_id": "SYN-0001",
        "rule_id": "MISSING_DOCUMENT",
        "decision": "dismissed",
    }).status_code == 403
    assert client.get("/audit", headers=inst_headers).status_code == 403
    assert client.post("/rag/reindex", headers=inst_headers).status_code == 403
    assert client.get("/admin/users", headers=inst_headers).status_code == 403

    # Officer gets 200 on officer endpoints and 403 on admin endpoints + /rag/reindex
    assert client.get("/applications?dataset=clean", headers=officer_headers).status_code == 200
    assert client.get("/audit", headers=officer_headers).status_code == 200
    assert client.post("/rag/reindex", headers=officer_headers).status_code == 403
    assert client.get("/admin/users", headers=officer_headers).status_code == 403

    # Admin accesses /admin/users (no password hashes exposed) and /rag/reindex
    users_resp = client.get("/admin/users", headers=admin_headers)
    assert users_resp.status_code == 200
    for u in users_resp.json()["users"]:
        assert "password_hash" not in u
        assert "password" not in u
    assert client.post("/rag/reindex", headers=admin_headers).status_code == 200


def test_review_uses_authenticated_reviewer_ignoring_spoofed_body():
    headers = auth_headers("officer", username="officer1")
    resp = client.post(
        "/reviews",
        headers=headers,
        json={
            "institution_id": "SYN-0006",
            "rule_id": "EXPIRED_DOCUMENT",
            "document_id": "fire_safety_noc",
            "decision": "confirmed_issue",
            "comment": "Checked NOC expiry.",
            "reviewer": "Spoofed Admin Name",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["reviewer"] == "officer1"


def test_upload_security_magic_bytes_uuid_limits_and_retention(tmp_path, monkeypatch):
    headers = auth_headers("institution", username="inst_syn0001", institution_id="SYN-0001")
    upload_dir = tmp_path / "uploads_test"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(main_module, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(config_module, "MAX_UPLOAD_BYTES", 1024)
    monkeypatch.setattr(config_module, "MAX_PDF_PAGES", 40)

    # 1. PNG bytes renamed as .pdf rejected by %PDF- signature check
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    bad_sig = client.post(
        "/upload",
        headers=headers,
        files={"file": ("fake.pdf", png_bytes, "application/pdf")},
    )
    assert bad_sig.status_code == 400
    assert "signature" in bad_sig.json()["detail"].lower()

    # 2. Oversized file rejected
    too_big = b"%PDF-1.4\n" + b"A" * 2048
    big_resp = client.post(
        "/upload",
        headers=headers,
        files={"file": ("big.pdf", too_big, "application/pdf")},
    )
    assert big_resp.status_code == 400
    assert "size limit" in big_resp.json()["detail"].lower()

    # 3. Over-40-page PDF rejected
    monkeypatch.setattr(config_module, "MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
    over40 = _valid_pdf_bytes("Over", pages=41)
    page_resp = client.post(
        "/upload",
        headers=headers,
        files={"file": ("many.pdf", over40, "application/pdf")},
    )
    assert page_resp.status_code == 400
    assert "41 pages" in page_resp.json()["detail"]

    # 4. Path-traversal client filename does NOT leak into stored filename or server paths
    good_pdf = _valid_pdf_bytes("Valid content", pages=1)
    ok_resp = client.post(
        "/upload",
        headers=headers,
        files={"file": ("../../etc/passwd.pdf", good_pdf, "application/pdf")},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert "passwd" not in body["filename"]
    assert body["filename"].endswith(".pdf")
    assert len(body["sha256"]) == 64
    assert str(upload_dir) not in json.dumps(body)
    stored_path = upload_dir / body["filename"]
    assert stored_path.is_file()

    # 5. Encrypted PDF rejected clearly
    enc_doc = pymupdf.open()
    enc_page = enc_doc.new_page()
    enc_page.insert_text((72, 72), "Secret PDF")
    enc_bytes = enc_doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="ownerpass",
        user_pw="userpass",
    )
    enc_doc.close()
    enc_resp = client.post(
        "/upload",
        headers=headers,
        files={"file": ("locked.pdf", enc_bytes, "application/pdf")},
    )
    assert enc_resp.status_code == 400
    assert "encrypted" in enc_resp.json()["detail"].lower()

    # 6. Upload retention purge removes old files and logs to audit log
    old_ts = time.time() - (35 * 86400)
    os.utime(stored_path, (old_ts, old_ts))
    purge_summary = purge_old_uploads(days=30, upload_dir=upload_dir)
    assert purge_summary["deleted_count"] == 1
    assert not stored_path.exists()
    entries = audit_logger.read_audit_entries()
    assert any(e.get("event_type") == "UPLOAD_PURGE" and e.get("username") == "system" for e in entries)


def test_security_headers_rate_limit_and_audit_events(monkeypatch):
    headers = auth_headers("officer", username="officer1")

    me_resp = client.get("/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.headers["x-content-type-options"] == "nosniff"
    assert me_resp.headers["x-frame-options"] == "DENY"
    assert me_resp.headers["referrer-policy"] == "no-referrer"
    assert me_resp.headers["cache-control"] == "no-store"

    # Trigger 401 and 403 and confirm both are written to audit log with timestamp & IP
    client.get("/applications")
    client.get("/admin/users", headers=headers)
    audit_entries = audit_logger.read_audit_entries(limit=20)
    event_types = {e.get("event_type") for e in audit_entries}
    assert "UNAUTHORIZED_401" in event_types
    assert "FORBIDDEN_403" in event_types
    for e in audit_entries:
        assert e.get("timestamp")
        assert e.get("ip") is not None

    # Rate limiting kicks in after configured threshold
    monkeypatch.setitem(config_module.RATE_LIMIT_MAX_REQUESTS, "/auth/login", 2)
    assert client.post("/auth/login", json={"username": "officer1", "password": "bad"}).status_code == 401
    assert client.post("/auth/login", json={"username": "officer1", "password": "bad"}).status_code == 401
    assert client.post("/auth/login", json={"username": "officer1", "password": "bad"}).status_code == 429


def test_load_project_env_respects_override_false(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "JWT_SECRET=from-dotenv-file\nCORS_ORIGINS=http://from-dotenv:8501\n",
        encoding="utf-8",
    )

    # Point AICTE_ENV_FILE to the temporary .env inside tmp_path
    monkeypatch.setenv("AICTE_ENV_FILE", str(env_file))
    # Loaded when not already set in process environment
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "http://real-env:9999")
    assert config_module.load_project_env() is True
    assert os.environ["JWT_SECRET"] == "from-dotenv-file"
    # Real environment variable wins over .env
    assert os.environ["CORS_ORIGINS"] == "http://real-env:9999"


def test_missing_jwt_secret_error_points_to_setup_local_env(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.setenv("DEBUG", "false")
    with pytest.raises(RuntimeError) as exc_info:
        with TestClient(main_module.app):
            pass
    msg = str(exc_info.value)
    assert "setup_local_env.py" in msg
    assert "JWT_SECRET" in msg
    assert "changeme" not in msg.lower()


def test_setup_local_env_idempotent_safe_and_refuses_tracked(tmp_path, monkeypatch, capsys):
    import subprocess

    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / ".env.example").write_text(
        "JWT_SECRET=\nDEBUG=\nDEMO_ADMIN_PASSWORD=\n",
        encoding="utf-8",
    )

    # Prevent real os.environ values from masking or mixing during --create-users check
    for k in ("JWT_SECRET", "DEBUG", *DEMO_PASSWORD_KEYS):
        monkeypatch.delenv(k, raising=False)

    users_out = proj / "users.json"
    res1 = setup_local_env(project_root=proj, create_users=True, users_path=users_out)
    out1 = capsys.readouterr().out

    env_text1 = (proj / ".env").read_text(encoding="utf-8")
    env_map1 = dict(
        line.split("=", 1)
        for line in env_text1.splitlines()
        if line.strip() and not line.startswith("#") and "=" in line
    )

    assert len(env_map1["JWT_SECRET"]) >= 48
    assert env_map1["DEBUG"] == "true"
    for k in DEMO_PASSWORD_KEYS:
        assert len(env_map1[k]) >= 16
        # Secret values must never be printed
        assert env_map1[k] not in out1
    assert env_map1["JWT_SECRET"] not in out1
    assert "Open .env to see the demo passwords" in out1

    # Demo users created from the generated .env passwords without printing them
    assert users_out.is_file()
    admin_rec = users_module.get_user("admin1", users_path=users_out)
    assert admin_rec is not None
    assert users_module.verify_password(env_map1["DEMO_ADMIN_PASSWORD"], admin_rec["password_hash"])

    # Second run is idempotent and leaves .env byte-for-byte identical
    res2 = setup_local_env(project_root=proj)
    capsys.readouterr()
    assert res2["created_keys"] == []
    assert (proj / ".env").read_text(encoding="utf-8") == env_text1

    # Does not overwrite a pre-existing custom JWT_SECRET or DEBUG=false
    custom_env = env_text1.replace(
        f"JWT_SECRET={env_map1['JWT_SECRET']}", "JWT_SECRET=user-custom-jwt-value"
    ).replace("DEBUG=true", "DEBUG=false")
    (proj / ".env").write_text(custom_env, encoding="utf-8")
    res3 = setup_local_env(project_root=proj)
    capsys.readouterr()
    assert res3["created_keys"] == []
    assert (proj / ".env").read_text(encoding="utf-8") == custom_env

    # Refuses to run when .env is tracked by git
    subprocess.run(["git", "init"], cwd=str(proj), check=True, capture_output=True)
    subprocess.run(["git", "add", "-f", ".env"], cwd=str(proj), check=True, capture_output=True)
    with pytest.raises(RuntimeError, match="tracked by git"):
        setup_local_env(project_root=proj)


def test_env_and_users_json_are_git_ignored():
    import subprocess

    for path_rel in (".env", "data/users.json"):
        res = subprocess.run(
            ["git", "check-ignore", "-q", path_rel],
            cwd=str(config_module.BASE_DIR),
            check=False,
        )
        assert res.returncode == 0, f"{path_rel} must remain git-ignored"
