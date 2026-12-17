from __future__ import annotations

import random
from typing import Any, Dict, List, Optional, Sequence

from statistical_analysis.config import NUMPY_AVAILABLE, np
from statistical_analysis.descriptive import exact_quantile, sanitize_float_series


class ConfidenceIntervalCalculator:
    """Deterministic seeded bootstrap confidence intervals preserving paired structure."""

    def bootstrap_ci(
        self,
        values: Sequence[Any],
        *,
        statistic: str = "median",
        confidence_level: float = 0.95,
        resamples: int = 1000,
        seed: int = 42,
    ) -> Dict[str, Any]:
        clean, dropped = sanitize_float_series(values)
        n = len(clean)
        alpha = 1.0 - confidence_level

        if n < 2:
            point = clean[0] if n == 1 else None
            return {
                "status": "insufficient_samples",
                "statistic": statistic,
                "point_estimate": round(point, 8) if point is not None else None,
                "lower": None,
                "upper": None,
                "confidence_level": confidence_level,
                "resamples": resamples,
                "seed": seed,
                "sample_size": n,
                "dropped_non_finite": dropped,
                "method": "percentile_bootstrap_seeded",
                "reason": "At least 2 finite observations are required for bootstrap confidence intervals.",
            }

        def _stat_py(sample: List[float]) -> float:
            if statistic == "mean":
                return sum(sample) / float(len(sample))
            ordered = sorted(sample)
            if statistic == "p95":
                return exact_quantile(ordered, 0.95) or 0.0
            if statistic == "p99":
                return exact_quantile(ordered, 0.99) or 0.0
            return exact_quantile(ordered, 0.50) or 0.0

        point_est = _stat_py(clean)
        if all(abs(v - clean[0]) <= 1e-15 for v in clean):
            return {
                "status": "completed",
                "statistic": statistic,
                "point_estimate": round(point_est, 8),
                "lower": round(point_est, 8),
                "upper": round(point_est, 8),
                "confidence_level": confidence_level,
                "resamples": resamples,
                "seed": seed,
                "sample_size": n,
                "dropped_non_finite": dropped,
                "method": "percentile_bootstrap_seeded",
                "note": "Zero empirical variance across observations; degenerate interval equals point estimate.",
            }

        if NUMPY_AVAILABLE and np is not None:
            arr = np.asarray(clean, dtype=np.float64)
            rng = np.random.default_rng(seed)
            indices = rng.integers(0, n, size=(resamples, n))
            samples = arr[indices]
            if statistic == "mean":
                boot_stats = np.mean(samples, axis=1)
            elif statistic == "p95":
                boot_stats = np.quantile(samples, 0.95, axis=1)
            elif statistic == "p99":
                boot_stats = np.quantile(samples, 0.99, axis=1)
            else:
                boot_stats = np.median(samples, axis=1)
            lower = float(np.quantile(boot_stats, alpha / 2.0))
            upper = float(np.quantile(boot_stats, 1.0 - alpha / 2.0))
        else:
            py_rng = random.Random(seed)
            boot_vals: List[float] = []
            for _ in range(resamples):
                sample = [clean[py_rng.randrange(n)] for _ in range(n)]
                boot_vals.append(_stat_py(sample))
            boot_vals.sort()
            lower = exact_quantile(boot_vals, alpha / 2.0) or point_est
            upper = exact_quantile(boot_vals, 1.0 - alpha / 2.0) or point_est

        return {
            "status": "completed",
            "statistic": statistic,
            "point_estimate": round(point_est, 8),
            "lower": round(lower, 8),
            "upper": round(upper, 8),
            "confidence_level": confidence_level,
            "resamples": resamples,
            "seed": seed,
            "sample_size": n,
            "dropped_non_finite": dropped,
            "method": "percentile_bootstrap_seeded",
        }

    def paired_difference_ci(
        self,
        series_a: Sequence[Any],
        series_b: Sequence[Any],
        *,
        statistic: str = "median_diff",
        confidence_level: float = 0.95,
        resamples: int = 1000,
        seed: int = 42,
    ) -> Dict[str, Any]:
        """Bootstrap confidence interval preserving exact query pairing (A_i, B_i)."""
        raw_a = list(series_a)
        raw_b = list(series_b)
        if len(raw_a) != len(raw_b):
            return {
                "status": "incompatible_lengths",
                "statistic": statistic,
                "point_estimate": None,
                "lower": None,
                "upper": None,
                "confidence_level": confidence_level,
                "resamples": resamples,
                "seed": seed,
                "sample_size": 0,
                "method": "paired_index_percentile_bootstrap",
                "reason": f"Paired sequences differ in length ({len(raw_a)} vs {len(raw_b)}).",
            }

        paired_diffs: List[float] = []
        paired_a: List[float] = []
        paired_b: List[float] = []
        for va, vb in zip(raw_a, raw_b):
            ca, da = sanitize_float_series([va])
            cb, db = sanitize_float_series([vb])
            if da == 0 and db == 0:
                a_val, b_val = ca[0], cb[0]
                paired_a.append(a_val)
                paired_b.append(b_val)
                paired_diffs.append(a_val - b_val)

        n = len(paired_diffs)
        alpha = 1.0 - confidence_level
        if n < 2:
            point = paired_diffs[0] if n == 1 else None
            return {
                "status": "insufficient_samples",
                "statistic": statistic,
                "point_estimate": round(point, 8) if point is not None else None,
                "lower": None,
                "upper": None,
                "confidence_level": confidence_level,
                "resamples": resamples,
                "seed": seed,
                "sample_size": n,
                "method": "paired_index_percentile_bootstrap",
                "reason": "At least 2 finite paired observations are required.",
            }

        def _paired_stat(indices: List[int]) -> float:
            if statistic == "mean_diff":
                return sum(paired_diffs[i] for i in indices) / float(len(indices))
            if statistic == "diff_of_medians":
                sa = sorted(paired_a[i] for i in indices)
                sb = sorted(paired_b[i] for i in indices)
                return (exact_quantile(sa, 0.5) or 0.0) - (exact_quantile(sb, 0.5) or 0.0)
            sd = sorted(paired_diffs[i] for i in indices)
            return exact_quantile(sd, 0.5) or 0.0

        point_est = _paired_stat(list(range(n)))
        if NUMPY_AVAILABLE and np is not None:
            arr_d = np.asarray(paired_diffs, dtype=np.float64)
            arr_a = np.asarray(paired_a, dtype=np.float64)
            arr_b = np.asarray(paired_b, dtype=np.float64)
            rng = np.random.default_rng(seed)
            idx = rng.integers(0, n, size=(resamples, n))
            if statistic == "mean_diff":
                boot = np.mean(arr_d[idx], axis=1)
            elif statistic == "diff_of_medians":
                boot = np.median(arr_a[idx], axis=1) - np.median(arr_b[idx], axis=1)
            else:
                boot = np.median(arr_d[idx], axis=1)
            lower = float(np.quantile(boot, alpha / 2.0))
            upper = float(np.quantile(boot, 1.0 - alpha / 2.0))
        else:
            py_rng = random.Random(seed)
            boot_vals: List[float] = []
            for _ in range(resamples):
                idx = [py_rng.randrange(n) for _ in range(n)]
                boot_vals.append(_paired_stat(idx))
            boot_vals.sort()
            lower = exact_quantile(boot_vals, alpha / 2.0) or point_est
            upper = exact_quantile(boot_vals, 1.0 - alpha / 2.0) or point_est

        return {
            "status": "completed",
            "statistic": statistic,
            "point_estimate": round(point_est, 8),
            "lower": round(lower, 8),
            "upper": round(upper, 8),
            "confidence_level": confidence_level,
            "resamples": resamples,
            "seed": seed,
            "sample_size": n,
            "method": "paired_index_percentile_bootstrap",
        }
