from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends

from backend.app.core.config import Settings, get_settings
from backend.app.models.schemas import (
    AlgorithmId,
    AlgorithmSpec,
    EditDistanceMetric,
    ImplementationPhaseStatus,
    SystemArchitectureResponse,
)
from backend.app.services.engine_runner import CppEngineRunner

router = APIRouter(prefix="/system", tags=["System"])


def _count_files(directory_path) -> int:
    if not directory_path.exists():
        return 0
    return sum(
        1
        for item in directory_path.rglob("*")
        if item.is_file() and item.name != ".gitkeep"
    )


@router.get("/architecture", response_model=SystemArchitectureResponse)
def get_system_architecture(
    settings: Settings = Depends(get_settings),
) -> SystemArchitectureResponse:
    """Return registered algorithm contracts and real workspace artifact counts."""
    runner = CppEngineRunner(settings)
    availability = runner.check_algorithm_availability()
    bk_ready = availability.get(AlgorithmId.BK_TREE.value, False)
    sym_ready = availability.get(AlgorithmId.SYMSPELL.value, False)
    trie_ready = availability.get(AlgorithmId.TRIE_LEVENSHTEIN.value, False)

    algorithms: List[AlgorithmSpec] = [
        AlgorithmSpec(
            id=AlgorithmId.BK_TREE,
            display_name="BK-Tree (Burkhard-Keller Metric Tree)",
            theoretical_complexity_notes=(
                "Metric tree exploiting triangle inequality of edit distance; "
                "build O(N log N) average, query prunes branches outside [d-k, d+k]."
            ),
            status=(
                ImplementationPhaseStatus.READY
                if bk_ready
                else ImplementationPhaseStatus.SCAFFOLDED
            ),
            supported_metrics=[
                EditDistanceMetric.LEVENSHTEIN,
                EditDistanceMetric.DAMERAU_LEVENSHTEIN,
            ],
        ),
        AlgorithmSpec(
            id=AlgorithmId.SYMSPELL,
            display_name="SymSpell (Symmetric Delete Index)",
            theoretical_complexity_notes=(
                "Precomputes deletion variants up to max_edit_distance during indexing; "
                "trades memory footprint for O(1) hash lookup at query time (Levenshtein only)."
            ),
            status=(
                ImplementationPhaseStatus.READY
                if sym_ready
                else ImplementationPhaseStatus.SCAFFOLDED
            ),
            supported_metrics=[
                EditDistanceMetric.LEVENSHTEIN,
            ],
        ),
        AlgorithmSpec(
            id=AlgorithmId.TRIE_LEVENSHTEIN,
            display_name="Trie with Levenshtein Automaton",
            theoretical_complexity_notes=(
                "Shared-prefix Unicode codepoint Trie traversed synchronously with a lazy "
                "deterministic Levenshtein Automaton; eliminates redundant prefix DP rows and prunes dead branches."
            ),
            status=(
                ImplementationPhaseStatus.READY
                if trie_ready
                else ImplementationPhaseStatus.SCAFFOLDED
            ),
            supported_metrics=[EditDistanceMetric.LEVENSHTEIN],
        ),
    ]

    return SystemArchitectureResponse(
        platform_name="ArabicSpellBench",
        phase="Phase 10 — Integration, Testing & Finalization",
        scientific_integrity_policy=(
            "Zero fabricated datasets, simulated timings, or synthetic conclusions. "
            "BK-Tree, SymSpell, and Trie + Levenshtein Automaton execute natively in C++17 "
            "and are evaluated with paired Wilcoxon signed-rank, permutation, Holm-Bonferroni, and bootstrap CI tests."
        ),
        algorithms=algorithms,
        dataset_manifests_count=_count_files(settings.dataset_manifests_path),
        experiment_configs_count=_count_files(settings.experiments_path / "configs"),
        results_files_count=_count_files(settings.results_path / "raw"),
        cpp_engine_binary_present=runner.is_binary_available(),
    )
