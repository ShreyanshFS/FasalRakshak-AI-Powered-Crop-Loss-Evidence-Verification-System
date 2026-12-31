"""Run migrations and tests against three fresh loopback-only Docker containers."""
import io
import os
import random
import secrets
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from minio import Minio
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def start(stack, port, image, *args):
    cid = docker("run", "--rm", "-d", "--pull=never", "-p", f"127.0.0.1::{port}",
                 *args, image)
    stack.callback(docker, "stop", "-t", "3", cid)
    address = docker("port", cid, str(port))
    if not address.startswith("127.0.0.1:"):
        raise RuntimeError("Expected local container port")
    return cid, address


def run(stack):
    password = secrets.token_hex(24)
    postgres, pg = start(stack, 5432, os.getenv("TEST_PG_IMAGE", "fasalrakshak-postgres-local"),
                         "-e", f"POSTGRES_PASSWORD={password}", "-e", "POSTGRES_DB=fresh")
    redis, cache = start(stack, 6379, "redis:7-alpine")
    storage = docker("run", "--rm", "-d", "--pull=never", "-p", "127.0.0.1::9000",
                     "-e", "MINIO_ROOT_USER=isolated", "-e", f"MINIO_ROOT_PASSWORD={password}",
                     "minio/minio:latest", "server", "/data")
    stack.callback(docker, "stop", "-t", "3", storage)
    endpoint = docker("port", storage, "9000")
    if not endpoint.startswith("127.0.0.1:"):
        raise RuntimeError("Expected local object storage")
    print("Isolated PostgreSQL, Redis and MinIO:", pg, cache, endpoint, flush=True)
    env = dict(os.environ, APP_ENV="test", APP_SECRET_KEY=secrets.token_hex(32),
               MINIO_ENDPOINT=endpoint, MINIO_ACCESS_KEY="isolated", MINIO_SECRET_KEY=password,
               MINIO_SECURE="false", MINIO_PUBLIC_ENDPOINT="", MINIO_BUCKET_NAME="isolated",
               REDIS_URL=f"redis://{cache}/0", WEATHER_MONITOR_ENABLED="false",
               NOTIFICATION_DISPATCH_ENABLED="false", OPEN_METEO_BASE_URL="http://127.0.0.1:1",
               CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000",
               REGISTER_LIMIT="100", ADMIN_USERS_LIMIT="100", GLOBAL_RATE_LIMIT="500",
               NO_PROXY="127.0.0.1,localhost", PYTHONDONTWRITEBYTECODE="1")

    def command(database, *args, refusal=False):
        env["DATABASE_URL"] = f"postgresql+asyncpg://postgres:{password}@{pg}/{database}"
        result = subprocess.run([sys.executable, "-B", "-m", *args], cwd=ROOT, env=env,
                                capture_output=refusal, text=True, check=not refusal)
        if refusal and (not result.returncode or "007 downgrade refused" not in result.stderr):
            raise RuntimeError("Expected 007 downgrade refusal")

    def sql(statement):
        return docker("exec", postgres, "psql", "-U", "postgres", "-d", "legacy",
                      "-v", "ON_ERROR_STOP=1", "-Atc", statement)

    for _ in range(60):
        if subprocess.run(["docker", "exec", postgres, "pg_isready", "-h", "127.0.0.1",
                           "-U", "postgres"], stdout=subprocess.DEVNULL).returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError("Disposable database failed to start")
    docker("exec", postgres, "createdb", "-U", "postgres", "legacy")
    command("fresh", "alembic", "upgrade", "head")
    command("legacy", "alembic", "upgrade", "006_rgb_vari")
    sql("""
        INSERT INTO users(name,phone,hashed_password,role,language)
        VALUES ('Fixture','0000000000','unused','farmer','hi');
        INSERT INTO farms(farmer_id,farm_name,area_acres,village,district,state,location)
        SELECT id,'Fixture',1,'V','D','S',ST_SetSRID(ST_Point(77,28),4326) FROM users;
        INSERT INTO crops(farm_id,crop_type) SELECT id,'Rice' FROM farms;
        INSERT INTO loss_reports(farmer_id,farm_id,crop_id,incident_type,incident_time,
                                 location,status,priority,confidence_score)
        SELECT farmer_id,f.id,c.id,'Flood',now(),location,'verified',p,n
        FROM farms f JOIN crops c ON c.farm_id=f.id
        CROSS JOIN (VALUES ('low',0),('high',98.25)) AS samples(p,n)
    """)
    command("legacy", "alembic", "upgrade", "head")
    expected = sql("SELECT priority,confidence_score,evidence_checks IS NULL "
                   "FROM loss_reports ORDER BY priority")
    if expected.splitlines() != ["high|98.25|t", "low|0.00|t"]:
        raise RuntimeError("Legacy data changed")
    command("legacy", "alembic", "downgrade", "006_rgb_vari")
    command("legacy", "alembic", "upgrade", "head")
    sql("UPDATE loss_reports SET confidence_score=NULL WHERE priority='low'")
    command("legacy", "alembic", "downgrade", "006_rgb_vari", refusal=True)
    if sql("SELECT count(*) FROM loss_reports WHERE confidence_score IS NULL") != "1":
        raise RuntimeError("Unscored fixture changed")
    print("Fresh and historical migrations, safe rollback and refusal passed", flush=True)
    if docker("exec", redis, "redis-cli", "ping") != "PONG":
        raise RuntimeError("Redis not ready")
    client = Minio(endpoint, access_key="isolated", secret_key=password, secure=False)
    client.make_bucket("isolated")
    for i in range(3):
        # Reproducible JPEG texture fixtures exercise image transport and duplicate checks.
        buf = io.BytesIO()
        Image.frombytes("RGB", (384, 384), random.Random(i).randbytes(384*384*3)).save(buf, "JPEG")
        buf.seek(0)
        client.put_object("isolated", f"evidence/fixture-{i}.jpg", buf, len(buf.getvalue()),
                          content_type="image/jpeg")
    command("fresh", "pytest", "-p", "no:cacheprovider", "-q", "--tb=short", "tests")


if __name__ == "__main__":
    with ExitStack() as stack:
        run(stack)
