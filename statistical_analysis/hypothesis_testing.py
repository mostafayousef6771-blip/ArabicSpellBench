from __future__ import annotations

import itertools
import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from statistical_analysis.confidence_intervals import ConfidenceIntervalCalculator
from statistical_analysis.config import NUMPY_AVAILABLE, SCIPY_AVAILABLE, np, scipy_stats
from statistical_analysis.descriptive import sanitize_float_series
from statistical_analysis.effect_sizes import EffectSizeCalculator
from statistical_analysis.validator import ExperimentValidator, ValidatedExperiment


def holm_bonferroni_adjust(p_values: Sequence[Optional[float]]) -> List[Optional[float]]:
    """Apply step-down Holm-Bonferroni correction preserving None entries."""
    indexed = [(idx, float(p)) for idx, p in enumerate(p_values) if p is not None and math.isfinite(p)]
    result: List[Optional[float]] = [None] * len(p_values)
    m = len(indexed)
    if m == 0:
        return result

    indexed.sort(key=lambda pair: pair[1])
    running_max = 0.0
    for rank_idx, (orig_idx, raw_p) in enumerate(indexed):
        factor = float(m - rank_idx)
        candidate = min(1.0, max(0.0, raw_p * factor))
        running_max = max(running_max, candidate)
        result[orig_idx] = round(min(1.0, running_max), 10)
    return result


def _rank_abs_diffs(non_zero_diffs: Sequence[float]) -> Tuple[float, float, List[Tuple[float, float]]]:
    """Compute average tie-adjusted ranks for Wilcoxon signed-rank and tie sum T."""
    ordered = sorted(((abs(d), d) for d in non_zero_diffs), key=lambda pair: pair[0])
    n = len(ordered)
    w_plus = 0.0
    w_minus = 0.0
    tie_correction_sum = 0.0
    ranked: List[Tuple[float, float]] = []

    i = 0
    while i < n:
        j = i + 1
        while j < n and abs(ordered[j][0] - ordered[i][0]) <= 1e-15:
            j += 1
        count = j - i
        avg_rank = (i + 1 + j) / 2.0
        if count > 1:
            tie_correction_sum += float(count**3 - count)
        for k in range(i, j):
            orig = ordered[k][1]
            ranked.append((avg_rank, orig))
            if orig > 0.0:
                w_plus += avg_rank
            else:
                w_minus += avg_rank
        i = j

    return w_plus, w_minus, tie_correction_sum


