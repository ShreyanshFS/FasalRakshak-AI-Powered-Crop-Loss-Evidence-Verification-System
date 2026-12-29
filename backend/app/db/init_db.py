"""
Database initialisation — enables PostGIS, pgvector, uuid-ossp extensions
and creates all tables from the ORM models.

Run once on startup via the FastAPI lifespan handler.
"""

from sqlalchemy import text

from app.db.session import Base, engine

# Import all models so SQLAlchemy's metadata is populated before create_all
from app.models import (  # noqa: F401
    ai_assessment,
    anomaly_flag,
    auth_audit_log,  # NEW — Phase 5.5
    case_history,
    crop,
    evidence,
    farm,
    loss_report,
    refresh_token,  # NEW — Phase 5.1
    user,
    village_contact,  # NEW — Phase 7.1
    weather_event,
    pradhan_notification,  # NEW — Phase 7.4
)


async def init_db() -> None:
    """Enable required PostgreSQL extensions and create all tables."""
    async with engine.begin() as conn:
        # Extensions — idempotent (IF NOT EXISTS)
        await conn.execute(text('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"'))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

        # Create all tables defined by ORM models
        await conn.run_sync(Base.metadata.create_all)
