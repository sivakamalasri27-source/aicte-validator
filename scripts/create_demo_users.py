"""Create synthetic demo users in data/users.json with Argon2 password hashes."""

import argparse
import os
from pathlib import Path
import secrets
import sys

# Ensure repository root is importable when run as `python scripts/create_demo_users.py`
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from backend.app import config  # noqa: E402
from backend.app.auth.users import hash_password, save_users  # noqa: E402

config.load_project_env()

DEMO_ACCOUNTS = [
    ("admin1", "admin", None, "DEMO_ADMIN_PASSWORD"),
    ("officer1", "officer", None, "DEMO_OFFICER1_PASSWORD"),
    ("officer2", "officer", None, "DEMO_OFFICER2_PASSWORD"),
    ("inst_syn0001", "institution", "SYN-0001", "DEMO_INST_0001_PASSWORD"),
    ("inst_syn0006", "institution", "SYN-0006", "DEMO_INST_0006_PASSWORD"),
    ("inst_syn0016", "institution", "SYN-0016", "DEMO_INST_0016_PASSWORD"),
]


def create_demo_users(users_path: Path | None = None, quiet: bool = False) -> list[dict]:
    """Generate demo user records. When quiet=True, never print passwords to stdout."""
    records: list[dict] = []
    printed: list[tuple[str, str, str | None, str]] = []

    for username, role, inst_id, env_key in DEMO_ACCOUNTS:
        raw_pw = os.environ.get(env_key, "").strip()
        generated = False
        if not raw_pw:
            raw_pw = secrets.token_urlsafe(12)
            generated = True

        records.append(
            {
                "username": username,
                "password_hash": hash_password(raw_pw),
                "role": role,
                "institution_id": inst_id,
                "active": True,
            }
        )
        if quiet:
            pw_info = "<set-from-env>" if not generated else "<random-generated>"
        else:
            source_note = "generated randomly (printed once)" if generated else f"from {env_key}"
            pw_info = f"{raw_pw if generated else '<from-env>'} ({source_note})"
        printed.append((username, role, inst_id, pw_info))

    target = Path(users_path) if users_path is not None else Path(config.USERS_FILE_PATH)
    save_users(records, users_path=target)

    print(f"Created {len(records)} demo users in {target.name}:")
    for username, role, inst_id, pw_info in printed:
        scope = inst_id or "-"
        print(f"  - {username} | role={role} | institution_id={scope} | password={pw_info}")

    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create synthetic demo accounts.")
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Do not print any generated passwords to stdout.",
    )
    args = parser.parse_args()
    create_demo_users(quiet=args.quiet)
