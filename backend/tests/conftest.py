"""
Shared pytest fixtures for FasalRakshak backend tests.

Integration tests require the docker-compose stack (Postgres, Redis, MinIO).
"""
from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient

# Integration tests create users and upload files. Never fall back to a developer database.
@pytest.fixture(scope="session")
def require_services():
    if os.environ.get("APP_ENV") != "test" or not all(
        os.environ.get(k) for k in ("DATABASE_URL", "REDIS_URL", "MINIO_ENDPOINT", "MINIO_BUCKET_NAME")
    ):
        pytest.fail("Load the isolated test environment before running integration tests.")


@pytest.fixture(scope="session")
async def client(require_services) -> AsyncGenerator[AsyncClient, None]:
    """
    Async HTTP client wired to the FastAPI app with lifespan enabled.
    Starts the Redis Stream consumer as part of app startup.
    """
    from app.main import app
    from app.config import settings
    assert not settings.notification_dispatch_enabled

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
            # Allow consumer group to initialise
            await asyncio.sleep(1)
            yield ac


@pytest.fixture
async def db_session(require_services):
    """Yield a standalone async DB session for direct assertions."""
    from app.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        yield session
