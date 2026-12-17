"""Modular C++17 benchmark orchestration engine for ArabicSpellBench."""

from benchmarks.config import (
    ALLOWED_ALGORITHMS,
    ALLOWED_METRICS,
    SIZE_PRESET_CAPS,
    BenchmarkExperimentConfig,
    BenchmarkValidationError,
    FairnessAssessment,
    QuerySourceMode,
    SizePreset,
    validate_experiment_id,
    validate_scientific_fairness,
)
from benchmarks.runner import BenchmarkRunner

__all__ = [
    "ALLOWED_ALGORITHMS",
    "ALLOWED_METRICS",
    "SIZE_PRESET_CAPS",
    "BenchmarkExperimentConfig",
    "BenchmarkRunner",
    "BenchmarkValidationError",
    "FairnessAssessment",
    "QuerySourceMode",
    "SizePreset",
    "validate_experiment_id",
    "validate_scientific_fairness",
]
