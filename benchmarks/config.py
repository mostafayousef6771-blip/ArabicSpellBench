from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Dict, List, Optional

EXPERIMENT_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$")

ALLOWED_ALGORITHMS = ("bk_tree", "symspell", "trie_levenshtein")
ALLOWED_METRICS = ("levenshtein", "damerau_levenshtein")


def resolve_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


@dataclass
class BenchmarkWorkspaceConfig:
    """Standalone workspace paths compatible with backend.app.core.config.Settings."""

    project_root: Path = field(default_factory=resolve_repo_root)
    cpp_engine_binary: str = "cpp_engine/build/arabic_spell_bench_cli"
    dataset_dir: str = "dataset"
    experiments_dir: str = "experiments"
    results_dir: str = "results"

    def _resolve(self, p: str) -> Path:
        cand = Path(p)
        return cand if cand.is_absolute() else (self.project_root / cand).resolve()

    @property
    def cpp_engine_binary_path(self) -> Path:
        base = self._resolve(self.cpp_engine_binary)
        if base.exists():
            return base
        if not base.suffix:
            exe_candidate = base.with_suffix(".exe")
            if exe_candidate.exists():
                return exe_candidate
        return base

    @property
    def dataset_path(self) -> Path:
        return self._resolve(self.dataset_dir)

    @property
    def dataset_processed_path(self) -> Path:
        return self.dataset_path / "processed"

    @property
    def dataset_manifests_path(self) -> Path:
        return self.dataset_path / "manifests"

    @property
    def dataset_synthetic_errors_path(self) -> Path:
        return self.dataset_path / "synthetic_errors"

    @property
    def dataset_splits_path(self) -> Path:
        return self.dataset_path / "splits"

    @property
    def experiments_path(self) -> Path:
        return self._resolve(self.experiments_dir)

    @property
    def results_path(self) -> Path:
        return self._resolve(self.results_dir)


class SizePreset(str, Enum):
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"
    FULL = "full"
    CUSTOM = "custom"


SIZE_PRESET_CAPS: Dict[str, Optional[int]] = {
    SizePreset.SMALL.value: 1_000,
    SizePreset.MEDIUM.value: 10_000,
    SizePreset.LARGE.value: 50_000,
    SizePreset.FULL.value: None,
}


class QuerySourceMode(str, Enum):
    AUTO = "auto"
    SYNTHETIC_ERRORS = "synthetic_errors"
    TEST_SPLIT = "test_split"
    CORPUS_SAMPLE = "corpus_sample"


