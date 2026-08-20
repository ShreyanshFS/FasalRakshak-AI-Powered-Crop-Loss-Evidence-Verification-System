"""
Database initialisation — enables PostGIS, pgvector, uuid-ossp extensions
and creates all tables from the ORM models.

Run once on startup via the FastAPI lifespan handler.
"""

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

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

    await _seed_village_contacts()


async def _seed_village_contacts() -> None:
    """
    Phase 7.1 — idempotent dummy data: 3 VillageContact records + one demo
    farmer/farm linked to the first contact, so village_contact_id has a
    real row to point at. Checks for existing rows first — safe to run on
    every startup.
    """
    from app.models.farm import Farm
    from app.models.user import User
    from app.models.village_contact import VillageContact
    from app.services.auth_service import hash_password

    dummy_contacts = [
        {
            "village": "Demo Village", "district": "Karnal", "state": "Haryana",
            "pradhan_name": "Ram Singh", "pradhan_phone": "9812345670",
        },
        {
            "village": "Rampur", "district": "Meerut", "state": "Uttar Pradesh",
            "pradhan_name": "Suresh Yadav", "pradhan_phone": "9812345671",
        },
        {
            "village": "Chandpur", "district": "Ludhiana", "state": "Punjab",
            "pradhan_name": "Gurpreet Singh", "pradhan_phone": "9812345672",
        },
    ]

    async with AsyncSession(engine) as session:
        # ── Village contacts ─────────────────────────────────────────────────
        first_contact: VillageContact | None = None
        for c in dummy_contacts:
            existing = await session.execute(
                select(VillageContact).where(
                    VillageContact.village == c["village"],
                    VillageContact.district == c["district"],
                    VillageContact.state == c["state"],
                )
            )
            contact = existing.scalar_one_or_none()
            if contact is None:
                contact = VillageContact(**c)
                session.add(contact)
                await session.flush()  # get contact.id before commit
            if first_contact is None:
                first_contact = contact

        await session.commit()

        # ── Demo farmer + farm, linked to the first village contact ───────────
        demo_phone = "9999900000"
        existing_farmer = await session.execute(select(User).where(User.phone == demo_phone))
        farmer = existing_farmer.scalar_one_or_none()
        if farmer is None:
            farmer = User(
                name="Demo Farmer",
                phone=demo_phone,
                hashed_password=hash_password("Demo@1234"),
                role="farmer",
                language="hi",
            )
            session.add(farmer)
            await session.flush()

        existing_farm = await session.execute(select(Farm).where(Farm.farmer_id == farmer.id))
        if existing_farm.scalar_one_or_none() is None and first_contact is not None:
            farm_row = Farm(
                farmer_id=farmer.id,
                farm_name="Demo Farm",
                area_acres=2.5,
                village=first_contact.village,
                district=first_contact.district,
                state=first_contact.state,
                location=from_shape(Point(76.9905, 29.6857), srid=4326),  # Karnal, Haryana
                village_contact_id=first_contact.id,
            )
            session.add(farm_row)

        await session.commit()
