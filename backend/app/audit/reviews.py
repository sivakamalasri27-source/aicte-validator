from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from backend.app.config import REVIEWS_LOG_PATH

ALLOWED_REVIEW_DECISIONS = (
    "confirmed_issue",
    "dismissed",
    "needs_inspection",
    "needs_more_evidence",
)


def save_review(
    institution_id: str,
    decision: str,
    reviewer: str,
    comment: str = "",
    finding_id: str | None = None,
    rule_id: str | None = None,
    document_id: str | None = None,
    reviews_path: Path = REVIEWS_LOG_PATH,
) -> dict:
    """Append an officer review entry to data/reviews/reviews.jsonl."""
    entry = {
        "id": uuid.uuid4().hex[:12],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "institution_id": institution_id,
        "finding_id": finding_id,
        "rule_id": rule_id,
        "document_id": document_id,
        "decision": decision,
        "comment": comment,
        "reviewer": reviewer,
    }

    path = Path(reviews_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    return entry


def list_reviews(
    institution_id: str | None = None,
    reviews_path: Path = REVIEWS_LOG_PATH,
) -> list[dict]:
    """List officer reviews (newest first), optionally filtered by institution_id."""
    path = Path(reviews_path)
    if not path.is_file():
        return []

    reviews: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                reviews.append(json.loads(line))

    reviews.reverse()
    if institution_id is not None:
        reviews = [r for r in reviews if r.get("institution_id") == institution_id]
    return reviews
