from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class TimingSummary:
    index_build_ms: float
    min_query_ms: float
    p25_query_ms: float
    median_query_ms: float
    mean_query_ms: float
    p75_query_ms: float
    iqr_query_ms: float
    p95_query_ms: float
    p99_query_ms: float
    max_query_ms: float
    std_query_ms: float
    mean_batch_ms: float
    throughput_qps: float
    trials: List[Dict[str, Any]]
    per_query_mean_ms: List[float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index_build_ms": self.index_build_ms,
            "min_query_ms": self.min_query_ms,
            "p25_query_ms": self.p25_query_ms,
            "median_query_ms": self.median_query_ms,
            "mean_query_ms": self.mean_query_ms,
            "p75_query_ms": self.p75_query_ms,
            "iqr_query_ms": self.iqr_query_ms,
            "p95_query_ms": self.p95_query_ms,
            "p99_query_ms": self.p99_query_ms,
            "max_query_ms": self.max_query_ms,
            "std_query_ms": self.std_query_ms,
            "mean_batch_ms": self.mean_batch_ms,
            "throughput_qps": self.throughput_qps,
            "trials": self.trials,
            "per_query_mean_ms": self.per_query_mean_ms,
        }


class TimingCollector:
    """Extracts and validates steady-clock C++17 query & build timings."""

    def collect(self, raw_cpp_output: Dict[str, Any]) -> TimingSummary:
        summary = raw_cpp_output.get("latency_summary_ms") or {}
        trials = list(raw_cpp_output.get("trials") or [])
        per_query_mean_ms = [
            float(val) for val in (raw_cpp_output.get("per_query_mean_ms") or [])
        ]

        return TimingSummary(
            index_build_ms=float(summary.get("index_build_ms", 0.0)),
            min_query_ms=float(summary.get("min_query_ms", 0.0)),
            p25_query_ms=float(summary.get("p25_query_ms", 0.0)),
            median_query_ms=float(summary.get("median_query_ms", 0.0)),
            mean_query_ms=float(summary.get("mean_query_ms", 0.0)),
            p75_query_ms=float(summary.get("p75_query_ms", 0.0)),
            iqr_query_ms=float(summary.get("iqr_query_ms", 0.0)),
            p95_query_ms=float(summary.get("p95_query_ms", 0.0)),
            p99_query_ms=float(summary.get("p99_query_ms", 0.0)),
            max_query_ms=float(summary.get("max_query_ms", 0.0)),
            std_query_ms=float(summary.get("std_query_ms", 0.0)),
            mean_batch_ms=float(summary.get("mean_batch_ms", 0.0)),
            throughput_qps=float(summary.get("throughput_qps", 0.0)),
            trials=trials,
            per_query_mean_ms=per_query_mean_ms,
        )
