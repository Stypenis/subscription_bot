"""Async SQLAlchemy engine/session setup (postgresql+asyncpg://, per SKELETON.md).

Single engine for the whole single-worker process (Uvicorn --workers 1).
"""
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a request-scoped AsyncSession."""
    async with async_session_maker() as session:
        yield session
