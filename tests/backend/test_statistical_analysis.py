from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

from statistical_analysis.ablation import AblationAnalyzer
from statistical_analysis.accuracy_analysis import AccuracyErrorAnalyzer
from statistical_analysis.confidence_intervals import ConfidenceIntervalCalculator
from statistical_analysis.config import (
    MATPLOTLIB_AVAILABLE,
    AnalysisValidationError,
    StatisticalAnalysisConfig,
)
from statistical_analysis.descriptive import (
    DescriptiveStatisticsCalculator,
    compute_numeric_summary,
)
from statistical_analysis.effect_sizes import EffectSizeCalculator
from statistical_analysis.hypothesis_testing import (
    HypothesisTester,
    compute_paired_permutation_test,
    compute_wilcoxon_signed_rank,
    holm_bonferroni_adjust,
)
from statistical_analysis.report import StatisticalAnalysisPipeline
from statistical_analysis.scaling import ScalingAnalyzer, fit_log_log_scaling
from statistical_analysis.validator import ExperimentValidator


class _TempWorkspaceSettings:
    def __init__(self, root: Path) -> None:
        self.project_root = root
        self.dataset_dir = root / "dataset"
        self.dataset_processed_path = self.dataset_dir / "processed"
        self.dataset_manifests_path = self.dataset_dir / "manifests"
        self.dataset_synthetic_errors_path = self.dataset_dir / "synthetic_errors"
        self.dataset_splits_path = self.dataset_dir / "splits"
        self.experiments_path = root / "experiments"
        self.results_path = root / "results"
        for d in (
            self.dataset_processed_path,
            self.dataset_manifests_path,
            self.dataset_synthetic_errors_path,
            self.dataset_splits_path,
            self.experiments_path / "configs",
            self.results_path / "raw",
            self.results_path / "processed",
            self.results_path / "figures",
        ):
            d.mkdir(parents=True, exist_ok=True)


