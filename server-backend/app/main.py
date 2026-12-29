"""
SilverGuard Production FastAPI Application Entrypoint.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, auth, bindings, devices, health, ml, ws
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
        title="银龄守护盾 (SilverGuard) 社区级反诈与亲情守护后端",
        description=(
            "FastAPI + PostgreSQL 18 (15表架构) + TTL缓存层 + 28维专属恶意特征库 + "
            "可插拔5算法ML框架 (rule_tree/LR/RF/GBDT/MLP) + 阈值触发LLM二次确认 + 多用户RBAC与全局社区情报总览。"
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
    app.include_router(devices.router)
    app.include_router(bindings.router)
    app.include_router(admin.router)
    app.include_router(ml.router)
    app.include_router(ws.router)

    return app


app = create_app()
