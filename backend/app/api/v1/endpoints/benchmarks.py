from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    ArabicSpellBenchError,
    EngineExecutionError,
    EngineNotBuiltError,
    UnsupportedMetricError,
)
from backend.app.models.schemas import BenchmarkListResponse, BenchmarkRunRequest
from benchmarks.config import (
    BenchmarkEngineError,
    BenchmarkEngineNotBuiltError,
    BenchmarkExperimentConfig,
    BenchmarkMetricError,
    BenchmarkNormalizationConfig,
    BenchmarkValidationError,
    QuerySourceMode,
    SizePreset,
)
from benchmarks.runner import BenchmarkRunner
from benchmarks.serializer import BenchmarkResultSerializer

router = APIRouter(prefix="/benchmarks", tags=["Benchmarks"])


def _to_benchmark_config(req: BenchmarkRunRequest) -> BenchmarkExperimentConfig:
    return BenchmarkExperimentConfig(
        experiment_id=req.experiment_id,
        title=req.title,
        description=req.description,
        dataset_id=req.dataset_id,
        algorithms=[alg.value for alg in req.algorithms],
        distance_metric=req.distance_metric.value,
        max_edit_distance=req.max_edit_distance,
        top_k=req.top_k,
        symspell_prefix_length=req.symspell_prefix_length,
        warmup_runs=req.warmup_runs,
        measured_trials=req.measured_trials,
        size_preset=SizePreset(req.size_preset.value),
        dictionary_size_cap=req.dictionary_size_cap,
        query_source=QuerySourceMode(req.query_source.value),
        query_limit=req.query_limit,
        random_seed=req.random_seed,
        normalize_query=req.normalize_query,
        normalization_profile=BenchmarkNormalizationConfig(
            unicode_normalization=req.normalization_profile.unicode_normalization,
            normalize_alif=req.normalization_profile.normalize_alif,
            normalize_alif_maqsura=req.normalization_profile.normalize_alif_maqsura,
            normalize_ta_marbuta=req.normalization_profile.normalize_ta_marbuta,
            strip_diacritics=req.normalization_profile.strip_diacritics,
            strip_tatweel=req.normalization_profile.strip_tatweel,
            normalize_whitespace=req.normalization_profile.normalize_whitespace,
        ),
        run_bk_tree_damerau_ablation=req.run_bk_tree_damerau_ablation,
    )


@router.get("", response_model=BenchmarkListResponse)
def list_benchmarks(
    settings: Settings = Depends(get_settings),
) -> BenchmarkListResponse:
    """List persisted benchmark experiment summaries ordered chronologically."""
    serializer = BenchmarkResultSerializer(settings)
    items = serializer.list_summaries()
    return BenchmarkListResponse(experiments=items, count=len(items))


@router.post("/run")
def run_benchmark(
    request: BenchmarkRunRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Execute a reproducible C++17 benchmark across selected algorithms."""
    try:
        cfg = _to_benchmark_config(request)
        runner = BenchmarkRunner(settings)
        return runner.run_experiment(cfg)
    except BenchmarkValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=422,
        ) from exc
    except BenchmarkEngineNotBuiltError as exc:
        raise EngineNotBuiltError(exc.binary_path) from exc
    except BenchmarkMetricError as exc:
        raise UnsupportedMetricError(exc.algorithm, exc.metric, exc.reason) from exc
    except BenchmarkEngineError as exc:
        raise EngineExecutionError(
            exc.message, code=exc.code, status_code=exc.status_code
        ) from exc


@router.get("/{experiment_id}")
def get_benchmark_detail(
    experiment_id: str,
    include_raw: bool = Query(default=False),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Fetch a persisted benchmark experiment summary and optional raw payload."""
    serializer = BenchmarkResultSerializer(settings)
    try:
        summary = serializer.load_summary(experiment_id)
        if include_raw:
            raw = serializer.load_raw(experiment_id)
            return {"summary": summary, "raw": raw}
        return summary
    except BenchmarkValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=400,
        ) from exc
    except FileNotFoundError as exc:
        raise ArabicSpellBenchError(
            code="BENCHMARK_NOT_FOUND",
            message=str(exc),
            status_code=404,
        ) from exc


@router.get("/{experiment_id}/download")
def download_benchmark_artifact(
    experiment_id: str,
    format: str = Query(default="json"),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Download reproducible benchmark JSON/CSV/config artifacts safely."""
    serializer = BenchmarkResultSerializer(settings)
    try:
        target, download_name = serializer.resolve_download_artifact(experiment_id, format)
    except BenchmarkValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=400,
        ) from exc
    except ValueError as exc:
        raise ArabicSpellBenchError(
            code="INVALID_EXPORT_FORMAT",
            message=str(exc),
            status_code=400,
        ) from exc
    except FileNotFoundError as exc:
        raise ArabicSpellBenchError(
            code="BENCHMARK_ARTIFACT_NOT_FOUND",
            message=str(exc),
            status_code=404,
        ) from exc

    media_type = (
        "text/csv; charset=utf-8" if download_name.endswith(".csv") else "application/json; charset=utf-8"
    )
    return FileResponse(path=str(target), filename=download_name, media_type=media_type)