def _make_raw_experiment(
    *,
    exp_id: str,
    dict_size: int = 1000,
    max_edit_distance: int = 2,
    symspell_prefix_length: int = 7,
    normalize_query: bool = True,
    normalize_alif: bool = False,
    query_category: str = "synthetic_evaluation_data",
    query_source: str = "synthetic_errors",
    per_query_scales: Dict[str, float] | None = None,
    include_ground_truth: bool = True,
) -> Dict[str, Any]:
    scales = per_query_scales or {
        "bk_tree": 1.20,
        "symspell": 0.25,
        "trie_levenshtein": 0.65,
    }
    query_count = 12
    ground_truth: List[Dict[str, Any]] = []
    words = [
        ("كتااب", "كتاب", 1, ["insertion"]),
        ("مدرة", "مدرسة", 1, ["deletion"]),
        ("قلمم", "قلم", 1, ["insertion"]),
        ("علم", "علم", 0, []),
        ("تارخ", "تاريخ", 1, ["deletion"]),
        ("شمسس", "شمس", 1, ["insertion"]),
        ("قمرر", "قمر", 1, ["insertion"]),
        ("بحر", "بحر", 0, []),
        ("جبل", "جبل", 0, []),
        ("سماا", "سماء", 1, ["substitution"]),
        ("ارض", "أرض", 1, ["substitution"]),
        ("مساف", "مسافر", 1, ["deletion"]),
    ]

    alg_runs: List[Dict[str, Any]] = []
    for alg_idx, (alg, base_ms) in enumerate(scales.items()):
        pq = [round(base_ms + 0.03 * ((i * (alg_idx + 1)) % 5), 6) for i in range(query_count)]
        preds: List[Dict[str, Any]] = []
        for qi, (inc, cor, _, _) in enumerate(words):
            if alg == "bk_tree" and qi == 1:
                # Simulate ranking error (rank 2) on one item for error taxonomy coverage
                cands = [
                    {"term": "مدرس", "normalized_term": "مدرس", "edit_distance": 1, "frequency": 10, "similarity_score": 0.8},
                    {"term": cor, "normalized_term": cor, "edit_distance": 1, "frequency": 50, "similarity_score": 0.8},
                ]
            elif alg == "bk_tree" and qi == 9:
                # Simulate no-result error on one item
                cands = []
            elif alg == "trie_levenshtein" and qi == 10:
                # Simulate missing-target error (returned wrong candidate)
                cands = [
                    {"term": "غرض", "normalized_term": "غرض", "edit_distance": 1, "frequency": 20, "similarity_score": 0.67},
                ]
            else:
                cands = [
                    {"term": cor, "normalized_term": cor, "edit_distance": 1, "frequency": 100, "similarity_score": 0.9},
                ]
            preds.append(
                {
                    "query": inc,
                    "normalized_query": inc,
                    "mean_elapsed_ms": pq[qi],
                    "states_visited": 10 * (alg_idx + 1),
                    "transitions_evaluated": 20,
                    "branches_pruned": 5,
                    "candidates": cands,
                }
            )

        sorted_pq = sorted(pq)
        mean_val = sum(pq) / float(len(pq))
        med_val = sorted_pq[len(sorted_pq) // 2]
        alg_runs.append(
            {
                "algorithm": alg,
                "metric": "levenshtein",
                "is_ablation_isolated": False,
                "comparable_to_primary": True,
                "prefix_length": symspell_prefix_length if alg == "symspell" else None,
                "timing": {
                    "index_build_ms": round(4.0 * (dict_size / 1000.0) * (alg_idx + 1), 4),
                    "min_query_ms": sorted_pq[0],
                    "p25_query_ms": sorted_pq[len(sorted_pq) // 4],
                    "median_query_ms": med_val,
                    "mean_query_ms": mean_val,
                    "p75_query_ms": sorted_pq[(3 * len(sorted_pq)) // 4],
                    "iqr_query_ms": sorted_pq[(3 * len(sorted_pq)) // 4] - sorted_pq[len(sorted_pq) // 4],
                    "p95_query_ms": sorted_pq[-1],
                    "p99_query_ms": sorted_pq[-1],
                    "max_query_ms": sorted_pq[-1],
                    "std_query_ms": 0.04,
                    "mean_batch_ms": sum(pq),
                    "throughput_qps": 1000.0 / mean_val,
                    "trials": [
                        {"trial_index": 0, "mean_query_ms": mean_val, "median_query_ms": med_val},
                        {"trial_index": 1, "mean_query_ms": mean_val * 1.02, "median_query_ms": med_val * 1.01},
                    ],
                    "per_query_mean_ms": pq,
                },
                "memory": {
                    "index_heap_bytes": int(dict_size * (64 if alg != "symspell" else 320)),
                    "peak_rss_bytes": int(8_000_000 + dict_size * (128 if alg != "symspell" else 640)),
                    "index_heap_mb": round((dict_size * (64 if alg != "symspell" else 320)) / (1024 * 1024), 6),
                    "peak_rss_mb": round((8_000_000 + dict_size * (128 if alg != "symspell" else 640)) / (1024 * 1024), 4),
                    "memory_is_estimated": True,
                    "calculation_notes": "estimated heap bytes + OS ru_maxrss",
                    "structural_counts": {"node_count": dict_size},
                },
                "correctness": {
                    "ground_truth_available": include_ground_truth,
                    "evaluated_queries": query_count,
                    "top_1_accuracy": 0.833333 if include_ground_truth else None,
                    "top_k_accuracy": 0.916667 if include_ground_truth else None,
                    "mrr": 0.875 if include_ground_truth else None,
                    "recall_at_max_edit_distance": 0.916667 if include_ground_truth else None,
                    "empty_result_queries": 1 if alg == "bk_tree" else 0,
                    "total_states_visited": 120,
                    "total_transitions_evaluated": 240,
                    "total_branches_pruned": 60,
                },
                "predictions": preds,
            }
        )

    if include_ground_truth:
        for inc, cor, ed, ops in words:
            ground_truth.append(
                {
                    "incorrect_word": inc,
                    "correct_word": cor,
                    "edit_count": ed,
                    "operations_applied": ops,
                    "data_category": query_category,
                }
            )

    return {
        "experiment_id": exp_id,
        "title": f"Test Experiment {exp_id}",
        "status": "completed",
        "created_at_utc": f"2026-12-12T12:00:00+00:00",
        "config": {
            "experiment_id": exp_id,
            "dataset_id": "ds_arabic_test",
            "distance_metric": "levenshtein",
            "max_edit_distance": max_edit_distance,
            "top_k": 5,
            "symspell_prefix_length": symspell_prefix_length,
            "warmup_runs": 2,
            "measured_trials": 2,
            "random_seed": 42,
            "normalize_query": normalize_query,
            "normalization_profile": {
                "unicode_normalization": "NFC",
                "normalize_alif": normalize_alif,
                "normalize_alif_maqsura": False,
                "normalize_ta_marbuta": False,
                "strip_diacritics": False,
                "strip_tatweel": True,
                "normalize_whitespace": True,
            },
        },
        "metadata": {
            "timestamp_utc": "2026-12-12T12:00:00+00:00",
            "dataset_provenance": {
                "dataset_id": "ds_arabic_test",
                "dataset_name": "Arabic Test Corpus",
                "selected_dictionary_count": dict_size,
                "total_available_entries": 5000,
            },
            "query_provenance": {
                "query_source": query_source,
                "query_data_category": query_category,
                "query_count": query_count,
                "has_ground_truth": include_ground_truth,
            },
        },
        "fairness": {
            "is_fair_primary_comparison": True,
            "primary_metric": "levenshtein",
            "primary_algorithms": ["bk_tree", "symspell", "trie_levenshtein"],
            "warnings": [],
        },
        "algorithm_runs": alg_runs,
        "query_ground_truth": ground_truth if include_ground_truth else [],
    }


class StatisticalAnalysisTests(unittest.TestCase):
    def test_descriptive_statistics_and_edge_cases(self) -> None:
        empty = compute_numeric_summary([])
        self.assertEqual(empty["count"], 0)
        self.assertIsNone(empty["mean"])
        self.assertIsNone(empty["iqr"])

        # Non-finite filtering + exact quartile checks
        data = [1.0, 2.0, 3.0, 4.0, 5.0, float("nan"), float("inf")]
        summary = compute_numeric_summary(data)
        self.assertEqual(summary["count"], 5)
        self.assertEqual(summary["dropped_non_finite"], 2)
        self.assertAlmostEqual(summary["mean"], 3.0, places=6)
        self.assertAlmostEqual(summary["median"], 3.0, places=6)
        self.assertAlmostEqual(summary["q1"], 2.0, places=6)
        self.assertAlmostEqual(summary["q3"], 4.0, places=6)
        self.assertAlmostEqual(summary["iqr"], 2.0, places=6)
        self.assertAlmostEqual(summary["variance"], 2.5, places=6)
        self.assertAlmostEqual(summary["std"], math.sqrt(2.5), places=6)

    def test_bootstrap_ci_reproducibility_and_small_samples(self) -> None:
        ci_calc = ConfidenceIntervalCalculator()
        vals = [0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55]
        c1 = ci_calc.bootstrap_ci(vals, statistic="median", resamples=500, seed=123)
        c2 = ci_calc.bootstrap_ci(vals, statistic="median", resamples=500, seed=123)
        self.assertEqual(c1["status"], "completed")
        self.assertEqual(c1["lower"], c2["lower"])
        self.assertEqual(c1["upper"], c2["upper"])
        self.assertLessEqual(c1["lower"], c1["point_estimate"])
        self.assertLessEqual(c1["point_estimate"], c1["upper"])

        # Insufficient samples (n < 2)
        small = ci_calc.bootstrap_ci([0.5], statistic="median", resamples=500, seed=123)
        self.assertEqual(small["status"], "insufficient_samples")
        self.assertIsNone(small["lower"])

        # Paired difference preserves query pairing
        a = [1.0, 2.0, 3.0, 4.0, 5.0]
        b = [0.5, 1.5, 2.5, 3.5, 4.5]
        paired = ci_calc.paired_difference_ci(a, b, statistic="median_diff", resamples=300, seed=42)
        self.assertEqual(paired["status"], "completed")
        self.assertAlmostEqual(paired["lower"], 0.5, places=6)
        self.assertAlmostEqual(paired["upper"], 0.5, places=6)

    def test_wilcoxon_permutation_and_holm_bonferroni(self) -> None:
        # Identical distributions
        same = compute_wilcoxon_signed_rank([1.0, 2.0, 3.0, 4.0, 5.0], [1.0, 2.0, 3.0, 4.0, 5.0])
        self.assertEqual(same["status"], "identical_distributions")
        self.assertEqual(same["p_value"], 1.0)

        # Ties + zeros handling
        a = [1.5, 1.2, 1.8, 1.8, 2.0, 1.4, 1.6, 1.7, 1.9, 2.1]
        b = [0.3, 0.3, 0.4, 0.4, 0.5, 0.2, 0.3, 0.4, 0.5, 2.1]
        w_res = compute_wilcoxon_signed_rank(a, b)
        self.assertEqual(w_res["status"], "completed")
        self.assertEqual(w_res["zero_difference_count"], 1)
        self.assertLess(w_res["p_value"], 0.02)

        # Small effective sample size n_eff < 5
        tiny = compute_wilcoxon_signed_rank([1.0, 2.0, 3.0, 4.0], [0.5, 1.5, 2.5, 3.5])
        self.assertEqual(tiny["status"], "insufficient_effective_samples")

        # Permutation reproducibility
        p1 = compute_paired_permutation_test(a, b, permutations=500, seed=77)
        p2 = compute_paired_permutation_test(a, b, permutations=500, seed=77)
        self.assertEqual(p1["p_value"], p2["p_value"])
        self.assertLess(p1["p_value"], 0.02)

        # Holm-Bonferroni preserves None and adjusts monotonically
        adj = holm_bonferroni_adjust([0.005, 0.03, 0.20, None])
        self.assertAlmostEqual(adj[0], 0.015, places=6)
        self.assertAlmostEqual(adj[1], 0.06, places=6)
        self.assertAlmostEqual(adj[2], 0.20, places=6)
        self.assertIsNone(adj[3])

    def test_effect_sizes(self) -> None:
        calc = EffectSizeCalculator()
        eff = calc.compute_paired_effects(
            algorithm_a="bk_tree",
            algorithm_b="symspell",
            series_a=[2.0, 2.2, 2.4, 2.6, 2.8],
            series_b=[0.4, 0.5, 0.6, 0.7, 0.8],
            w_plus=15.0,
            w_minus=0.0,
        )
        self.assertTrue(eff["available"])
        self.assertAlmostEqual(eff["rank_biserial_r"], 1.0, places=6)
        self.assertEqual(eff["rank_biserial_magnitude"], "large")
        self.assertGreater(eff["cohens_dz"], 1.0)
        self.assertAlmostEqual(eff["median_difference_a_minus_b"], 1.8, places=6)

    def test_scaling_analysis_fit_and_insufficient_sizes(self) -> None:
        fit = fit_log_log_scaling([100, 1000, 10000], [1.0, 10.0, 100.0])
        self.assertTrue(fit["available"])
        self.assertAlmostEqual(fit["beta"], 1.0, places=4)
        self.assertAlmostEqual(fit["r_squared"], 1.0, places=6)

        with tempfile.TemporaryDirectory() as tmp:
            settings = _TempWorkspaceSettings(Path(tmp))
            raw_dir = settings.results_path / "raw"
            (raw_dir / "exp_s1.json").write_text(
                json.dumps(_make_raw_experiment(exp_id="exp_s1", dict_size=500)),
                encoding="utf-8",
            )
            pipeline = StatisticalAnalysisPipeline(settings)
            scaling_single = pipeline.run_scaling_only()["scaling"]
            self.assertEqual(scaling_single["status"], "unavailable")

            # Add 2nd and 3rd sizes
            (raw_dir / "exp_s2.json").write_text(
                json.dumps(
                    _make_raw_experiment(
                        exp_id="exp_s2",
                        dict_size=2000,
                        per_query_scales={"bk_tree": 2.4, "symspell": 0.28, "trie_levenshtein": 1.1},
                    )
                ),
                encoding="utf-8",
            )
            (raw_dir / "exp_s3.json").write_text(
                json.dumps(
                    _make_raw_experiment(
                        exp_id="exp_s3",
                        dict_size=8000,
                        per_query_scales={"bk_tree": 4.8, "symspell": 0.31, "trie_levenshtein": 1.9},
                    )
                ),
                encoding="utf-8",
            )
            scaling_multi = pipeline.run_scaling_only()["scaling"]
            self.assertEqual(scaling_multi["status"], "completed")
            self.assertEqual(scaling_multi["distinct_dictionary_sizes"], [500, 2000, 8000])
            bk_fit = scaling_multi["fits_by_algorithm"]["bk_tree"]["query_median_latency"]
            self.assertTrue(bk_fit["available"])
            self.assertGreater(bk_fit["beta"], 0.3)

    def test_ablation_isolates_single_factor_and_rejects_confounded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = _TempWorkspaceSettings(Path(tmp))
            raw_dir = settings.results_path / "raw"
            (raw_dir / "exp_base.json").write_text(
                json.dumps(_make_raw_experiment(exp_id="exp_base", max_edit_distance=1, normalize_alif=False)),
                encoding="utf-8",
            )
            # Clean single-factor change: max_edit_distance=2
            (raw_dir / "exp_k2.json").write_text(
                json.dumps(_make_raw_experiment(exp_id="exp_k2", max_edit_distance=2, normalize_alif=False)),
                encoding="utf-8",
            )
            # Confounded vs exp_base: BOTH max_edit_distance=2 AND normalize_alif=True (and clean vs exp_k2!)
            (raw_dir / "exp_alif_k2.json").write_text(
                json.dumps(_make_raw_experiment(exp_id="exp_alif_k2", max_edit_distance=2, normalize_alif=True)),
                encoding="utf-8",
            )
            pipeline = StatisticalAnalysisPipeline(settings)
            ablation = pipeline.run_ablation_only()["ablation"]
            self.assertEqual(ablation["status"], "completed")
            factors = {item["ablation_factor"] for item in ablation["ablations"]}
            self.assertIn("max_edit_distance", factors)
            self.assertIn("normalization", factors)
            self.assertEqual(len(ablation["confounded_pairs_rejected"]), 1)
            self.assertEqual(
                set(ablation["confounded_pairs_rejected"][0]["differing_parameters"]),
                {"max_edit_distance", "normalization"},
            )

    def test_validator_preserves_invalid_and_full_pipeline_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = _TempWorkspaceSettings(Path(tmp))
            raw_dir = settings.results_path / "raw"

            # 1 valid synthetic experiment + 1 valid held-out corpus experiment + 1 invalid incomplete experiment
            (raw_dir / "exp_valid_synth.json").write_text(
                json.dumps(_make_raw_experiment(exp_id="exp_valid_synth", include_ground_truth=True)),
                encoding="utf-8",
            )
            (raw_dir / "exp_valid_real.json").write_text(
                json.dumps(
                    _make_raw_experiment(
                        exp_id="exp_valid_real",
                        query_category="held_out_test_split_queries",
                        query_source="test_split",
                        include_ground_truth=False,
                    )
                ),
                encoding="utf-8",
            )
            (raw_dir / "exp_failed.json").write_text(
                json.dumps({"experiment_id": "exp_failed", "status": "failed", "algorithm_runs": []}),
                encoding="utf-8",
            )

            pipeline = StatisticalAnalysisPipeline(settings)
            inventory = pipeline.get_experiment_inventory()
            self.assertEqual(inventory["valid_count"], 2)
            self.assertEqual(inventory["excluded_count"], 1)
            self.assertEqual(inventory["excluded_experiments"][0]["experiment_id"], "exp_failed")

            cfg = StatisticalAnalysisConfig(
                analysis_id="unit_test_run",
                alpha=0.05,
                confidence_level=0.95,
                bootstrap_resamples=300,
                permutation_resamples=400,
                random_seed=42,
                test_mode="both",
                generate_figures=True,
            )
            report = pipeline.run_full_analysis(cfg)
            self.assertEqual(report["valid_experiments_count"], 2)
            self.assertEqual(report["excluded_experiments_count"], 1)
            self.assertEqual(
                set(report["data_stratification"]["query_categories_present"]),
                {"synthetic_evaluation_data", "held_out_test_split_queries"},
            )

            # Verify CSV/JSON files were written
            for rel_key in (
                "performance_summary_csv",
                "accuracy_summary_csv",
                "statistical_tests_csv",
                "scaling_summary_csv",
                "ablation_summary_csv",
            ):
                p = settings.project_root / report["table_artifacts"][rel_key]
                self.assertTrue(p.is_file(), f"Missing exported file {p}")

            # Verify error taxonomy computed for exp_valid_synth
            synth_acc = next(
                rep for rep in report["accuracy_and_errors"] if rep["experiment_id"] == "exp_valid_synth"
            )
            bk_acc = synth_acc["by_algorithm"]["bk_tree"]
            self.assertTrue(bk_acc["per_query_breakdown_available"])
            self.assertEqual(bk_acc["error_taxonomy"]["ranking_error"], 1)
            self.assertEqual(bk_acc["error_taxonomy"]["no_result_error"], 1)
            self.assertIn("insertion", bk_acc["by_operation_type"])

            # Verify Dolan-Moré computed
            dm = next(d for d in report["dolan_more_profiles"] if d["experiment_id"] == "exp_valid_synth")
            self.assertTrue(dm["available"])
            self.assertGreater(len(dm["series"]), 10)

            # Verify path confinement on artifact download
            with self.assertRaises(AnalysisValidationError):
                pipeline.resolve_download_artifact("unit_test_run", "figure:../secret.png")

            # Verify Matplotlib rendering status cleanly matches availability
            figs = report["visualizations"]["figures"]
            self.assertEqual(len(figs), 12)
            if MATPLOTLIB_AVAILABLE:
                self.assertGreater(report["visualizations"]["figures_generated_count"], 0)
            else:
                self.assertEqual(report["visualizations"]["figures_generated_count"], 0)


if __name__ == "__main__":
    unittest.main()
