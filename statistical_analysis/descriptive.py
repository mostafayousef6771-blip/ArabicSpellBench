from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from statistical_analysis.config import NUMPY_AVAILABLE, is_finite_number, np
from statistical_analysis.validator import ValidatedExperiment


def sanitize_float_series(values: Iterable[Any]) -> Tuple[List[float], int]:
    """Filter strictly finite floats, counting any NaN/Inf/invalid values transparently."""
    clean: List[float] = []
    dropped = 0
    for item in values:
        if is_finite_number(item):
            clean.append(float(item))
        else:
            dropped += 1
    return clean, dropped


def exact_quantile(sorted_vals: Sequence[float], q: float) -> Optional[float]:
    """Compute Type-7 linear interpolation quantile matching numpy.quantile(..., method='linear')."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return float(sorted_vals[0])
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def compute_numeric_summary(values: Sequence[Any]) -> Dict[str, Any]:
    """Compute comprehensive distribution statistics safely using NumPy when available."""
    clean, dropped = sanitize_float_series(values)
    n = len(clean)
    if n == 0:
        return {
            "count": 0,
            "dropped_non_finite": dropped,
            "mean": None,
            "median": None,
            "min": None,
            "max": None,
            "std": None,
            "variance": None,
            "q1": None,
            "q3": None,
            "iqr": None,
            "p90": None,
            "p95": None,
            "p99": None,
        }

    if NUMPY_AVAILABLE and np is not None:
        arr = np.asarray(clean, dtype=np.float64)
        mean_val = float(np.mean(arr))
        median_val = float(np.median(arr))
        min_val = float(np.min(arr))
        max_val = float(np.max(arr))
        if n >= 2:
            var_val = float(np.var(arr, ddof=1))
            std_val = float(np.std(arr, ddof=1))
        else:
            var_val = 0.0
            std_val = 0.0
        q1_val, q3_val, p90_val, p95_val, p99_val = [
            float(x) for x in np.quantile(arr, [0.25, 0.75, 0.90, 0.95, 0.99])
        ]
    else:
        ordered = sorted(clean)
        mean_val = sum(ordered) / float(n)
        median_val = exact_quantile(ordered, 0.50) or 0.0
        min_val = ordered[0]
        max_val = ordered[-1]
        if n >= 2:
            var_val = sum((x - mean_val) ** 2 for x in ordered) / float(n - 1)
            std_val = math.sqrt(var_val)
        else:
            var_val = 0.0
            std_val = 0.0
        q1_val = exact_quantile(ordered, 0.25) or 0.0
        q3_val = exact_quantile(ordered, 0.75) or 0.0
        p90_val = exact_quantile(ordered, 0.90) or 0.0
        p95_val = exact_quantile(ordered, 0.95) or 0.0
        p99_val = exact_quantile(ordered, 0.99) or 0.0

    return {
        "count": n,
        "dropped_non_finite": dropped,
        "mean": round(mean_val, 8),
        "median": round(median_val, 8),
        "min": round(min_val, 8),
        "max": round(max_val, 8),
        "std": round(std_val, 8),
        "variance": round(var_val, 8),
        "q1": round(q1_val, 8),
        "q3": round(q3_val, 8),
        "iqr": round(q3_val - q1_val, 8),
        "p90": round(p90_val, 8),
        "p95": round(p95_val, 8),
        "p99": round(p99_val, 8),
    }


class DescriptiveStatisticsCalculator:
    """Computes latency, build-time, separated memory, accuracy, and Dolan-Moré profiles."""

    def compute_run_descriptive(
        self,
        *,
        experiment: ValidatedExperiment,
        algorithm: str,
        run_payload: Dict[str, Any],
        accuracy_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        timing = run_payload.get("timing") or {}
        memory = run_payload.get("memory") or {}
        correctness = run_payload.get("correctness") or {}
        predictions = run_payload.get("predictions") or []

        per_query = timing.get("per_query_mean_ms") or []
        latency_dist = compute_numeric_summary(per_query)
        trial_means = [
            float(t["mean_query_ms"])
            for t in (timing.get("trials") or [])
            if isinstance(t, dict) and is_finite_number(t.get("mean_query_ms"))
        ]
        trial_summary = compute_numeric_summary(trial_means)

        build_ms = float(timing["index_build_ms"]) if is_finite_number(timing.get("index_build_ms")) else None
        throughput_qps = (
            float(timing["throughput_qps"])
            if is_finite_number(timing.get("throughput_qps"))
            else (
                round(1000.0 / latency_dist["mean"], 4)
                if latency_dist["mean"] and latency_dist["mean"] > 0.0
                else None
            )
        )

        # Strictly keep estimated index structure memory separate from OS Peak RSS.
        heap_bytes = int(memory.get("index_heap_bytes", 0))
        rss_bytes = int(memory.get("peak_rss_bytes", 0))
        memory_block = {
            "index_heap_bytes": heap_bytes,
            "index_heap_mb": round(heap_bytes / (1024.0 * 1024.0), 6),
            "index_heap_measurement_type": "estimated_index_structure",
            "index_heap_is_estimated": bool(memory.get("memory_is_estimated", True)),
            "peak_rss_bytes": rss_bytes,
            "peak_rss_mb": round(rss_bytes / (1024.0 * 1024.0), 4),
            "peak_rss_measurement_type": "os_measured_process_peak_rss",
            "peak_rss_is_estimated": False,
            "calculation_notes": str(memory.get("calculation_notes", "")),
            "structural_counts": dict(memory.get("structural_counts") or {}),
        }

        total_queries = int(correctness.get("evaluated_queries") or len(predictions) or experiment.query_count)
        empty_results = int(correctness.get("empty_result_queries", 0))
        no_result_rate = (
            round(empty_results / float(total_queries), 6) if total_queries > 0 else None
        )

        if accuracy_override is not None:
            accuracy_block = accuracy_override
        else:
            gt_available = bool(correctness.get("ground_truth_available", False))
            accuracy_block = {
                "ground_truth_available": gt_available,
                "evaluated_queries": total_queries,
                "top_1_accuracy": correctness.get("top_1_accuracy") if gt_available else None,
                "top_3_accuracy": None,
                "top_5_accuracy": None,
                "top_k_accuracy": correctness.get("top_k_accuracy") if gt_available else None,
                "mrr": correctness.get("mrr") if gt_available else None,
                "precision_at_k": None,
                "recall_at_k": correctness.get("top_k_accuracy") if gt_available else None,
                "candidate_recall_at_max_edit_distance": correctness.get("recall_at_max_edit_distance")
                if gt_available
                else None,
                "no_result_rate": no_result_rate,
                "empty_result_queries": empty_results,
                "top_k": experiment.top_k,
            }

        return {
            "experiment_id": experiment.experiment_id,
            "algorithm": algorithm,
            "metric": str(run_payload.get("metric") or experiment.distance_metric),
            "prefix_length": run_payload.get("prefix_length"),
            "comparable_to_primary": bool(run_payload.get("comparable_to_primary", True)),
            "is_ablation_isolated": bool(run_payload.get("is_ablation_isolated", False)),
            "dictionary_size": experiment.selected_dictionary_count,
            "query_count": experiment.query_count,
            "query_data_category": experiment.query_data_category,
            "latency_ms": latency_dist,
            "trial_mean_latency_ms": trial_summary,
            "index_construction": {
                "build_time_ms": round(build_ms, 6) if build_ms is not None else None,
                "runs_observed": 1,
                "median_build_ms": round(build_ms, 6) if build_ms is not None else None,
                "iqr_build_ms": 0.0 if build_ms is not None else None,
            },
            "throughput_qps": throughput_qps,
            "memory": memory_block,
            "accuracy": accuracy_block,
            "search_work": {
                "total_states_visited": int(correctness.get("total_states_visited", 0)),
                "total_transitions_evaluated": int(correctness.get("total_transitions_evaluated", 0)),
                "total_branches_pruned": int(correctness.get("total_branches_pruned", 0)),
            },
        }

    def aggregate_across_runs(
        self,
        *,
        algorithm: str,
        per_run_summaries: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Aggregate build-time and separated memory distributions across multiple runs."""
        build_vals = [
            r["index_construction"]["build_time_ms"]
            for r in per_run_summaries
            if r["index_construction"]["build_time_ms"] is not None
        ]
        heap_vals = [r["memory"]["index_heap_bytes"] for r in per_run_summaries]
        rss_vals = [r["memory"]["peak_rss_bytes"] for r in per_run_summaries]
        median_lat_vals = [
            r["latency_ms"]["median"] for r in per_run_summaries if r["latency_ms"]["median"] is not None
        ]
        return {
            "algorithm": algorithm,
            "runs_count": len(per_run_summaries),
            "build_time_ms_summary": compute_numeric_summary(build_vals),
            "index_heap_bytes_summary": {
                "measurement_type": "estimated_index_structure",
                **compute_numeric_summary(heap_vals),
            },
            "peak_rss_bytes_summary": {
                "measurement_type": "os_measured_process_peak_rss",
                **compute_numeric_summary(rss_vals),
            },
            "median_query_ms_across_runs": compute_numeric_summary(median_lat_vals),
        }

    @staticmethod
    def compute_dolan_more_profiles(
        experiment: ValidatedExperiment,
        algorithms: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Compute genuine Dolan-Moré performance profiles P(r_{p,s} <= tau) across paired queries."""
        selected_algs = [
            alg
            for alg in (algorithms or list(experiment.primary_runs.keys()))
            if alg in experiment.primary_runs
        ]
        if len(selected_algs) < 2:
            return {
                "available": False,
                "reason": "At least two comparable primary algorithms are required for Dolan-Moré profiles.",
                "taus": [],
                "series": [],
            }

        vectors: Dict[str, List[float]] = {}
        min_len: Optional[int] = None
        for alg in selected_algs:
            pq = (experiment.primary_runs[alg].get("timing") or {}).get("per_query_mean_ms") or []
            clean, _ = sanitize_float_series(pq)
            if not clean:
                return {
                    "available": False,
                    "reason": f"Algorithm '{alg}' has no per-query latency vector.",
                    "taus": [],
                    "series": [],
                }
            vectors[alg] = clean
            min_len = len(clean) if min_len is None else min(min_len, len(clean))

        if not min_len or min_len <= 0:
            return {
                "available": False,
                "reason": "Paired query vector length is 0.",
                "taus": [],
                "series": [],
            }

        # Enforce identical query count across profiles
        for alg in selected_algs:
            if len(vectors[alg]) != min_len:
                return {
                    "available": False,
                    "reason": "Algorithms have mismatched per-query vector lengths.",
                    "taus": [],
                    "series": [],
                }

        ratios_by_alg: Dict[str, List[float]] = {alg: [] for alg in selected_algs}
        max_ratio = 1.0
        for qi in range(min_len):
            row_vals = [max(vectors[alg][qi], 1e-9) for alg in selected_algs]
            best = min(row_vals)
            for alg, val in zip(selected_algs, row_vals):
                ratio = val / best
                ratios_by_alg[alg].append(ratio)
                if ratio > max_ratio:
                    max_ratio = ratio

        capped_max = min(max(max_ratio, 1.5), 25.0)
        taus = [round(1.0 + (capped_max - 1.0) * (i / 24.0), 4) for i in range(25)]
        series: List[Dict[str, Any]] = []
        for tau in taus:
            row: Dict[str, Any] = {"tau": tau}
            for alg in selected_algs:
                solved = sum(1 for r in ratios_by_alg[alg] if r <= tau)
                row[alg] = round(solved / float(min_len), 6)
            series.append(row)

        return {
            "available": True,
            "query_count": min_len,
            "algorithms": selected_algs,
            "taus": taus,
            "series": series,
            "best_tau_1_win_fraction": {
                alg: round(sum(1 for r in ratios_by_alg[alg] if r <= 1.0 + 1e-12) / float(min_len), 6)
                for alg in selected_algs
            },
        }
