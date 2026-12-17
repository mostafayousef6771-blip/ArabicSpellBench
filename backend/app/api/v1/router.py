from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.v1.endpoints import analysis, benchmarks, datasets, health, spellcheck, system

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(system.router)
api_v1_router.include_router(datasets.router)
api_v1_router.include_router(spellcheck.router)
api_v1_router.include_router(benchmarks.router)
api_v1_router.include_router(analysis.router)
