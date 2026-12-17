from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import ArabicSpellBenchError
from backend.app.models.schemas import (
    AblationAnalysisRequest,
    ScalingAnalysisRequest,
    StatisticalAnalysisListResponse,
    StatisticalAnalysisRunRequest,
)
from statistical_analysis.config import (
    AnalysisValidationError,
    StatisticalAnalysisConfig,
)
from statistical_analysis.report import StatisticalAnalysisPipeline

router = APIRouter(prefix="/analysis", tags=["Statistical Analysis"])


@router.get("/experiments")
def get_analysis_experiment_inventory(
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """List valid analysis-ready experiments and explicitly preserved excluded experiments."""
    pipeline = StatisticalAnalysisPipeline(settings)
    return pipeline.get_experiment_inventory()


@router.get("", response_model=StatisticalAnalysisListResponse)
def list_saved_analyses(
    settings: Settings = Depends(get_settings),
) -> StatisticalAnalysisListResponse:
    """List persisted Phase 09 statistical analysis reports."""
    pipeline = StatisticalAnalysisPipeline(settings)
    items = pipeline.list_saved_analyses()
    return StatisticalAnalysisListResponse(analyses=items, count=len(items))


@router.post("/run")
def run_statistical_analysis(
    request: StatisticalAnalysisRunRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Execute complete Phase 09 descriptive, CI, hypothesis, scaling, ablation, and figure analysis."""
    pipeline = StatisticalAnalysisPipeline(settings)
    cfg = StatisticalAnalysisConfig(
        analysis_id=request.analysis_id,
        experiment_ids=request.experiment_ids,
        algorithms=[alg.value for alg in request.algorithms],
        query_data_category_filter=request.query_data_category_filter,
        alpha=request.alpha,
        confidence_level=request.confidence_level,
        bootstrap_resamples=request.bootstrap_resamples,
        permutation_resamples=request.permutation_resamples,
        random_seed=request.random_seed,
        test_mode=request.test_mode.value,  # type: ignore[arg-type]
        generate_figures=request.generate_figures,
    )
    try:
        return pipeline.run_full_analysis(cfg)
    except AnalysisValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=422,
        ) from exc


@router.post("/scaling")
def run_scaling_analysis(
    request: ScalingAnalysisRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Compute dictionary-cardinality scaling curves and log-log OLS exponents."""
    pipeline = StatisticalAnalysisPipeline(settings)
    try:
        return pipeline.run_scaling_only(
            experiment_ids=request.experiment_ids or None,
            dataset_id=request.dataset_id,
            distance_metric=request.distance_metric.value,
            max_edit_distance=request.max_edit_distance,
            query_data_category=request.query_data_category,
        )
    except AnalysisValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=422,
        ) from exc


@router.post("/ablation")
def run_ablation_analysis(
    request: AblationAnalysisRequest,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Compute controlled single-factor ablation comparisons and report confounded exclusions."""
    pipeline = StatisticalAnalysisPipeline(settings)
    try:
        return pipeline.run_ablation_only(experiment_ids=request.experiment_ids or None)
    except AnalysisValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=422,
        ) from exc


@router.get("/{analysis_id}")
def get_saved_analysis_report(
    analysis_id: str,
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Fetch a persisted statistical analysis report JSON."""
    pipeline = StatisticalAnalysisPipeline(settings)
    try:
        return pipeline.load_saved_analysis(analysis_id)
    except AnalysisValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=400,
        ) from exc
    except FileNotFoundError as exc:
        raise ArabicSpellBenchError(
            code="ANALYSIS_NOT_FOUND",
            message=str(exc),
            status_code=404,
        ) from exc


@router.get("/{analysis_id}/download")
def download_analysis_artifact(
    analysis_id: str,
    artifact: str = Query(default="report_json"),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Download research CSV/JSON tables, report JSON, or PNG/PDF figures safely."""
    pipeline = StatisticalAnalysisPipeline(settings)
    try:
        target, filename = pipeline.resolve_download_artifact(analysis_id, artifact)
    except AnalysisValidationError as exc:
        raise ArabicSpellBenchError(
            code=exc.code,
            message=exc.message,
            status_code=400,
        ) from exc
    except ValueError as exc:
        raise ArabicSpellBenchError(
            code="INVALID_EXPORT_ARTIFACT",
            message=str(exc),
            status_code=400,
        ) from exc
    except FileNotFoundError as exc:
        raise ArabicSpellBenchError(
            code="ANALYSIS_ARTIFACT_NOT_FOUND",
            message=str(exc),
            status_code=404,
        ) from exc

    if filename.endswith(".csv"):
        media_type = "text/csv; charset=utf-8"
    elif filename.endswith(".png"):
        media_type = "image/png"
    elif filename.endswith(".pdf"):
        media_type = "application/pdf"
    else:
        media_type = "application/json; charset=utf-8"

    return FileResponse(path=str(target), filename=filename, media_type=media_type)