class BenchmarkValidationError(Exception):
    """Raised when benchmark configuration violates schema or scientific fairness rules."""

    def __init__(self, message: str, code: str = "BENCHMARK_VALIDATION_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class BenchmarkEngineNotBuiltError(Exception):
    def __init__(self, binary_path: str) -> None:
        posix_path = PurePosixPath(binary_path)
        windows_path = PureWindowsPath(binary_path)

        if posix_path.is_absolute():
            safe_display = posix_path.name
        elif windows_path.is_absolute():
            safe_display = windows_path.name
        else:
            safe_display = binary_path

        super().__init__(
            f"C++17 benchmark executable not found at '{safe_display}'."
        )
        self.binary_path = safe_display


class BenchmarkMetricError(Exception):
    def __init__(self, algorithm: str, metric: str, reason: str) -> None:
        super().__init__(reason)
        self.algorithm = algorithm
        self.metric = metric
        self.reason = reason


class BenchmarkEngineError(Exception):
    def __init__(
        self, message: str, code: str = "CPP_BENCHMARK_ERROR", status_code: int = 500
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def validate_experiment_id(experiment_id: str) -> str:
    cleaned = (experiment_id or "").strip()
    if not EXPERIMENT_ID_PATTERN.match(cleaned):
        raise BenchmarkValidationError(
            "Experiment ID must match ^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$ (3-64 alphanumeric, '_' or '-' chars).",
            code="INVALID_EXPERIMENT_ID",
        )
    return cleaned


@dataclass(frozen=True)
class BenchmarkNormalizationConfig:
    unicode_normalization: Optional[str] = "NFC"
    normalize_alif: bool = False
    normalize_alif_maqsura: bool = False
    normalize_ta_marbuta: bool = False
    strip_diacritics: bool = False
    strip_tatweel: bool = True
    normalize_whitespace: bool = True

    def to_dict(self) -> Dict[str, object]:
        return {
            "unicode_normalization": self.unicode_normalization,
            "normalize_alif": self.normalize_alif,
            "normalize_alif_maqsura": self.normalize_alif_maqsura,
            "normalize_ta_marbuta": self.normalize_ta_marbuta,
            "strip_diacritics": self.strip_diacritics,
            "strip_tatweel": self.strip_tatweel,
            "normalize_whitespace": self.normalize_whitespace,
        }


@dataclass(frozen=True)
class BenchmarkExperimentConfig:
    experiment_id: str
    title: str
    dataset_id: str
    algorithms: List[str] = field(
        default_factory=lambda: ["bk_tree", "symspell", "trie_levenshtein"]
    )
    distance_metric: str = "levenshtein"
    max_edit_distance: int = 2
    top_k: int = 5
    symspell_prefix_length: int = 7
    warmup_runs: int = 2
    measured_trials: int = 5
    size_preset: SizePreset = SizePreset.FULL
    dictionary_size_cap: Optional[int] = None
    query_source: QuerySourceMode = QuerySourceMode.AUTO
    query_limit: int = 250
    random_seed: int = 42
    normalize_query: bool = True
    normalization_profile: BenchmarkNormalizationConfig = field(
        default_factory=BenchmarkNormalizationConfig
    )
    run_bk_tree_damerau_ablation: bool = False
    description: Optional[str] = None
    timeout_seconds: float = 120.0

    def resolved_dictionary_cap(self) -> Optional[int]:
        if self.size_preset == SizePreset.CUSTOM:
            return self.dictionary_size_cap
        return SIZE_PRESET_CAPS.get(self.size_preset.value)

    def to_dict(self) -> Dict[str, object]:
        return {
            "experiment_id": self.experiment_id,
            "title": self.title,
            "description": self.description,
            "dataset_id": self.dataset_id,
            "algorithms": list(self.algorithms),
            "distance_metric": self.distance_metric,
            "max_edit_distance": self.max_edit_distance,
            "top_k": self.top_k,
            "symspell_prefix_length": self.symspell_prefix_length,
            "warmup_runs": self.warmup_runs,
            "measured_trials": self.measured_trials,
            "size_preset": self.size_preset.value,
            "dictionary_size_cap": self.resolved_dictionary_cap(),
            "query_source": self.query_source.value,
            "query_limit": self.query_limit,
            "random_seed": self.random_seed,
            "normalize_query": self.normalize_query,
            "normalization_profile": self.normalization_profile.to_dict(),
            "run_bk_tree_damerau_ablation": self.run_bk_tree_damerau_ablation,
        }


@dataclass(frozen=True)
class FairnessAssessment:
    is_fair_primary_comparison: bool
    primary_metric: str
    primary_algorithms: List[str]
    separate_damerau_ablation: bool
    warnings: List[str]
    notes: List[str]


def validate_benchmark_config(config: BenchmarkExperimentConfig) -> FairnessAssessment:
    validate_experiment_id(config.experiment_id)

    if not config.dataset_id or not config.dataset_id.strip():
        raise BenchmarkValidationError(
            "dataset_id is required to load a verified Arabic corpus.",
            code="DATASET_REQUIRED",
        )

    if not config.algorithms:
        raise BenchmarkValidationError(
            "Select at least one algorithm (bk_tree, symspell, trie_levenshtein).",
            code="ALGORITHMS_REQUIRED",
        )

    deduped_algs: List[str] = []
    for alg in config.algorithms:
        if alg not in ALLOWED_ALGORITHMS:
            raise BenchmarkValidationError(
                f"Unsupported algorithm '{alg}'. Allowed: {', '.join(ALLOWED_ALGORITHMS)}.",
                code="INVALID_ALGORITHM",
            )
        if alg not in deduped_algs:
            deduped_algs.append(alg)

    if config.distance_metric not in ALLOWED_METRICS:
        raise BenchmarkValidationError(
            f"Unsupported distance_metric '{config.distance_metric}'.",
            code="INVALID_METRIC",
        )

    if config.max_edit_distance < 0 or config.max_edit_distance > 4:
        raise BenchmarkValidationError(
            "max_edit_distance must be between 0 and 4.",
            code="INVALID_EDIT_DISTANCE",
        )
    if config.top_k < 1 or config.top_k > 50:
        raise BenchmarkValidationError("top_k must be between 1 and 50", code="INVALID_TOP_K")
    if config.symspell_prefix_length < 1 or config.symspell_prefix_length > 64:
        raise BenchmarkValidationError(
            "symspell_prefix_length must be between 1 and 64.",
            code="INVALID_PREFIX_LENGTH",
        )
    if config.warmup_runs < 0 or config.warmup_runs > 50:
        raise BenchmarkValidationError(
            "warmup_runs must be between 0 and 50.",
            code="INVALID_WARMUP_RUNS",
        )
    if config.measured_trials < 1 or config.measured_trials > 100:
        raise BenchmarkValidationError(
            "measured_trials must be between 1 and 100.",
            code="INVALID_MEASURED_TRIALS",
        )
    if config.query_limit < 1 or config.query_limit > 50_000:
        raise BenchmarkValidationError(
            "query_limit must be between 1 and 50000.",
            code="INVALID_QUERY_LIMIT",
        )

    cap = config.resolved_dictionary_cap()
    if cap is not None and cap < 1:
        raise BenchmarkValidationError(
            "dictionary_size_cap must be >= 1 when specified.",
            code="INVALID_SIZE_CAP",
        )

    return validate_scientific_fairness(
        algorithms=deduped_algs,
        distance_metric=config.distance_metric,
        symspell_prefix_length=config.symspell_prefix_length,
        run_bk_tree_damerau_ablation=config.run_bk_tree_damerau_ablation,
    )


def validate_scientific_fairness(
    *,
    algorithms: List[str],
    distance_metric: str,
    symspell_prefix_length: int,
    run_bk_tree_damerau_ablation: bool = False,
) -> FairnessAssessment:
    warnings: List[str] = []
    notes: List[str] = []

    if distance_metric == "damerau_levenshtein":
        unsupported = [a for a in algorithms if a in ("symspell", "trie_levenshtein")]
        if unsupported:
            raise BenchmarkValidationError(
                "Scientific fairness violation: 'damerau_levenshtein' cannot be used as the "
                "cross-algorithm comparison metric because SymSpell and Trie + Levenshtein Automaton "
                "support only standard Levenshtein distance. Use 'levenshtein' for the primary "
                "comparison and optionally enable run_bk_tree_damerau_ablation for an isolated BK-Tree study.",
                code="UNFAIR_METRIC_COMPARISON",
            )
        if algorithms != ["bk_tree"]:
            raise BenchmarkValidationError(
                "Damerau-Levenshtein standalone runs are restricted exclusively to bk_tree.",
                code="UNFAIR_METRIC_COMPARISON",
            )
        warnings.append(
            "Isolated BK-Tree Damerau-Levenshtein ablation: results are NOT directly comparable "
            "to Levenshtein-only runs from SymSpell or Trie + Levenshtein Automaton."
        )
        return FairnessAssessment(
            is_fair_primary_comparison=False,
            primary_metric="damerau_levenshtein",
            primary_algorithms=["bk_tree"],
            separate_damerau_ablation=False,
            warnings=warnings,
            notes=[
                "Metric: unrestricted Lowrance-Wagner Damerau-Levenshtein (BK-Tree only)."
            ],
        )

    notes.append(
        "Primary cross-algorithm comparison uses standard Levenshtein distance across identical "
        "dictionary entries, query batches, normalization profile, max_edit_distance, and top_k."
    )
    if "symspell" in algorithms:
        notes.append(
            f"SymSpell-specific parameter recorded explicitly: prefix_length={symspell_prefix_length}."
        )
    if run_bk_tree_damerau_ablation:
        notes.append(
            "Separate BK-Tree Damerau-Levenshtein ablation enabled; isolated from primary Levenshtein rankings."
        )

    return FairnessAssessment(
        is_fair_primary_comparison=True,
        primary_metric="levenshtein",
        primary_algorithms=list(algorithms),
        separate_damerau_ablation=run_bk_tree_damerau_ablation,
        warnings=warnings,
        notes=notes,
    )