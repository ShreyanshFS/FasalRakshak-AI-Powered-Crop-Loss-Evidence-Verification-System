"""Package reviewed source locally, or initialize production secrets on a fresh VM."""
import argparse
import os
from pathlib import Path
import re
import secrets
import tarfile

ROOT = Path(__file__).resolve().parent
FILES = """
release.py backend/Dockerfile backend/.dockerignore backend/production.yml
backend/docker-compose.yml backend/Caddyfile backend/docker/*.Dockerfile
backend/pyproject.toml backend/app/**/*.py backend/alembic.ini backend/alembic/**/*.py
backend/scripts/__init__.py backend/scripts/bootstrap_admin.py
frontend/Dockerfile frontend/.dockerignore frontend/package.json frontend/package-lock.json
frontend/tsconfig.json frontend/postcss.config.mjs frontend/next.config.ts
frontend/src/**/* frontend/public/**/*
""".split()


def package():
    with tarfile.open("fasal-release.tar.gz", "w:gz") as archive:
        for pattern in FILES:
            for path in ROOT.glob(pattern):
                name = path.relative_to(ROOT)
                if path.is_symlink() or any(part.startswith(".env") for part in name.parts):
                    raise SystemExit(f"Unexpected path: {name}")
                if path.is_file():
                    archive.add(path, arcname=str(name), recursive=False)


def initialize(host, files):
    for domain in (host, files):
        if not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]*\.)+[a-z]{2,}", domain):
            raise SystemExit("Supply two lowercase DNS names without https:// or paths.")
    if host == files:
        raise SystemExit("Use distinct app and storage hosts.")
    values = dict(APP_ENV="production", APP_HOST=host, CORS_ORIGINS="https://" + host,
                  MINIO_PUBLIC_ENDPOINT=files, MINIO_PUBLIC_SECURE="true",
                  MINIO_BUCKET_NAME="fasalrakshak-evidence", MINIO_ACCESS_KEY=secrets.token_hex(10),
                  NOTIFICATION_DISPATCH_ENABLED="false", WEATHER_MONITOR_ENABLED="false")
    for key in ("APP_SECRET_KEY", "POSTGRES_PASSWORD", "REDIS_PASSWORD", "MINIO_SECRET_KEY"):
        values[key] = secrets.token_hex(32)
    path = ROOT / "backend/.env"
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise SystemExit("Existing backend/.env preserved.") from None
    with os.fdopen(fd, "w", encoding="utf-8") as env:
        for key, value in values.items():
            print(f"{key}={value}", file=env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--package", action="store_true")
    action.add_argument("--init", nargs=2, metavar=("APP_HOST", "FILES_HOST"))
    args = parser.parse_args()
    if args.package:
        package()
    else:
        initialize(*args.init)
