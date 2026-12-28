import os
from pathlib import Path
import shutil

from dotenv import load_dotenv

# Base project directory (aicte-validator/)
BASE_DIR = Path(__file__).resolve().parents[2]


def load_project_env(env_path: Path | str | None = None) -> bool:
    """Load environment variables from .env without overriding real environment variables."""
    if env_path is not None:
        target = Path(env_path)
    else:
        env_override = os.environ.get("AICTE_ENV_FILE", "").strip()
        target = Path(env_override) if env_override else (BASE_DIR / ".env")
    if target.is_file():
        return bool(load_dotenv(target, override=False))
    return False


load_project_env()

# Configurable root data directory so Docker volumes can persist runtime state
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE_DIR / "data")).resolve()

# Directory where uploaded PDF files are stored
UPLOAD_DIR = DATA_DIR / "uploads"

# Directory containing synthetic institution applications
SYNTHETIC_APPS_DIR = DATA_DIR / "synthetic_apps"

# Allowed datasets for validation API
DATASET_DIRS: dict[str, Path] = {
    "clean": DATA_DIR / "synthetic_apps",
    "noisy": DATA_DIR / "synthetic_apps_noisy",
    "holdout": DATA_DIR / "synthetic_apps_noisy_holdout",
}


def resolve_dataset_name(dataset_dir: str | Path) -> str:
    """Resolve a dataset directory path to its canonical dataset name (clean/noisy/holdout)."""
    resolved = Path(dataset_dir).resolve()
    for name, path in DATASET_DIRS.items():
        if path.resolve() == resolved:
            return name
    return resolved.name


# Checklist, mock AICTE records, and audit log paths
CHECKLIST_PATH = DATA_DIR / "checklists" / "eoa_checklist.json"
MOCK_RECORDS_PATH = DATA_DIR / "mock_aicte_records.json"
MOCK_AUTHORITY_REGISTRY_PATH = DATA_DIR / "mock_authority_registry.json"
MOCK_AUTHORITY_TRUTH_PATH = DATA_DIR / "mock_authority_registry_truth.csv"
AUDIT_LOG_PATH = DATA_DIR / "audit" / "audit_log.jsonl"
ALERTS_LOG_PATH = DATA_DIR / "alerts" / "alerts.jsonl"
REVIEWS_LOG_PATH = DATA_DIR / "reviews" / "reviews.jsonl"
USERS_FILE_PATH = DATA_DIR / "users.json"
OCR_CACHE_DIR = DATA_DIR / "cache" / "ocr"
OCR_CONFIG_VERSION = "ocr-v1"

# Prototype authentication & API hardening settings (Task 9)
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "60"))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
UPLOAD_RETENTION_DAYS = int(os.environ.get("UPLOAD_RETENTION_DAYS", "30"))
AUTH_MAX_FAILED_ATTEMPTS = 5
AUTH_LOCKOUT_SECONDS = 600  # 10 minutes
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_MAX_REQUESTS: dict[str, int] = {
    "/auth/login": 20,
    "/upload": 30,
    "/extract": 30,
    "/rag/ask": 60,
    "/agent/chat": 60,
}


def is_debug_mode() -> bool:
    return os.environ.get("DEBUG", "false").strip().lower() in ("1", "true", "yes")


def get_cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


# Configurable LLM model names (reusing existing GEMINI_API_KEY / GROQ_API_KEY providers)
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"


def get_gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL


