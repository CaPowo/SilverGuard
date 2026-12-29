"""Pytest async fixtures for SilverGuard backend test suite."""
from __future__ import annotations

import os
import tempfile
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.core.db import Base, dispose_engine, get_engine, get_session_factory, init_engine
from app.core.ttl_store import close_ttl_store, init_ttl_store
from app.main import create_app
from app.services.bootstrap import run_startup_bootstrap


@pytest_asyncio.fixture(scope="function")
async def client(tmp_path) -> AsyncGenerator[AsyncClient, None]:
    # Isolate model artifact output per test run
    settings = get_settings()
    settings.model_artifacts_dir = str(tmp_path / "models")
    os.makedirs(settings.model_artifacts_dir, exist_ok=True)

    # Support running against live PostgreSQL via TEST_DATABASE_URL, or fast isolated async DB by default
    test_db_url = os.getenv("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test_sg.db'}"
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
