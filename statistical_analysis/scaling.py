from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from statistical_analysis.config import SCIPY_AVAILABLE, scipy_stats
from statistical_analysis.validator import ValidatedExperiment

THEORETICAL_COMPLEXITY = {
    "bk_tree": "Metric-tree query scales sub-linearly in favorable edit thresholds but degrades toward O(N^beta) with beta in (0.5, 1.0] as k increases; build O(N log N) average.",
    "symspell": "Precomputed symmetric-delete lookup achieves near O(1) dictionary-size query scaling (beta ~ 0) on hash keys, at the cost of O(N * D) index memory growth.",
    "trie_levenshtein": "Shared-prefix Trie + Levenshtein Automaton scales sub-linearly with prefix density (beta < 1) and keeps memory proportional to shared character nodes.",
}


def fit_log_log_scaling(x_sizes: List[int], y_values: List[float]) -> Dict[str, Any]:
    """Fit empirical power law y = c * N^beta via OLS on (ln N, ln y)."""
    valid_pairs: List[Tuple[float, float]] = [
        (math.log(float(x)), math.log(float(y)))
        for x, y in zip(x_sizes, y_values)
        if x > 0 and y > 0.0 and math.isfinite(y)
    ]
    n = len(valid_pairs)
    if n < 2:
        return {
            "available": False,
            "n_points": n,
            "reason": "At least 2 positive (N, metric) observations are required for log-log fit.",
            "beta": None,
            "coefficient_c": None,
            "r_squared": None,
        }

    xs = [p[0] for p in valid_pairs]
    ys = [p[1] for p in valid_pairs]
    if len(set(round(x, 12) for x in xs)) < 2:
        return {
            "available": False,
            "n_points": n,
            "reason": "Observations share identical dictionary sizes; scaling slope requires >= 2 distinct N values.",
            "beta": None,
            "coefficient_c": None,
            "r_squared": None,
        }

    if SCIPY_AVAILABLE and scipy_stats is not None:
        res = scipy_stats.linregress(xs, ys)
        beta = float(res.slope)
        intercept = float(res.intercept)
        r_sq = float(res.rvalue) ** 2 if math.isfinite(res.rvalue) else 0.0
        method = "scipy.stats.linregress"
    else:
        mean_x = sum(xs) / float(n)
        mean_y = sum(ys) / float(n)
        ss_xx = sum((x - mean_x) ** 2 for x in xs)
        ss_xy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
        ss_yy = sum((y - mean_y) ** 2 for y in ys)
        beta = ss_xy / ss_xx if ss_xx > 1e-15 else 0.0
        intercept = mean_y - beta * mean_x
        if ss_yy > 1e-15:
            r_val = ss_xy / math.sqrt(ss_xx * ss_yy)
            r_sq = min(1.0, max(0.0, r_val * r_val))
        else:
            r_sq = 1.0
        method = "pure_python_ols_log_log"

    return {
        "available": True,
        "n_points": n,
        "beta": round(beta, 6),
        "coefficient_c": round(math.exp(intercept), 8) if intercept < 50 else None,
        "intercept_log_c": round(intercept, 6),
        "r_squared": round(r_sq, 6),
        "method": method,
        "warning": (
            "Only 2 distinct dictionary sizes available; treat fitted scaling exponent beta as preliminary."
            if n == 2
            else None
        ),
    }


