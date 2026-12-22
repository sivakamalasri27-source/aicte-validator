"""Idempotent local .env setup helper that never prints or overwrites existing secrets."""

import argparse
from pathlib import Path
import secrets
import subprocess
import sys

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.create_demo_users import create_demo_users  # noqa: E402

PLACEHOLDER_SECRETS = {
    "",
    "changeme",
    "secret",
    "default",
    "jwt-secret",
    "your-secret-key",
    "your-secret-here",
    "replace-me",
}

DEMO_PASSWORD_KEYS = (
    "DEMO_ADMIN_PASSWORD",
    "DEMO_OFFICER1_PASSWORD",
    "DEMO_OFFICER2_PASSWORD",
    "DEMO_INST_0001_PASSWORD",
    "DEMO_INST_0006_PASSWORD",
    "DEMO_INST_0016_PASSWORD",
)


def _is_env_tracked_by_git(project_root: Path, env_filename: str = ".env") -> bool:
    """Return True if .env is currently tracked by Git in `project_root`."""
    try:
        res = subprocess.run(
            ["git", "ls-files", "--error-unmatch", env_filename],
            cwd=str(project_root),
            capture_output=True,
            text=True,
            check=False,
        )
        return res.returncode == 0 and bool(res.stdout.strip())
    except OSError:
        return False


def _unquote_env_value(raw: str) -> str:
    val = raw.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    return val


def setup_local_env(
    project_root: Path | None = None,
    create_users: bool = False,
    users_path: Path | None = None,
) -> dict:
    """
    Create or update `<project_root>/.env` safely for local development.
    Refuses if `.env` is tracked by git, never overwrites real values, and never prints secrets.
    """
    root = Path(project_root) if project_root is not None else BASE_DIR
    env_path = root / ".env"
    example_path = root / ".env.example"

    if _is_env_tracked_by_git(root, ".env"):
        raise RuntimeError(
            "Refusing to modify .env because it is tracked by git. "
            "Run `git rm --cached .env` first so secrets are never committed."
        )

    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()
        created_file = False
    elif example_path.is_file():
        lines = example_path.read_text(encoding="utf-8").splitlines()
        created_file = True
    else:
        lines = []
        created_file = True

    key_line_idx: dict[str, int] = {}
    parsed_values: dict[str, str] = {}
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key = key.strip()
        if key:
            key_line_idx[key] = idx
            parsed_values[key] = _unquote_env_value(raw_val)

    desired_updates: dict[str, str] = {}
    created_keys: list[str] = []
    kept_keys: list[str] = []

    current_jwt = parsed_values.get("JWT_SECRET", "")
    if current_jwt.strip().lower() in PLACEHOLDER_SECRETS:
        desired_updates["JWT_SECRET"] = secrets.token_urlsafe(48)
        created_keys.append("JWT_SECRET")
    else:
        kept_keys.append("JWT_SECRET")

    current_debug = parsed_values.get("DEBUG", "")
    if not current_debug.strip():
        desired_updates["DEBUG"] = "true"
        created_keys.append("DEBUG")
    else:
        kept_keys.append("DEBUG")

    for pw_key in DEMO_PASSWORD_KEYS:
        current_pw = parsed_values.get(pw_key, "")
        if not current_pw.strip():
            desired_updates[pw_key] = secrets.token_urlsafe(16)
            created_keys.append(pw_key)
        else:
            kept_keys.append(pw_key)

    if created_file or desired_updates:
        updated_lines = list(lines)
        for key, value in desired_updates.items():
            new_line = f"{key}={value}"
            if key in key_line_idx:
                updated_lines[key_line_idx[key]] = new_line
            else:
                updated_lines.append(new_line)
        env_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")

    print(f"Local env check complete ({'created .env' if created_file else 'checked existing .env'}).")
    print(f"  Created/initialized keys: {', '.join(created_keys) if created_keys else 'none'}")
    print(f"  Kept existing keys: {', '.join(kept_keys) if kept_keys else 'none'}")
    if "DEBUG" in created_keys:
        print("  Note: DEBUG=true was set for local development (/docs enabled); set DEBUG=false when deployed.")
    print("Open .env to see the demo passwords. This file is git-ignored; never commit it.")

    if create_users:
        load_dotenv(env_path, override=False)
        create_demo_users(users_path=users_path, quiet=True)

    return {
        "env_path": str(env_path),
        "created_file": created_file,
        "created_keys": created_keys,
        "kept_keys": kept_keys,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Safely initialize local .env secrets and optional demo users."
    )
    parser.add_argument(
        "--create-users",
        action="store_true",
        help="Also create data/users.json demo accounts without printing passwords.",
    )
    args = parser.parse_args()
    try:
        setup_local_env(create_users=args.create_users)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
