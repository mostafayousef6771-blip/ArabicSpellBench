from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkProtocol:
    """Standardized execution protocol for reproducible C++17 algorithm trials."""

    warmup_iterations: int = 2
    measured_trials: int = 5
    pin_single_thread: bool = True
    capture_peak_rss: bool = True
    output_format: str = "json"
