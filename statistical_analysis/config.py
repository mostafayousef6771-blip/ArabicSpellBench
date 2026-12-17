from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

ANALYSIS_ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{2,63}$")
SUPPORTED_ALGORITHMS = ("bk_tree", "symspell", "trie_levenshtein")

try:
    import numpy as np  # type: ignore

    NUMPY_AVAILABLE = True
except ImportError:  # pragma: no cover - optional in minimal container
    np = None  # type: ignore
    NUMPY_AVAILABLE = False

try:
    import pandas as pd  # type: ignore

    PANDAS_AVAILABLE = True
except ImportError:  # pragma: no cover - optional in minimal container
    pd = None  # type: ignore
    PANDAS_AVAILABLE = False

try:
    import scipy.stats as scipy_stats  # type: ignore

    SCIPY_AVAILABLE = True
except ImportError:  # pragma: no cover - optional in minimal container
    scipy_stats = None  # type: ignore
    SCIPY_AVAILABLE = False

try:
    import matplotlib  # type: ignore

    MATPLOTLIB_AVAILABLE = True
except ImportError:  # pragma: no cover - optional in minimal container
    matplotlib = None  # type: ignore
    MATPLOTLIB_AVAILABLE = False


class AnalysisValidationError(Exception):
    """Raised when statistical analysis configuration or identifiers are invalid."""

    def __init__(self, message: str, *, code: str = "INVALID_ANALYSIS_CONFIG") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def validate_analysis_id(analysis_id: str) -> str:
    cleaned = analysis_id.strip()
    if not ANALYSIS_ID_PATTERN.match(cleaned):
        raise AnalysisValidationError(
            "analysis_id must be 3-64 characters of ASCII letters, digits, '_' or '-', starting with alphanumeric.",
            code="INVALID_ANALYSIS_ID",
        )
    return cleaned


def is_finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


@dataclass(frozen=True)
class AnalysisWorkspaceConfig:
    """Standalone workspace paths for statistical analysis without FastAPI coupling."""

    project_root: Path = field(default_factory=lambda: Path(__file__).resolve().parents[1])

    @property
    def dataset_dir(self) -> Path:
        return self.project_root / "dataset"

    @property
    def dataset_processed_path(self) -> Path:
        return self.dataset_dir / "processed"

    @property
    def dataset_manifests_path(self) -> Path:
        return self.dataset_dir / "manifests"

    @property
    def dataset_synthetic_errors_path(self) -> Path:
        return self.dataset_dir / "synthetic_errors"

    @property
    def dataset_splits_path(self) -> Path:
        return self.dataset_dir / "splits"

    @property
    def experiments_path(self) -> Path:
        return self.project_root / "experiments"

    @property
    def results_path(self) -> Path:
        return self.project_root / "results"


@dataclass(frozen=True)
class StatisticalAnalysisConfig:
    """Reproducible parameters controlling descriptive, CI, and hypothesis tests."""

    analysis_id: str = "analysis_default"
    experiment_ids: List[str] = field(default_factory=list)
    algorithms: List[str] = field(default_factory=lambda: list(SUPPORTED_ALGORITHMS))
    query_data_category_filter: Optional[str] = None
    alpha: float = 0.05
    confidence_level: float = 0.95
    bootstrap_resamples: int = 1000
    permutation_resamples: int = 2000
    random_seed: int = 42
    test_mode: Literal["wilcoxon", "permutation", "both"] = "both"
    generate_figures: bool = True

    def validate(self) -> None:
        validate_analysis_id(self.analysis_id)
        if not (0.0 < self.alpha < 0.5):
            raise AnalysisValidationError(
                "alpha must be strictly between 0.0 and 0.5.",
                code="INVALID_ALPHA",
            )
        if not (0.5 < self.confidence_level < 1.0):
            raise AnalysisValidationError(
                "confidence_level must be strictly between 0.5 and 1.0.",
                code="INVALID_CONFIDENCE_LEVEL",
            )
        if not (100 <= self.bootstrap_resamples <= 50000):
            raise AnalysisValidationError(
                "bootstrap_resamples must be between 100 and 50000.",
                code="INVALID_BOOTSTRAP_COUNT",
            )
        if not (100 <= self.permutation_resamples <= 50000):
            raise AnalysisValidationError(
                "permutation_resamples must be between 100 and 50000.",
                code="INVALID_PERMUTATION_COUNT",
            )
        for alg in self.algorithms:
            if alg not in SUPPORTED_ALGORITHMS:
                raise AnalysisValidationError(
                    f"Unsupported algorithm '{alg}'. Allowed: {', '.join(SUPPORTED_ALGORITHMS)}.",
                    code="INVALID_ALGORITHM",
                )
        if self.test_mode not in ("wilcoxon", "permutation", "both"):
            raise AnalysisValidationError(
                "test_mode must be 'wilcoxon', 'permutation', or 'both'.",
                code="INVALID_TEST_MODE",
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_id": self.analysis_id,
            "experiment_ids": list(self.experiment_ids),
            "algorithms": list(self.algorithms),
            "query_data_category_filter": self.query_data_category_filter,
            "alpha": self.alpha,
            "confidence_level": self.confidence_level,
            "bootstrap_resamples": self.bootstrap_resamples,
            "permutation_resamples": self.permutation_resamples,
            "random_seed": self.random_seed,
            "test_mode": self.test_mode,
            "generate_figures": self.generate_figures,
        }


def get_runtime_capabilities() -> Dict[str, Any]:
    return {
        "numpy_available": NUMPY_AVAILABLE,
        "pandas_available": PANDAS_AVAILABLE,
        "scipy_available": SCIPY_AVAILABLE,
        "matplotlib_available": MATPLOTLIB_AVAILABLE,
        "math_backend": "scipy+numpy" if (SCIPY_AVAILABLE and NUMPY_AVAILABLE) else "pure_python_exact",
    }