class ScalingAnalyzer:
    """Evaluates empirical scaling across varying dictionary cardinalities without extrapolation."""

    def analyze(
        self,
        experiments: List[ValidatedExperiment],
        *,
        dataset_id: Optional[str] = None,
        distance_metric: str = "levenshtein",
        max_edit_distance: Optional[int] = None,
        query_data_category: Optional[str] = None,
    ) -> Dict[str, Any]:
        filtered = [
            exp
            for exp in experiments
            if exp.distance_metric == distance_metric
            and (dataset_id is None or exp.dataset_id == dataset_id)
            and (max_edit_distance is None or exp.max_edit_distance == max_edit_distance)
            and (query_data_category is None or exp.query_data_category == query_data_category)
        ]

        if not filtered:
            return {
                "status": "unavailable",
                "reason": "No valid completed experiments matched scaling criteria.",
                "distinct_dictionary_sizes": [],
                "series_by_algorithm": {},
                "fits_by_algorithm": {},
                "caveats": [],
            }

        # Group by consistent protocol signature so incompatible normalization / query settings are flagged
        target_ref = filtered[0]
        aligned: List[ValidatedExperiment] = []
        excluded_for_mismatch: List[Dict[str, Any]] = []
        for exp in filtered:
            mismatches: List[str] = []
            if exp.dataset_id != target_ref.dataset_id:
                mismatches.append(f"dataset_id={exp.dataset_id} != {target_ref.dataset_id}")
            if exp.max_edit_distance != target_ref.max_edit_distance:
                mismatches.append(f"max_edit_distance={exp.max_edit_distance} != {target_ref.max_edit_distance}")
            if exp.query_source != target_ref.query_source:
                mismatches.append(f"query_source={exp.query_source} != {target_ref.query_source}")
            if exp.normalization_profile != target_ref.normalization_profile:
                mismatches.append("normalization_profile differs from baseline scaling cohort")
            if (
                target_ref.cpp_optimization_flags
                and exp.cpp_optimization_flags
                and exp.cpp_optimization_flags != target_ref.cpp_optimization_flags
            ):
                mismatches.append(
                    f"cpp_optimization_flags={exp.cpp_optimization_flags} != {target_ref.cpp_optimization_flags} (never mix -O2 and -O3 cohorts)"
                )
            if mismatches:
                excluded_for_mismatch.append(
                    {"experiment_id": exp.experiment_id, "reasons": mismatches}
                )
            else:
                aligned.append(exp)

        distinct_sizes = sorted({exp.selected_dictionary_count for exp in aligned})
        if len(distinct_sizes) < 2:
            return {
                "status": "unavailable",
                "reason": (
                    f"Scaling analysis requires benchmarks across at least 2 distinct dictionary sizes "
                    f"(found {len(distinct_sizes)}: {distinct_sizes})."
                ),
                "cohort_protocol": {
                    "dataset_id": target_ref.dataset_id,
                    "distance_metric": target_ref.distance_metric,
                    "max_edit_distance": target_ref.max_edit_distance,
                    "query_source": target_ref.query_source,
                    "query_data_category": target_ref.query_data_category,
                    "cpp_optimization_flags": target_ref.cpp_optimization_flags,
                },
                "distinct_dictionary_sizes": distinct_sizes,
                "excluded_mismatched_experiments": excluded_for_mismatch,
                "series_by_algorithm": {},
                "fits_by_algorithm": {},
                "caveats": [
                    "Run experiments using additional size presets (e.g., small, medium, large, full) under identical normalization and edit-distance settings."
                ],
            }

        aligned.sort(key=lambda e: e.selected_dictionary_count)
        series_by_alg: Dict[str, List[Dict[str, Any]]] = {}
        for exp in aligned:
            for alg, run in exp.primary_runs.items():
                timing = run.get("timing") or {}
                memory = run.get("memory") or {}
                point = {
                    "experiment_id": exp.experiment_id,
                    "dictionary_size": exp.selected_dictionary_count,
                    "median_query_ms": timing.get("median_query_ms"),
                    "mean_query_ms": timing.get("mean_query_ms"),
                    "p95_query_ms": timing.get("p95_query_ms"),
                    "index_build_ms": timing.get("index_build_ms"),
                    "index_heap_bytes": memory.get("index_heap_bytes"),
                    "peak_rss_bytes": memory.get("peak_rss_bytes"),
                }
                series_by_alg.setdefault(alg, []).append(point)

        fits_by_alg: Dict[str, Any] = {}
        for alg, pts in series_by_alg.items():
            sizes = [int(p["dictionary_size"]) for p in pts]
            med_lats = [float(p["median_query_ms"] or 0.0) for p in pts]
            build_times = [float(p["index_build_ms"] or 0.0) for p in pts]
            heap_bytes = [float(p["index_heap_bytes"] or 0.0) for p in pts]
            rss_bytes = [float(p["peak_rss_bytes"] or 0.0) for p in pts]

            fits_by_alg[alg] = {
                "query_median_latency": fit_log_log_scaling(sizes, med_lats),
                "index_build_time": fit_log_log_scaling(sizes, build_times),
                "index_heap_memory": fit_log_log_scaling(sizes, heap_bytes),
                "peak_rss_memory": fit_log_log_scaling(sizes, rss_bytes),
                "theoretical_complexity": THEORETICAL_COMPLEXITY.get(alg, ""),
                "empirical_vs_theoretical_note": (
                    "Empirical log-log exponents reflect finite corpus cardinalities and hardware cache behavior; "
                    "do not extrapolate linearly outside the observed dictionary size range."
                ),
            }

        caveats = [
            "Observed dictionary sizes only; no extrapolation outside measured bounds is performed.",
            "Estimated index heap memory and OS process peak RSS are fit and reported separately.",
        ]
        if len(distinct_sizes) == 2:
            caveats.append(
                "Only 2 distinct dictionary sizes exist; R² equals 1.0 mechanically for two points and slope should be treated as preliminary."
            )

        return {
            "status": "completed",
            "cohort_protocol": {
                "dataset_id": target_ref.dataset_id,
                "distance_metric": target_ref.distance_metric,
                "max_edit_distance": target_ref.max_edit_distance,
                "query_source": target_ref.query_source,
                "query_data_category": target_ref.query_data_category,
                "cpp_optimization_flags": target_ref.cpp_optimization_flags,
            },
            "distinct_dictionary_sizes": distinct_sizes,
            "excluded_mismatched_experiments": excluded_for_mismatch,
            "series_by_algorithm": series_by_alg,
            "fits_by_algorithm": fits_by_alg,
            "caveats": caveats,
        }
