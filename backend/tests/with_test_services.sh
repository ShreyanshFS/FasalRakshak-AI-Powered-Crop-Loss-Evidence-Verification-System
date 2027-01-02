#!/usr/bin/env bash
# Runs a command (usually pytest) against the local docker-compose services, but in a
# separate database, Redis slot and bucket, so development data is never touched.
#   cd backend && docker compose up -d --wait && bash tests/with_test_services.sh pytest
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
export PATH="$PWD/.venv/Scripts:$PWD/.venv/bin:$PATH"
docker compose exec -T postgres psql -qU fasalrakshak -d fasalrakshak -tc \
  "SELECT 1 FROM pg_database WHERE datname='fasalrakshak_test'" | grep -q 1 ||
  docker compose exec -T postgres createdb -U fasalrakshak fasalrakshak_test
export APP_ENV=test DATABASE_URL="${DATABASE_URL%/*}/fasalrakshak_test" REDIS_URL="${REDIS_URL%/*}/1"
export MINIO_BUCKET_NAME=fasalrakshak-test AI_RETRY_IDLE_MS=500 GLOBAL_RATE_LIMIT=100000
# Counters from an earlier run would trip the hourly sign-up limit. Slot 1 is only for tests.
python -c "
import os, redis
slot = redis.from_url(os.environ['REDIS_URL'])
for key in slot.scan_iter('rl:*'): slot.delete(key)"
exec "$@"
