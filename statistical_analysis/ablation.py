from __future__ import annotations

from typing import Any, Dict, List, Tuple

from statistical_analysis.validator import ValidatedExperiment

CONTROLLED_VARIABLES = (
    "normalization",
    "max_edit_distance",
    "symspell_prefix_length",
    "distance_metric",
)


def _normalization_signature(exp: ValidatedExperiment) -> Tuple[bool, Tuple[Tuple[str, Any], ...]]:
    return (
        exp.normalize_query,
        tuple(sorted((exp.normalization_profile or {}).items())),
    )


def _differing_factors(exp_a: ValidatedExperiment, exp_b: ValidatedExperiment) -> List[str]:
    diffs: List[str] = []
    if exp_a.dataset_id != exp_b.dataset_id:
        diffs.append("dataset_id")
    if exp_a.selected_dictionary_count != exp_b.selected_dictionary_count:
        diffs.append("dictionary_size")
    if exp_a.query_source != exp_b.query_source or exp_a.query_data_category != exp_b.query_data_category:
        diffs.append("query_source")
    if exp_a.query_count != exp_b.query_count:
        diffs.append("query_count")
    if exp_a.random_seed != exp_b.random_seed:
        diffs.append("random_seed")
    if exp_a.top_k != exp_b.top_k:
        diffs.append("top_k")
    if _normalization_signature(exp_a) != _normalization_signature(exp_b):
        diffs.append("normalization")
    if exp_a.max_edit_distance != exp_b.max_edit_distance:
        diffs.append("max_edit_distance")
    if exp_a.symspell_prefix_length != exp_b.symspell_prefix_length:
        diffs.append("symspell_prefix_length")
    if exp_a.distance_metric != exp_b.distance_metric:
        diffs.append("distance_metric")
    return diffs


def _compute_run_deltas(
    baseline_run: Dict[str, Any],
    variant_run: Dict[str, Any],
) -> Dict[str, Any]:
    bt = baseline_run.get("timing") or {}
    vt = variant_run.get("timing") or {}
    bm = baseline_run.get("memory") or {}
    vm = variant_run.get("memory") or {}
    bc = baseline_run.get("correctness") or {}
    vc = variant_run.get("correctness") or {}

    base_med = float(bt.get("median_query_ms") or 0.0)
    var_med = float(vt.get("median_query_ms") or 0.0)
    med_delta = var_med - base_med
    rel_pct = ((var_med - base_med) / base_med * 100.0) if base_med > 1e-12 else None

    base_build = float(bt.get("index_build_ms") or 0.0)
    var_build = float(vt.get("index_build_ms") or 0.0)

    base_heap = int(bm.get("index_heap_bytes") or 0)
    var_heap = int(vm.get("index_heap_bytes") or 0)

    top1_a = bc.get("top_1_accuracy")
    top1_b = vc.get("top_1_accuracy")
    top1_delta_pp = (
        round((float(top1_b) - float(top1_a)) * 100.0, 4)
        if isinstance(top1_a, (int, float)) and isinstance(top1_b, (int, float))
        else None
    )

    mrr_a = bc.get("mrr")
    mrr_b = vc.get("mrr")
    mrr_delta_pp = (
        round((float(mrr_b) - float(mrr_a)) * 100.0, 4)
        if isinstance(mrr_a, (int, float)) and isinstance(mrr_b, (int, float))
        else None
    )

    return {
        "baseline_median_ms": round(base_med, 6),
        "variant_median_ms": round(var_med, 6),
        "median_latency_delta_ms": round(med_delta, 6),
        "relative_median_change_pct": round(rel_pct, 4) if rel_pct is not None else None,
        "build_time_delta_ms": round(var_build - base_build, 6),
        "index_heap_delta_bytes": var_heap - base_heap,
        "top_1_accuracy_delta_pp": top1_delta_pp,
        "mrr_delta_pp": mrr_delta_pp,
    }


