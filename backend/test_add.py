"""Read-only spatial schema diagnostic. Safe to import during test discovery."""
import asyncio

from sqlalchemy import text

from app.db.session import engine


async def main():
    async with engine.connect() as connection:
        result = await connection.execute(text(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'weather_events'"
        ))
        print("Weather event indexes", result.scalars().all())


if __name__ == "__main__":
    asyncio.run(main())
