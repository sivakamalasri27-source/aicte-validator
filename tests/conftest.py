import pytest

from backend.app import config
from backend.app import main as main_module
from backend.app.alerts import alerts as alerts_module
from backend.app.core import ocr as ocr_module
from backend.app.validation import engine as engine_module
from backend.app.verification import service as verification_service


@pytest.fixture(autouse=True)
def _isolate_data_paths_and_caches(tmp_path, monkeypatch):
    """Redirect alerts, audit, reviews, uploads, and OCR cache paths to tmp_path for every test."""
    monkeypatch.setattr(config, "ALERTS_LOG_PATH", tmp_path / "alerts.jsonl")
    monkeypatch.setattr(alerts_module, "ALERTS_LOG_PATH", tmp_path / "alerts.jsonl")
    monkeypatch.setattr(config, "AUDIT_LOG_PATH", tmp_path / "audit_log.jsonl")
    monkeypatch.setattr(config, "REVIEWS_LOG_PATH", tmp_path / "reviews.jsonl")
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(main_module, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(config, "OCR_CACHE_DIR", tmp_path / "ocr_cache")

    main_module._APPLICATIONS_CACHE.clear()
    ocr_module.clear_ocr_cache()
    engine_module.clear_validation_cache()
    verification_service.clear_verification_cache()
    yield
    main_module._APPLICATIONS_CACHE.clear()
    ocr_module.clear_ocr_cache()
    engine_module.clear_validation_cache()
    verification_service.clear_verification_cache()
