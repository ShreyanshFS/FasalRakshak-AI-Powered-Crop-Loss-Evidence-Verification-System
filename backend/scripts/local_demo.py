"""Use a separate, loopback-only demonstration stack on this computer."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / ".env.local"


def initialize():
    """Write only a new file. Never change a developer's existing credentials."""
    if ENV.exists():
        raise SystemExit("backend/.env.local exists. Existing credentials were preserved.")
    values = {
        "APP_ENV": "test",
        "APP_SECRET_KEY": secrets.token_hex(32),
        "POSTGRES_PASSWORD": secrets.token_hex(24),
        "REDIS_PASSWORD": secrets.token_hex(24),
        "MINIO_ACCESS_KEY": secrets.token_hex(10),
        "MINIO_SECRET_KEY": secrets.token_hex(24),
        "MINIO_BUCKET_NAME": "mvp-evidence",
        "MINIO_ENDPOINT": "127.0.0.1:19000",
        "PORT_5432": "15432",
        "PORT_6379": "16379",
        "PORT_9000": "19000",
        "PORT_9001": "19001",
    }
    values["DATABASE_URL"] = (
        "postgresql+asyncpg://fasalrakshak:" + values["POSTGRES_PASSWORD"]
        + "@127.0.0.1:15432/fasalrakshak"
    )
    values["REDIS_URL"] = "redis://:" + values["REDIS_PASSWORD"] + "@127.0.0.1:16379/0"
    with ENV.open("x", encoding="utf-8") as file:
        for key, value in values.items():
            print(f"{key}={value}", file=file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "migrate", "admin", "test", "api"])
    action = parser.parse_args().action
    if action == "init":
        initialize()
        return
    values = dotenv_values(ENV)
    if not (
        values.get("APP_ENV") == "test"
        and values.get("DATABASE_URL", "").endswith("@127.0.0.1:15432/fasalrakshak")
        and values.get("REDIS_URL", "").endswith("@127.0.0.1:16379/0")
        and values.get("MINIO_ENDPOINT") == "127.0.0.1:19000"
        and values.get("MINIO_BUCKET_NAME") == "mvp-evidence"
    ):
        raise SystemExit("Expected isolated backend/.env.local. Run the init action for a new setup.")
    env = dict(os.environ, **values)
    env.update(NOTIFICATION_DISPATCH_ENABLED="false", WEATHER_MONITOR_ENABLED="false",
               MINIO_SECURE="false", MINIO_PUBLIC_ENDPOINT="", PYTHONDONTWRITEBYTECODE="1",
               CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000",
               REDIS_STREAM_NAME="fasalrakshak:events", REDIS_CONSUMER_GROUP="ai_workers")
    if action == "test":
        env.update(REGISTER_LIMIT="100", ADMIN_USERS_LIMIT="100", GLOBAL_RATE_LIMIT="500")
    commands = {
        "migrate": ["alembic", "upgrade", "head"],
        "admin": ["scripts.bootstrap_admin"],
        "test": ["pytest", "-p", "no:cacheprovider", "-q", "--tb=short"],
        "api": ["uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
    }
    result = subprocess.run([sys.executable, "-B", "-m", *commands[action]], cwd=ROOT, env=env)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