class AblationAnalyzer:
    """Identifies clean single-variable ablation comparisons and rejects confounded pairs."""

    def analyze(self, experiments: List[ValidatedExperiment]) -> Dict[str, Any]:
        ablation_comparisons: List[Dict[str, Any]] = []
        confounded_rejected: List[Dict[str, Any]] = []

        # 1) Within-experiment isolated BK-Tree Damerau-Levenshtein ablation vs primary Levenshtein BK-Tree
        for exp in experiments:
            if "bk_tree" in exp.primary_runs and exp.isolated_runs:
                base_bk = exp.primary_runs["bk_tree"]
                for iso in exp.isolated_runs:
                    if iso.get("algorithm") == "bk_tree" and iso.get("metric") != base_bk.get("metric"):
                        ablation_comparisons.append(
                            {
                                "ablation_factor": "distance_metric",
                                "algorithm": "bk_tree",
                                "baseline_experiment_id": exp.experiment_id,
                                "variant_experiment_id": exp.experiment_id,
                                "baseline_value": str(base_bk.get("metric")),
                                "variant_value": str(iso.get("metric")),
                                "dataset_id": exp.dataset_id,
                                "dictionary_size": exp.selected_dictionary_count,
                                "deltas": _compute_run_deltas(base_bk, iso),
                                "notes": "Controlled within-experiment comparison of BK-Tree Damerau-Levenshtein vs Levenshtein.",
                            }
                        )

        # 2) Cross-experiment single-variable ablation isolation
        n = len(experiments)
        for i in range(n):
            for j in range(i + 1, n):
                exp_a = experiments[i]
                exp_b = experiments[j]
                diffs = _differing_factors(exp_a, exp_b)
                if not diffs:
                    continue

                if len(diffs) > 1:
                    # Reject confounded multi-factor comparisons explicitly!
                    confounded_rejected.append(
                        {
                            "experiment_a": exp_a.experiment_id,
                            "experiment_b": exp_b.experiment_id,
                            "differing_parameters": diffs,
                            "reason": (
                                f"Confounded comparison: {len(diffs)} parameters differ simultaneously "
                                f"({', '.join(diffs)}). Single-factor attribution is invalid."
                            ),
                        }
                    )
                    continue

                factor = diffs[0]
                if factor not in CONTROLLED_VARIABLES:
                    continue

                if factor == "normalization":
                    val_a = f"normalize_query={exp_a.normalize_query}, {exp_a.normalization_profile}"
                    val_b = f"normalize_query={exp_b.normalize_query}, {exp_b.normalization_profile}"
                elif factor == "max_edit_distance":
                    val_a = f"k={exp_a.max_edit_distance}"
                    val_b = f"k={exp_b.max_edit_distance}"
                elif factor == "symspell_prefix_length":
                    val_a = f"prefix_length={exp_a.symspell_prefix_length}"
                    val_b = f"prefix_length={exp_b.symspell_prefix_length}"
                else:
                    val_a = exp_a.distance_metric
                    val_b = exp_b.distance_metric

                shared_algs = [
                    alg for alg in exp_a.primary_runs.keys() if alg in exp_b.primary_runs
                ]
                if factor == "symspell_prefix_length":
                    shared_algs = [alg for alg in shared_algs if alg == "symspell"]

                for alg in shared_algs:
                    ablation_comparisons.append(
                        {
                            "ablation_factor": factor,
                            "algorithm": alg,
                            "baseline_experiment_id": exp_a.experiment_id,
                            "variant_experiment_id": exp_b.experiment_id,
                            "baseline_value": val_a,
                            "variant_value": val_b,
                            "dataset_id": exp_a.dataset_id,
                            "dictionary_size": exp_a.selected_dictionary_count,
                            "deltas": _compute_run_deltas(
                                exp_a.primary_runs[alg], exp_b.primary_runs[alg]
                            ),
                            "notes": f"Verified single-variable ablation on '{factor}'; all other parameters identical.",
                        }
                    )

        covered_factors = sorted({item["ablation_factor"] for item in ablation_comparisons})
        missing_factors = [f for f in CONTROLLED_VARIABLES if f not in covered_factors]

        return {
            "status": "completed" if ablation_comparisons else "unavailable",
            "total_clean_ablations": len(ablation_comparisons),
            "covered_factors": covered_factors,
            "missing_factors": missing_factors,
            "ablations": ablation_comparisons,
            "confounded_pairs_rejected": confounded_rejected,
            "missing_configurations_note": (
                f"No clean single-variable pairs found for: {', '.join(missing_factors)}."
                if missing_factors
                else "All standard ablation factors have at least one controlled pair."
            ),
        }
