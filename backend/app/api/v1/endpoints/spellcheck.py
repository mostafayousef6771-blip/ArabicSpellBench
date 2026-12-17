from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AlgorithmNotImplementedError,
    DatasetNotFoundError,
    DatasetValidationError,
    UnsupportedMetricError,
)
from backend.app.models.schemas import (
    AlgorithmId,
    EditDistanceMetric,
    IndexStatisticsSchema,
    SpellCheckAvailabilityResponse,
    SpellCheckCandidate,
    SpellCheckRequest,
    SpellCheckResponse,
    SpellCheckTokenResult,
)
from backend.app.services.dataset_pipeline.ingestion import (
    IngestionValidationError,
    confine_path,
    validate_dataset_id,
)
from backend.app.services.engine_runner import CppEngineRunner

router = APIRouter(prefix="/spellcheck", tags=["Spell Checker"])

MAX_QUERY_TOKENS = 50


@router.get("/availability", response_model=SpellCheckAvailabilityResponse)
def get_spellcheck_availability(
    settings: Settings = Depends(get_settings),
) -> SpellCheckAvailabilityResponse:
    """Report live C++17 engine availability and per-algorithm readiness flags."""
    runner = CppEngineRunner(settings)
    health = runner.probe_health()
    availability = runner.check_algorithm_availability()

    engine_version = None
    phase = None
    capabilities = {}
    if health.available and isinstance(health.raw_info, dict):
        engine_version = health.raw_info.get("version")
        phase = health.raw_info.get("phase")
        raw_caps = health.raw_info.get("capabilities")
        if isinstance(raw_caps, dict):
            capabilities = raw_caps

    return SpellCheckAvailabilityResponse(
        cpp_engine_binary_present=runner.is_binary_available(),
        engine_version=engine_version,
        phase=phase,
        algorithms=availability,
        capabilities=capabilities,
    )


