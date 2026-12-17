from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from statistical_analysis.descriptive import exact_quantile, sanitize_float_series


def _classify_rank_biserial(abs_r: float) -> str:
    if abs_r < 0.10:
        return "negligible"
    if abs_r < 0.30:
        return "small"
    if abs_r < 0.50:
        return "medium"
    return "large"


def _classify_cohens_d(abs_d: float) -> str:
    if abs_d < 0.20:
        return "negligible"
    if abs_d < 0.50:
        return "small"
    if abs_d < 0.80:
        return "medium"
    return "large"


class EffectSizeCalculator:
    """Computes rank-biserial r, paired Cohen's d_z, and practical latency/accuracy deltas."""

    def compute_paired_effects(
        self,
        *,
        algorithm_a: str,
        algorithm_b: str,
        series_a: Sequence[Any],
        series_b: Sequence[Any],
        w_plus: Optional[float] = None,
        w_minus: Optional[float] = None,
        accuracy_a: Optional[Dict[str, Any]] = None,
        accuracy_b: Optional[Dict[str, Any]] = None,
        metric_unit: str = "ms",
    ) -> Dict[str, Any]:
        raw_a = list(series_a)
        raw_b = list(series_b)
        if len(raw_a) != len(raw_b) or len(raw_a) == 0:
            return {
                "available": False,
                "reason": "Paired sequences missing or unequal length.",
                "sample_size": 0,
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
                diffs.append(fa[0] - fb[0])  # positive => A slower than B

        n = len(diffs)
        if n == 0:
            return {"available": False, "reason": "No finite pairs.", "sample_size": 0}

        sorted_a = sorted(clean_a)
        sorted_b = sorted(clean_b)
        sorted_d = sorted(diffs)
        med_a = exact_quantile(sorted_a, 0.5) or 0.0
        med_b = exact_quantile(sorted_b, 0.5) or 0.0
        mean_a = sum(clean_a) / float(n)
        mean_b = sum(clean_b) / float(n)
        med_paired_diff = exact_quantile(sorted_d, 0.5) or 0.0
        mean_diff = sum(diffs) / float(n)

        if n >= 2:
            var_d = sum((d - mean_diff) ** 2 for d in diffs) / float(n - 1)
            sd_d = math.sqrt(var_d)
        else:
            sd_d = 0.0

        cohens_dz: Optional[float] = None
        if sd_d > 1e-15:
            cohens_dz = mean_diff / sd_d
        elif abs(mean_diff) <= 1e-15:
            cohens_dz = 0.0

        # Rank-biserial correlation: r = (W+ - W-) / (W+ + W-)
        # Positive r => A tends to have larger latency than B (B faster); Negative r => A faster than B.
        rank_biserial_r: Optional[float] = None
        if w_plus is not None and w_minus is not None and (w_plus + w_minus) > 0.0:
            rank_biserial_r = (w_plus - w_minus) / (w_plus + w_minus)
        else:
            rank_biserial_r = self._compute_rank_biserial_from_diffs(diffs)

        rel_median_diff_pct: Optional[float] = None
        if med_b > 1e-12:
            # Speedup/slowdown of A relative to B: ((A - B) / B) * 100
            rel_median_diff_pct = ((med_a - med_b) / med_b) * 100.0
        rel_mean_diff_pct: Optional[float] = None
        if mean_b > 1e-12:
            rel_mean_diff_pct = ((mean_a - mean_b) / mean_b) * 100.0

        # Accuracy deltas in percentage points (A - B)
        acc_diff_top1_pp: Optional[float] = None
        acc_diff_mrr_pp: Optional[float] = None
        if accuracy_a and accuracy_b:
            t1a = accuracy_a.get("top_1_accuracy")
            t1b = accuracy_b.get("top_1_accuracy")
            mrra = accuracy_a.get("mrr")
            mrrb = accuracy_b.get("mrr")
            if isinstance(t1a, (int, float)) and isinstance(t1b, (int, float)):
                acc_diff_top1_pp = round((float(t1a) - float(t1b)) * 100.0, 4)
            if isinstance(mrra, (int, float)) and isinstance(mrrb, (int, float)):
                acc_diff_mrr_pp = round((float(mrra) - float(mrrb)) * 100.0, 4)

        rb_label = (
            _classify_rank_biserial(abs(rank_biserial_r))
            if rank_biserial_r is not None
            else "undefined"
        )
        dz_label = (
            _classify_cohens_d(abs(cohens_dz))
            if cohens_dz is not None
            else "undefined"
        )

        if abs(med_a - med_b) <= 1e-12 and abs(mean_diff) <= 1e-12:
            practical_note = (
                f"Identical latency distributions observed between {algorithm_a} and {algorithm_b}."
            )
        else:
            faster = algorithm_a if mean_diff < 0 else algorithm_b
            slower = algorithm_b if mean_diff < 0 else algorithm_a
            abs_med = abs(med_a - med_b)
            practical_note = (
                f"{faster} achieved lower latency than {slower} "
                f"(|median delta|={abs_med:.6f} {metric_unit}, rank-biserial |r|="
                f"{abs(rank_biserial_r):.3f} [{rb_label}]). "
                "Interpret practical importance alongside absolute latency magnitude and memory cost."
            )

        return {
            "available": True,
            "sample_size": n,
            "metric_unit": metric_unit,
            "median_a": round(med_a, 8),
            "median_b": round(med_b, 8),
            "mean_a": round(mean_a, 8),
            "mean_b": round(mean_b, 8),
            "median_difference_a_minus_b": round(med_a - med_b, 8),
            "paired_median_difference": round(med_paired_diff, 8),
            "mean_difference_a_minus_b": round(mean_diff, 8),
            "relative_median_difference_pct": round(rel_median_diff_pct, 4)
            if rel_median_diff_pct is not None
            else None,
            "relative_mean_difference_pct": round(rel_mean_diff_pct, 4)
            if rel_mean_diff_pct is not None
            else None,
            "rank_biserial_r": round(rank_biserial_r, 6) if rank_biserial_r is not None else None,
            "rank_biserial_magnitude": rb_label,
            "cohens_dz": round(cohens_dz, 6) if cohens_dz is not None else None,
            "cohens_dz_magnitude": dz_label,
            "top_1_accuracy_diff_pp": acc_diff_top1_pp,
            "mrr_diff_pp": acc_diff_mrr_pp,
            "practical_interpretation": practical_note,
        }

    @staticmethod
    def _compute_rank_biserial_from_diffs(diffs: Sequence[float]) -> Optional[float]:
        non_zero = [d for d in diffs if abs(d) > 1e-15]
        if not non_zero:
            return 0.0
        indexed: List[Tuple[float, float]] = sorted(
            ((abs(d), d) for d in non_zero), key=lambda pair: pair[0]
        )
        ranks: List[float] = [0.0] * len(indexed)
        i = 0
        while i < len(indexed):
            j = i + 1
            while j < len(indexed) and abs(indexed[j][0] - indexed[i][0]) <= 1e-15:
                j += 1
            avg_rank = (i + 1 + j) / 2.0
            for k in range(i, j):
                ranks[k] = avg_rank
            i = j

        w_plus = sum(r for r, (_, orig) in zip(ranks, indexed) if orig > 0.0)
        w_minus = sum(r for r, (_, orig) in zip(ranks, indexed) if orig < 0.0)
        total = w_plus + w_minus
        if total <= 0.0:
            return 0.0
        return (w_plus - w_minus) / total