def compute_wilcoxon_signed_rank(
    series_a: Sequence[Any],
    series_b: Sequence[Any],
) -> Dict[str, Any]:
    """Run two-sided paired Wilcoxon signed-rank test on (A_i - B_i) with exact tie/zero handling."""
    raw_a = list(series_a)
    raw_b = list(series_b)
    if len(raw_a) != len(raw_b):
        return {
            "status": "incompatible_lengths",
            "statistic": None,
            "p_value": None,
            "sample_size": 0,
            "effective_non_zero_n": 0,
            "w_plus": None,
            "w_minus": None,
            "effect_direction": "none",
            "assumptions": "Paired observation vectors must have identical length.",
        }

    clean_a: List[float] = []
    clean_b: List[float] = []
    diffs: List[float] = []
    for va, vb in zip(raw_a, raw_b):
        fa, da = sanitize_float_series([va])
        fb, db = sanitize_float_series([vb])
        if da == 0 and db == 0:
            clean_a.append(fa[0])
            clean_b.append(fb[0])
            diffs.append(fa[0] - fb[0])

    n_total = len(diffs)
    non_zero = [d for d in diffs if abs(d) > 1e-15]
    n_eff = len(non_zero)
    zero_count = n_total - n_eff

    if n_total == 0:
        return {
            "status": "insufficient_samples",
            "statistic": None,
            "p_value": None,
            "sample_size": 0,
            "effective_non_zero_n": 0,
            "zero_difference_count": 0,
            "w_plus": None,
            "w_minus": None,
            "effect_direction": "none",
            "assumptions": "No finite paired observations available.",
        }

    if n_eff == 0:
        return {
            "status": "identical_distributions",
            "statistic": 0.0,
            "p_value": 1.0,
            "sample_size": n_total,
            "effective_non_zero_n": 0,
            "zero_difference_count": zero_count,
            "w_plus": 0.0,
            "w_minus": 0.0,
            "effect_direction": "no_difference",
            "method": "wilcoxon_signed_rank_zero_method_wilcox",
            "assumptions": "All paired differences are identically zero; null hypothesis cannot be rejected.",
        }

    w_plus, w_minus, tie_sum = _rank_abs_diffs(non_zero)
    w_stat = min(w_plus, w_minus)
    direction = "a_greater_than_b" if w_plus > w_minus else ("a_less_than_b" if w_minus > w_plus else "tied")

    if n_eff < 5:
        min_achievable_p = 2.0 / float(2**n_eff)
        # Exact permutation over sign flips still provides an exact non-zero p-value,
        # but with n_eff < 5 no two-sided test can reach alpha=0.05 (min_p >= 0.125).
        return {
            "status": "insufficient_effective_samples",
            "statistic": round(w_stat, 6),
            "p_value": round(min_achievable_p, 10) if w_stat == 0.0 else None,
            "sample_size": n_total,
            "effective_non_zero_n": n_eff,
            "zero_difference_count": zero_count,
            "w_plus": round(w_plus, 6),
            "w_minus": round(w_minus, 6),
            "effect_direction": direction,
            "method": "wilcoxon_signed_rank_zero_method_wilcox",
            "assumptions": (
                f"Only {n_eff} non-zero paired differences remain after discarding {zero_count} zeros; "
                f"minimum possible two-sided p-value is {min_achievable_p:.4f}, insufficient for alpha=0.05."
            ),
        }

    if SCIPY_AVAILABLE and scipy_stats is not None:
        res = scipy_stats.wilcoxon(
            clean_a,
            clean_b,
            zero_method="wilcox",
            alternative="two-sided",
        )
        stat_val = float(res.statistic)
        p_val = float(res.pvalue)
        method_used = "scipy.stats.wilcoxon (zero_method='wilcox', two-sided)"
    else:
        # Exact enumeration when n_eff <= 14 and no ties issue, or exact tie-sum enumeration anyway!
        if n_eff <= 14:
            # Exact sign-flip distribution on the actual tie-adjusted ranks handles ties cleanly!
            ordered_ranks = sorted(((abs(d), d) for d in non_zero), key=lambda pair: pair[0])
            # Extract rank weights assigned by _rank_abs_diffs
            rank_weights: List[float] = []
            idx = 0
            while idx < n_eff:
                j = idx + 1
                while j < n_eff and abs(ordered_ranks[j][0] - ordered_ranks[idx][0]) <= 1e-15:
                    j += 1
                avg_r = (idx + 1 + j) / 2.0
                for _ in range(idx, j):
                    rank_weights.append(avg_r)
                idx = j
            extreme = 0
            total_combos = 1 << n_eff
            for mask in range(total_combos):
                wp = sum(w for bit, w in enumerate(rank_weights) if (mask >> bit) & 1)
                wm = (n_eff * (n_eff + 1) / 2.0) - wp
                if min(wp, wm) <= w_stat + 1e-12:
                    extreme += 1
            p_val = min(1.0, float(extreme) / float(total_combos))
            stat_val = w_stat
            method_used = "pure_python_exact_wilcoxon_signed_rank"
        else:
            mean_w = n_eff * (n_eff + 1) / 4.0
            var_w = (n_eff * (n_eff + 1) * (2 * n_eff + 1) - tie_sum / 2.0) / 24.0
            if var_w <= 1e-15:
                p_val = 1.0
            else:
                # Two-sided normal approximation with continuity correction matching SciPy asymptotic
                diff_abs = abs(w_stat - mean_w)
                z = (diff_abs - 0.5) / math.sqrt(var_w) if diff_abs > 0.5 else 0.0
                p_val = min(1.0, max(0.0, math.erfc(abs(z) / math.sqrt(2.0))))
            stat_val = w_stat
            method_used = "pure_python_asymptotic_wilcoxon_tie_corrected"

    return {
        "status": "completed",
        "statistic": round(stat_val, 6),
        "p_value": round(p_val, 10),
        "sample_size": n_total,
        "effective_non_zero_n": n_eff,
        "zero_difference_count": zero_count,
        "w_plus": round(w_plus, 6),
        "w_minus": round(w_minus, 6),
        "effect_direction": direction,
        "method": method_used,
        "assumptions": (
            "Paired observations on identical queries; assumes continuous/symmetric paired differences around median. "
            "Exact zero differences excluded via Wilcoxon method before ranking."
        ),
    }


