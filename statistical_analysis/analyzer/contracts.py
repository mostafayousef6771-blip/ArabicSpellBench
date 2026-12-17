from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class StatisticalTestConfig:
    """Protocol for hypothesis testing across paired algorithm benchmark trials."""

    alpha: float = 0.05
    paired_test: Literal["wilcoxon", "permutation", "both", "friedman"] = "both"
    bootstrap_resamples: int = 1000
    permutation_resamples: int = 2000
    confidence_level: float = 0.95
    random_seed: int = 42
