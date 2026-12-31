"""
bootstrap_admin.py — Sub-phase C (auth hardening).

One-time CLI script to create the FIRST admin account directly against the
database, bypassing the API.

WHY THIS EXISTS:
POST /api/auth/admin/users (see app/api/auth.py) is the only way to create an
official/admin account, but it itself requires an authenticated admin caller
(via Depends(require_role("admin"))). On a fresh install there is no admin
yet, so that endpoint is unreachable — this script exists purely to break
that chicken-and-egg problem, once, at setup time.

It reuses the exact same session (AsyncSessionLocal) and user-creation logic
(create_user, get_user_by_phone from app.services.auth_service) that the API
uses, so the resulting account is byte-for-byte the same as one created
through the API (same password hashing, same fields) — just with role="admin"
and no auth guard in front of it.

USAGE (run from the backend/ directory so `app` is importable):
    python -m scripts.bootstrap_admin
    # or
    python scripts/bootstrap_admin.py

You'll be prompted for name, phone, and password (password input is hidden,
same as a normal login prompt — never pass it as a CLI arg, it'd end up in
your shell history).

Non-interactive usage (e.g. CI/first-deploy automation) via env vars:
    BOOTSTRAP_ADMIN_NAME="Admin" \
    BOOTSTRAP_ADMIN_PHONE="9999999999" \
    BOOTSTRAP_ADMIN_PASSWORD="..." \
    python scripts/bootstrap_admin.py --non-interactive
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

# Allows running this file directly (python scripts/bootstrap_admin.py) as well
# as via -m, by making sure backend/ is on sys.path either way.
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.db.session import AsyncSessionLocal  # noqa: E402
from app.schemas.auth import NewAccount  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from app.services.auth_service import create_user, get_user_by_phone  # noqa: E402


def _prompt_for_credentials() -> tuple[str, str, str]:
    name = input("Admin name: ").strip()
    while not name:
        name = input("Admin name (required): ").strip()

    phone = input("Admin phone: ").strip()
    while not phone:
        phone = input("Admin phone (required): ").strip()

    password = getpass.getpass("Admin password: ")
    confirm = getpass.getpass("Confirm password: ")
    while not password or password != confirm:
        if password != confirm:
            print("Passwords did not match. Try again.")
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")

    return name, phone, password


def _credentials_from_env() -> tuple[str, str, str]:
    name = os.environ.get("BOOTSTRAP_ADMIN_NAME", "").strip()
    phone = os.environ.get("BOOTSTRAP_ADMIN_PHONE", "").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")

    missing = [
        var for var, val in (
            ("BOOTSTRAP_ADMIN_NAME", name),
            ("BOOTSTRAP_ADMIN_PHONE", phone),
            ("BOOTSTRAP_ADMIN_PASSWORD", password),
        )
        if not val
    ]
    if missing:
        print(
            "Missing required environment variable(s) for --non-interactive: "
            f"{', '.join(missing)}",
            file=sys.stderr,
        )
        sys.exit(1)

    return name, phone, password


async def _create_admin(name: str, phone: str, password: str, language: str) -> None:
    try:
        NewAccount(name=name, phone=phone, password=password)
    except ValidationError:
        raise SystemExit(
            "Use a name of 1-100 characters, a phone of 7-20 characters and a nonblank "
            "password of at least 8 characters and at most 72 UTF-8 bytes."
        ) from None
    async with AsyncSessionLocal() as db:
        existing = await get_user_by_phone(db, phone)
        if existing is not None:
            print(
                f"A user with phone '{phone}' already exists "
                f"(role='{existing.role}'). Nothing was created.",
                file=sys.stderr,
            )
            sys.exit(1)

        try:
            user = await create_user(
                db,
                name=name,
                phone=phone,
                password=password,
                role="admin",
                language=language,
            )
            # create_user mirrors the API's register/admin-create-user flow;
            # commit defensively in case that flow relies on the caller
            # (the FastAPI request lifecycle) to commit — harmless no-op if
            # create_user already committed internally.
            await db.commit()
        except Exception:
            await db.rollback()
            raise

    print("Admin account created successfully.")
    print(f"  id:    {user.id}")
    print(f"  name:  {user.name}")
    print(f"  phone: {user.phone}")
    print(f"  role:  {user.role}")
    print("\nYou can now log in via POST /api/auth/login and use that token")
    print("to call POST /api/auth/admin/users for any further admin/official accounts.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Bootstrap the first admin account.")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Read credentials from BOOTSTRAP_ADMIN_NAME / _PHONE / _PASSWORD env vars instead of prompting.",
    )
    parser.add_argument(
        "--language",
        default="hi",
        help="Language preference for the account (default: hi).",
    )
    args = parser.parse_args()

    if args.non_interactive:
        name, phone, password = _credentials_from_env()
    else:
        name, phone, password = _prompt_for_credentials()

    asyncio.run(_create_admin(name, phone, password, args.language))


if __name__ == "__main__":
    main()
