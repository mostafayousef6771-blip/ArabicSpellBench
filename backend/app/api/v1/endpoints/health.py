from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from backend.app.core.config import Settings, get_settings
from backend.app.models.schemas import (
    DirectoryReadiness,
    HealthStatusResponse,
    ReadinessResponse,
)
from backend.app.services.engine_runner import CppEngineRunner

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthStatusResponse)
def get_health(settings: Settings = Depends(get_settings)) -> HealthStatusResponse:
    """Return service health and verified workspace directory readiness."""
    runner = CppEngineRunner(settings)
    directories = [
        DirectoryReadiness(
            name="dataset",
            relative_path=settings.dataset_dir,
            exists=settings.dataset_path.exists(),
        ),
        DirectoryReadiness(
            name="experiments",
            relative_path=settings.experiments_dir,
            exists=settings.experiments_path.exists(),
        ),
        DirectoryReadiness(
            name="benchmarks",
            relative_path=settings.benchmarks_dir,
            exists=settings.benchmarks_path.exists(),
        ),
        DirectoryReadiness(
            name="results",
            relative_path=settings.results_dir,
            exists=settings.results_path.exists(),
        ),
    ]
    return HealthStatusResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        timestamp_utc=datetime.now(timezone.utc),
        cpp_engine_binary_present=runner.is_binary_available(),
        workspace_directories=directories,
    )


@router.get("/ready", response_model=ReadinessResponse)
def get_readiness(settings: Settings = Depends(get_settings)) -> ReadinessResponse:
    """Return readiness diagnostics for orchestration and C++ engine integration."""
    runner = CppEngineRunner(settings)
    checks = {
        "dataset_dir": settings.dataset_path.exists(),
        "experiments_dir": settings.experiments_path.exists(),
        "benchmarks_dir": settings.benchmarks_path.exists(),
        "results_dir": settings.results_path.exists(),
        "cpp_engine_binary": runner.is_binary_available(),
    }
    all_dirs_ready = all(
        checks[k] for k in ("dataset_dir", "experiments_dir", "benchmarks_dir", "results_dir")
    )
    message = (
        "API foundation ready; C++17 engine binary compiled."
        if checks["cpp_engine_binary"] and all_dirs_ready
        else "API foundation ready; C++17 engine binary not yet compiled."
    )
    return ReadinessResponse(
        ready=all_dirs_ready,
        checks=checks,
        message=message,
    )
