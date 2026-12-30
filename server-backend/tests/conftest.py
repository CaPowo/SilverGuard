"""
Pytest async fixtures for SilverGuard backend test suite.
- Default: fast isolated SQLite async DB per test function.
- PostgreSQL mode (TEST_DATABASE_URL=postgresql+asyncpg://...):
  Creates a fresh temporary PostgreSQL schema (`test_sg_<hex>`) per test via `search_path`
  and drops it cleanly on teardown (`DROP SCHEMA ... CASCADE`), guaranteeing ZERO pollution
  of the live `public` schema!
"""
from __future__ import annotations

import os
import uuid
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core import db as db_module
from app.core.config import get_settings
from app.core.db import Base, dispose_engine, get_engine, get_session_factory, init_engine
from app.core.ttl_store import close_ttl_store, init_ttl_store
from app.main import create_app
from app.services.bootstrap import run_startup_bootstrap


@pytest_asyncio.fixture(scope="function")
async def client(tmp_path) -> AsyncGenerator[AsyncClient, None]:
    settings = get_settings()
    settings.model_artifacts_dir = str(tmp_path / "models")
    os.makedirs(settings.model_artifacts_dir, exist_ok=True)

    test_db_url = os.getenv("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test_sg.db'}"
    temp_pg_schema: str | None = None

    if test_db_url.startswith("postgresql"):
        temp_pg_schema = f"test_sg_{uuid.uuid4().hex[:10]}"
        admin_eng = create_async_engine(test_db_url, future=True)
        async with admin_eng.begin() as conn:
            await conn.execute(text(f'CREATE SCHEMA "{temp_pg_schema}"'))
        await admin_eng.dispose()

        # Bind engine directly to the isolated temporary PostgreSQL schema
        pg_engine = create_async_engine(
            test_db_url,
            future=True,
            poolclass=NullPool,
            connect_args={"server_settings": {"search_path": temp_pg_schema}},
        )
        db_module._engine = pg_engine
        db_module._session_factory = async_sessionmaker(
            bind=pg_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    else:
        init_engine(database_url=test_db_url, echo=False)

    init_ttl_store(force_backend="memory")

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    async with factory() as db:
        await run_startup_bootstrap(db)

    app = create_app(use_lifespan=False)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    await close_ttl_store()
    await dispose_engine()

    if temp_pg_schema is not None:
        cleanup_eng = create_async_engine(test_db_url, future=True)
        async with cleanup_eng.begin() as conn:
            await conn.execute(text(f'DROP SCHEMA IF EXISTS "{temp_pg_schema}" CASCADE'))
        await cleanup_eng.dispose()