@router.post("", response_model=SpellCheckResponse)
def run_spell_check(
    request: SpellCheckRequest,
    settings: Settings = Depends(get_settings),
) -> SpellCheckResponse:
    """Execute approximate spell correction via the compiled C++17 engine against a registered corpus."""
    if request.algorithm not in (
        AlgorithmId.BK_TREE,
        AlgorithmId.SYMSPELL,
        AlgorithmId.TRIE_LEVENSHTEIN,
    ):
        raise AlgorithmNotImplementedError(request.algorithm.value)

    if (
        request.algorithm == AlgorithmId.SYMSPELL
        and request.distance_metric != EditDistanceMetric.LEVENSHTEIN
    ):
        raise UnsupportedMetricError(
            algorithm=request.algorithm.value,
            metric=request.distance_metric.value,
            reason=(
                "SymSpell supports only 'levenshtein' distance; "
                "'damerau_levenshtein' is rejected because symmetric-delete candidate "
                "generation does not guarantee completeness for unrestricted transpositions."
            ),
        )

    if (
        request.algorithm == AlgorithmId.TRIE_LEVENSHTEIN
        and request.distance_metric != EditDistanceMetric.LEVENSHTEIN
    ):
        raise UnsupportedMetricError(
            algorithm=request.algorithm.value,
            metric=request.distance_metric.value,
            reason=(
                "Trie + Levenshtein Automaton supports only 'levenshtein' distance; "
                "'damerau_levenshtein' is rejected because standard Levenshtein automaton "
                "transitions do not model transpositions."
            ),
        )

    if not request.dataset_id or not request.dataset_id.strip():
        raise DatasetValidationError(
            "Select an uploaded corpus dataset_id to build the dictionary index. "
            "Upload a corpus in Dataset Management first if none is registered.",
            code="DATASET_REQUIRED",
            status_code=422,
        )

    try:
        clean_dataset_id = validate_dataset_id(request.dataset_id)
    except IngestionValidationError as exc:
        raise DatasetValidationError(
            exc.message, code=exc.code, status_code=exc.status_code
        ) from exc

    manifest_path = confine_path(
        settings.dataset_manifests_path,
        settings.dataset_manifests_path / f"{clean_dataset_id}.json",
    )
    processed_path = confine_path(
        settings.dataset_processed_path,
        settings.dataset_processed_path / f"{clean_dataset_id}.jsonl",
    )
    if not manifest_path.is_file() or not processed_path.is_file():
        raise DatasetNotFoundError(clean_dataset_id)

    tokens: List[str] = [tok for tok in request.text.strip().split() if tok]
    if not tokens:
        raise DatasetValidationError(
            "Query text must contain at least one non-whitespace token.",
            code="EMPTY_QUERY_TEXT",
            status_code=422,
        )
    if len(tokens) > MAX_QUERY_TOKENS:
        raise DatasetValidationError(
            f"Spell check requests support up to {MAX_QUERY_TOKENS} whitespace tokens at once.",
            code="TOO_MANY_QUERY_TOKENS",
            status_code=422,
        )

    runner = CppEngineRunner(settings)
    raw = runner.run_spell_check(
        algorithm=request.algorithm,
        dictionary_path=processed_path,
        queries=tokens,
        max_edit_distance=request.max_edit_distance,
        distance_metric=request.distance_metric,
        top_k=request.top_k,
        normalization_profile=request.normalization_profile,
        prefix_length=request.prefix_length,
    )

    suggestions: List[SpellCheckTokenResult] = []
    for item in raw.get("results", []):
        candidates = [
            SpellCheckCandidate(
                term=str(c["term"]),
                normalized_term=str(c.get("normalized_term", c["term"])),
                edit_distance=int(c["edit_distance"]),
                similarity_score=float(c.get("similarity_score", 0.0)),
                frequency=c.get("frequency"),
            )
            for c in item.get("candidates", [])
        ]
        suggestions.append(
            SpellCheckTokenResult(
                token=str(item["query"]),
                normalized_token=str(item.get("normalized_query", item["query"])),
                elapsed_ms=round(float(item.get("elapsed_microseconds", 0.0)) / 1000.0, 4),
                states_visited=int(item.get("states_visited", 0)),
                transitions_evaluated=int(item.get("transitions_evaluated", 0)),
                branches_pruned=int(item.get("branches_pruned", 0)),
                candidates=candidates,
            )
        )

    raw_stats = raw.get("index_statistics", {})
    stats = IndexStatisticsSchema(
        entry_count=int(raw_stats.get("entry_count", 0)),
        unique_normalized_count=int(raw_stats.get("unique_normalized_count", 0)),
        node_count=int(raw_stats.get("node_count", 0)),
        tree_depth=int(raw_stats.get("tree_depth", 0)),
        edge_count=int(raw_stats.get("edge_count", 0)),
        terminal_node_count=int(raw_stats.get("terminal_node_count", 0)),
        prefix_length=int(raw_stats.get("prefix_length", 0)),
        delete_key_count=int(raw_stats.get("delete_key_count", 0)),
        delete_association_count=int(raw_stats.get("delete_association_count", 0)),
        max_bucket_size=int(raw_stats.get("max_bucket_size", 0)),
        generated_delete_variants=int(raw_stats.get("generated_delete_variants", 0)),
        memory_usage_bytes=int(raw_stats.get("memory_usage_bytes", 0)),
        memory_is_estimated=bool(raw_stats.get("memory_is_estimated", True)),
        memory_calculation_notes=str(raw_stats.get("memory_calculation_notes", "")),
        build_duration_ms=float(raw_stats.get("build_duration_ms", 0.0)),
        has_frequency_data=bool(raw_stats.get("has_frequency_data", False)),
        is_built=bool(raw_stats.get("is_built", False)),
    )

    return SpellCheckResponse(
        dataset_id=clean_dataset_id,
        query_tokens=len(suggestions),
        algorithm=request.algorithm,
        distance_metric=request.distance_metric,
        prefix_length=raw.get("prefix_length"),
        elapsed_ms=round(float(raw.get("elapsed_microseconds", 0.0)) / 1000.0, 4),
        suggestions=suggestions,
        index_statistics=stats,
    )