def compute_paired_permutation_test(
    series_a: Sequence[Any],
    series_b: Sequence[Any],
    *,
    permutations: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    """Two-sided paired randomization test via sign-flips on d_i = A_i - B_i."""
    raw_a = list(series_a)
    raw_b = list(series_b)
    if len(raw_a) != len(raw_b):
        return {
            "status": "incompatible_lengths",
            "observed_mean_diff": None,
            "p_value": None,
            "sample_size": 0,
            "permutations": permutations,
            "seed": seed,
        }

    diffs: List[float] = []
    for va, vb in zip(raw_a, raw_b):
        fa, da = sanitize_float_series([va])
        fb, db = sanitize_float_series([vb])
        if da == 0 and db == 0:
            diffs.append(fa[0] - fb[0])

    n = len(diffs)
    if n < 2:
        return {
            "status": "insufficient_samples",
            "observed_mean_diff": round(diffs[0], 8) if n == 1 else None,
            "p_value": None,
            "sample_size": n,
            "permutations": permutations,
            "seed": seed,
            "reason": "At least 2 finite paired observations required for permutation test.",
        }

    non_zero = [d for d in diffs if abs(d) > 1e-15]
    if not non_zero:
        return {
            "status": "identical_distributions",
            "observed_mean_diff": 0.0,
            "p_value": 1.0,
            "sample_size": n,
            "effective_non_zero_n": 0,
            "permutations": 0,
            "seed": seed,
            "method": "exact_paired_sign_flip",
            "assumptions": "All paired differences are identically zero.",
        }

    obs_mean = sum(diffs) / float(n)
    abs_obs = abs(obs_mean)
    direction = "a_greater_than_b" if obs_mean > 0 else "a_less_than_b"

    # Use exact sign-flip enumeration when small enough, else seeded Monte Carlo (Phipson & Smyth 2010).
    if len(non_zero) <= 12 and (1 << len(non_zero)) <= permutations:
        total = 1 << len(non_zero)
        exceed = 0
        for signs in itertools.product((-1.0, 1.0), repeat=len(non_zero)):
            perm_sum = sum(s * d for s, d in zip(signs, non_zero))
            if abs(perm_sum / float(n)) >= abs_obs - 1e-15:
                exceed += 1
        p_val = float(exceed) / float(total)
        method_used = "exact_sign_flip_enumeration"
        actual_perms = total
    elif NUMPY_AVAILABLE and np is not None:
        arr = np.asarray(diffs, dtype=np.float64)
        rng = np.random.default_rng(seed)
        signs = rng.choice((-1.0, 1.0), size=(permutations, n))
        perm_means = np.abs(np.mean(signs * arr, axis=1))
        exceed = int(np.sum(perm_means >= abs_obs - 1e-15))
        p_val = float(exceed + 1) / float(permutations + 1)
        method_used = "numpy_seeded_monte_carlo_paired_sign_flip"
        actual_perms = permutations
    else:
        py_rng = random.Random(seed)
        exceed = 0
        # Pre-multiply non-zero diffs only since zeros contribute 0 under +/-1 flips
        nz = non_zero
        inv_n = 1.0 / float(n)
        for _ in range(permutations):
            s = 0.0
            for d in nz:
                s += d if py_rng.random() < 0.5 else -d
            if abs(s * inv_n) >= abs_obs - 1e-15:
                exceed += 1
        p_val = float(exceed + 1) / float(permutations + 1)
        method_used = "pure_python_seeded_monte_carlo_paired_sign_flip"
        actual_perms = permutations

    return {
        "status": "completed",
        "observed_mean_diff": round(obs_mean, 8),
        "p_value": round(min(1.0, p_val), 10),
        "sample_size": n,
        "effective_non_zero_n": len(non_zero),
        "permutations": actual_perms,
        "seed": seed,
        "effect_direction": direction,
        "method": method_used,
        "assumptions": (
            "Exchangeability of within-pair signs under the null hypothesis of identical paired error/latency distributions. "
            "Monte Carlo p-value uses (1 + count) / (1 + B) validity correction."
        ),
    }


class HypothesisTester:
    """Runs pairwise Wilcoxon, paired permutation, Holm-Bonferroni, CIs, and effect sizes."""

    def __init__(self) -> None:
        self._ci = ConfidenceIntervalCalculator()
        self._effects = EffectSizeCalculator()

    def run_pairwise_suite(
        self,
        *,
        experiment: ValidatedExperiment,
        algorithms: Optional[List[str]] = None,
        alpha: float = 0.05,
        confidence_level: float = 0.95,
        bootstrap_resamples: int = 1000,
        permutation_resamples: int = 2000,
        seed: int = 42,
        test_mode: str = "both",
    ) -> Dict[str, Any]:
        selected = [
            alg
            for alg in (algorithms or list(experiment.primary_runs.keys()))
            if alg in experiment.primary_runs
        ]
        if len(selected) < 2:
            return {
                "available": False,
                "reason": "At least two comparable primary algorithms in the experiment are required.",
                "comparisons": [],
                "multiple_comparison_method": "holm_bonferroni",
                "alpha": alpha,
            }

        pairs = list(itertools.combinations(selected, 2))
        comparisons: List[Dict[str, Any]] = []
        raw_wilcoxon_p: List[Optional[float]] = []
        raw_perm_p: List[Optional[float]] = []

        for pair_idx, (alg_a, alg_b) in enumerate(pairs):
            compatible, issues = ExperimentValidator.check_pairwise_compatibility(
                experiment, alg_a, experiment, alg_b
            )
            if not compatible:
                comparisons.append(
                    {
                        "pair_id": f"{alg_a}__vs__{alg_b}",
                        "algorithm_a": alg_a,
                        "algorithm_b": alg_b,
                        "compatible": False,
                        "incompatibility_reasons": issues,
                        "wilcoxon": None,
                        "permutation": None,
                        "paired_difference_ci": None,
                        "effect_sizes": None,
                    }
                )
                raw_wilcoxon_p.append(None)
                raw_perm_p.append(None)
                continue

            run_a = experiment.primary_runs[alg_a]
            run_b = experiment.primary_runs[alg_b]
            lat_a = (run_a.get("timing") or {}).get("per_query_mean_ms") or []
            lat_b = (run_b.get("timing") or {}).get("per_query_mean_ms") or []

            wilcoxon_res = (
                compute_wilcoxon_signed_rank(lat_a, lat_b)
                if test_mode in ("wilcoxon", "both")
                else None
            )
            perm_res = (
                compute_paired_permutation_test(
                    lat_a,
                    lat_b,
                    permutations=permutation_resamples,
                    seed=seed + pair_idx,
                )
                if test_mode in ("permutation", "both")
                else None
            )

            paired_ci = self._ci.paired_difference_ci(
                lat_a,
                lat_b,
                statistic="median_diff",
                confidence_level=confidence_level,
                resamples=bootstrap_resamples,
                seed=seed + pair_idx,
            )

            effects = self._effects.compute_paired_effects(
                algorithm_a=alg_a,
                algorithm_b=alg_b,
                series_a=lat_a,
                series_b=lat_b,
                w_plus=wilcoxon_res.get("w_plus") if wilcoxon_res else None,
                w_minus=wilcoxon_res.get("w_minus") if wilcoxon_res else None,
                accuracy_a=run_a.get("correctness"),
                accuracy_b=run_b.get("correctness"),
                metric_unit="ms",
            )

            raw_wilcoxon_p.append(
                wilcoxon_res.get("p_value") if wilcoxon_res is not None else None
            )
            raw_perm_p.append(
                perm_res.get("p_value") if perm_res is not None else None
            )

            comparisons.append(
                {
                    "pair_id": f"{alg_a}__vs__{alg_b}",
                    "algorithm_a": alg_a,
                    "algorithm_b": alg_b,
                    "compatible": True,
                    "incompatibility_reasons": [],
                    "metric_compared": "per_query_mean_latency_ms",
                    "wilcoxon": wilcoxon_res,
                    "permutation": perm_res,
                    "paired_difference_ci": paired_ci,
                    "effect_sizes": effects,
                }
            )

        adj_wilcoxon = holm_bonferroni_adjust(raw_wilcoxon_p)
        adj_perm = holm_bonferroni_adjust(raw_perm_p)

        for idx, comp in enumerate(comparisons):
            if comp["wilcoxon"] is not None:
                raw_p = comp["wilcoxon"].get("p_value")
                adj_p = adj_wilcoxon[idx]
                comp["wilcoxon"]["raw_p_value"] = raw_p
                comp["wilcoxon"]["adjusted_p_value_holm"] = adj_p
                comp["wilcoxon"]["significant_at_alpha"] = (
                    bool(adj_p < alpha) if adj_p is not None else None
                )
            if comp["permutation"] is not None:
                raw_p = comp["permutation"].get("p_value")
                adj_p = adj_perm[idx]
                comp["permutation"]["raw_p_value"] = raw_p
                comp["permutation"]["adjusted_p_value_holm"] = adj_p
                comp["permutation"]["significant_at_alpha"] = (
                    bool(adj_p < alpha) if adj_p is not None else None
                )

        return {
            "available": True,
            "experiment_id": experiment.experiment_id,
            "alpha": alpha,
            "confidence_level": confidence_level,
            "multiple_comparison_method": "holm_bonferroni_step_down",
            "total_pairs_tested": len(comparisons),
            "comparisons": comparisons,
        }
