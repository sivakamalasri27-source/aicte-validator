"""Delete uploaded PDFs older than the configured retention period and log the purge."""

import argparse
from pathlib import Path
import sys
import time

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app import config  # noqa: E402
from backend.app.audit.logger import log_security_event  # noqa: E402


def purge_old_uploads(
    days: int = config.UPLOAD_RETENTION_DAYS,
    upload_dir: Path | None = None,
    log_path: Path | None = None,
    dry_run: bool = False,
) -> dict:
    """Remove upload files older than `days` days and append an audit log entry."""
    target_dir = Path(upload_dir) if upload_dir is not None else Path(config.UPLOAD_DIR)
    cutoff = time.time() - (days * 86400)
    deleted: list[str] = []

    if target_dir.is_dir():
        for item in sorted(target_dir.iterdir()):
            if not item.is_file() or item.name.startswith("."):
                continue
            if item.stat().st_mtime < cutoff:
                deleted.append(item.name)
                if not dry_run:
                    item.unlink(missing_ok=True)

    summary = {
        "retention_days": days,
        "deleted_count": len(deleted),
        "deleted_files": deleted,
        "dry_run": dry_run,
    }
    if not dry_run:
        log_security_event(
            "UPLOAD_PURGE",
            outcome="completed",
            username="system",
            role="system",
            ip="local",
            details=summary,
            log_path=log_path,
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Purge uploaded files older than the retention window."
    )
    parser.add_argument(
        "--days",
        type=int,
        default=config.UPLOAD_RETENTION_DAYS,
        help="Retention period in days (default: UPLOAD_RETENTION_DAYS / 30).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List files that would be deleted without deleting or logging.",
    )
    args = parser.parse_args()
    result = purge_old_uploads(days=args.days, dry_run=args.dry_run)
    print(result)


if __name__ == "__main__":
    main()