def get_groq_model() -> str:
    return os.environ.get("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL

# Mock authority simulation defaults (seed, outage rate, artificial delay)
MOCK_AUTHORITY_SEED = 42
MOCK_AUTHORITY_OUTAGE_RATE = 0.05
MOCK_AUTHORITY_DELAY_SECONDS = 0.0

# Default OCR confidence threshold (0-100) below which manual review is flagged
OCR_CONFIDENCE_THRESHOLD = 70.0

# Upload and /extract safety limits
MAX_PDF_PAGES = int(os.environ.get("MAX_PDF_PAGES", "40"))
EXTRACT_TIME_BUDGET_SECONDS = float(os.environ.get("EXTRACT_TIME_BUDGET_SECONDS", "30.0"))

# RAG handbook paths and retrieval settings
HANDBOOK_DIR = DATA_DIR / "handbook"
RAG_DIR = DATA_DIR / "rag"
RAG_CHUNKS_PATH = RAG_DIR / "chunks.jsonl"
RAG_CHROMA_DIR = RAG_DIR / "chroma"
RAG_COLLECTION_NAME = "handbook"

# Minimum retrieval score thresholds per method below which "Not found" is returned
RAG_SCORE_THRESHOLDS: dict[str, float] = {
    "bm25": 0.25,
    "vector": 0.42,
}

# Underlying dual-signal abstention thresholds (never gate on hybrid RRF score)
RAG_MIN_VECTOR_SIMILARITY = 0.42
RAG_MIN_KEYWORD_OVERLAP = 0.25

# Stopwords and generic handbook terms excluded before checking keyword support
RAG_STOPWORDS: set[str] = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "of", "on", "or", "shall",
    "that", "the", "this", "to", "use", "used", "was", "were", "what", "when",
    "where", "which", "who", "why", "will", "with", "you", "your",
}

RAG_GENERIC_WORDS: set[str] = {
    "world", "required", "institution", "institutions", "aicte", "handbook",
    "approval", "process", "technical", "education", "india", "today",
}

# Mapping from validation rule_id to handbook lookup query (advisory citations only)
RULE_HANDBOOK_QUERIES: dict[str, str] = {
    "MISSING_DOCUMENT": "required documents for extension of approval affidavit land building fire safety",
    "EXPIRED_DOCUMENT": "fire safety NOC validity expiry renewal requirement",
    "EXPIRING_SOON": "fire safety NOC renewal before expiry date",
    "LAND_AREA_MISMATCH": "land area requirement and land document verification",
    "LAND_BELOW_MINIMUM": "minimum land requirement for institution",
    "NAME_INCONSISTENT": "institution name change or consistency in application documents",
    "ID_INCONSISTENT": "AICTE permanent institution ID consistency",
    "LOW_CONFIDENCE_EXTRACTION": "document legibility scanned copy verification requirements",
    "SUSPICIOUS_VALUE": "land area verification and norms",
}

def resolve_tesseract_cmd() -> str:
    """Resolve Tesseract executable: TESSERACT_CMD env -> PATH (shutil.which) -> Windows fallback."""
    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    if env_cmd:
        return env_cmd
    which_cmd = shutil.which("tesseract")
    if which_cmd:
        return which_cmd
    return str(Path("C:/Program Files/Tesseract-OCR/tesseract.exe"))


# Path to the Tesseract OCR executable (resolved portably; fails only when OCR is invoked)
TESSERACT_CMD = resolve_tesseract_cmd()

# Config dictionary of supported label variants per extracted field
LABEL_VARIANTS: dict[str, list[str]] = {
    "institution_name": [
        "Institution Name",
        "Name of Institution",
        "Name of the Institute",
        "Name of Institute",
        "Applicant Institution",
    ],
    "institution_id": [
        "Institution ID",
        "AICTE Ref. ID",
        "AICTE Ref ID",
        "AICTE App ID",
        "Application ID",
        "Reference ID",
    ],
    "document_date": [
        "Document Date",
        "Date of Issue",
        "Issue Date",
        "Dated",
    ],
    "land_area_acres": [
        "Land Area",
        "Area of Land (in acres)",
        "Area of Land",
        "Land Area (in acres)",
        "Land Area (acres)",
    ],
    "valid_until": [
        "Valid Until",
        "Validity",
        "Valid Up To",
        "Validity Up To",
        "Expiry Date",
    ],
    "reference_number": [
        "Reference No",
        "Reference No.",
        "Ref. No.",
        "Ref. No",
        "Ref No",
        "Certificate No.",
        "Certificate No",
    ],
}
