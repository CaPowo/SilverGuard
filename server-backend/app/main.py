"""
SilverGuard Production FastAPI v1 Application Entrypoint.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, auth, elder, guardian, health, ml, ws
from app.core.config import get_settings
from app.core.db import dispose_engine, get_session_factory, init_engine
from app.core.exceptions import register_middleware_and_handlers
from app.core.ttl_store import close_ttl_store, init_ttl_store
from app.services.bootstrap import run_startup_bootstrap

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_engine()
    init_ttl_store()
    factory = get_session_factory()
    async with factory() as db:
        await run_startup_bootstrap(db)
    yield
    await close_ttl_store()
    await dispose_engine()


def create_app(use_lifespan: bool = True) -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="银龄守护盾 (SilverGuard) 社区级反诈与亲情守护后端 v1",
        description=(
            "纯瘦端采集 + 后端100%静/动态大脑 + 16表PostgreSQL 18 + 多平台加密LLM熔断转移池 + "
            "后台热配system_configs + 28维专属恶意特征库与5算法可插拔ML飞轮 + 多用户RBAC。"
        ),
        version="2.0.0",
        lifespan=lifespan if use_lifespan else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_middleware_and_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(elder.router)
    app.include_router(guardian.router)
    app.include_router(admin.router)
    app.include_router(ml.router)
    app.include_router(ws.router)

    return app


app = create_app()
