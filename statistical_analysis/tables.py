from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

from backend.app.services.dataset_pipeline.ingestion import confine_path
from statistical_analysis.config import PANDAS_AVAILABLE, pd, validate_analysis_id


def _write_csv_table(path: Path, fieldnames: List[str], rows: List[Dict[str, Any]]) -> None:
    """Write full-precision CSV using Pandas when installed or csv.DictWriter otherwise."""
    if PANDAS_AVAILABLE and pd is not None:
        df = pd.DataFrame(rows, columns=fieldnames)
        df.to_csv(path, index=False, encoding="utf-8")
        return

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fieldnames})


class ResearchTableExporter:
    """Exports publication-ready full-precision CSV and JSON research tables."""

    def build_performance_rows(
        self,
        descriptive_runs: List[Dict[str, Any]],
        confidence_intervals_by_key: Dict[str, Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for run in descriptive_runs:
            exp_id = run["experiment_id"]
            alg = run["algorithm"]
            ci_key = f"{exp_id}::{alg}"
            med_ci = (confidence_intervals_by_key.get(ci_key) or {}).get("median_latency_ms") or {}
            lat = run.get("latency_ms") or {}
            mem = run.get("memory") or {}
            bld = run.get("index_construction") or {}
            rows.append(
                {
                    "experiment_id": exp_id,
                    "algorithm": alg,
                    "metric": run.get("metric"),
                    "prefix_length": run.get("prefix_length"),
                    "dictionary_size": run.get("dictionary_size"),
                    "query_count": run.get("query_count"),
                    "query_data_category": run.get("query_data_category"),
                    "comparable_to_primary": run.get("comparable_to_primary"),
                    "build_time_ms": bld.get("build_time_ms"),
                    "latency_mean_ms": lat.get("mean"),
                    "latency_median_ms": lat.get("median"),
                    "latency_median_ci_lower_ms": med_ci.get("lower"),
                    "latency_median_ci_upper_ms": med_ci.get("upper"),
                    "latency_std_ms": lat.get("std"),
                    "latency_q1_ms": lat.get("q1"),
                    "latency_q3_ms": lat.get("q3"),
                    "latency_iqr_ms": lat.get("iqr"),
                    "latency_p90_ms": lat.get("p90"),
                    "latency_p95_ms": lat.get("p95"),
                    "latency_p99_ms": lat.get("p99"),
                    "latency_min_ms": lat.get("min"),
                    "latency_max_ms": lat.get("max"),
                    "throughput_qps": run.get("throughput_qps"),
                    "index_heap_bytes_estimated": mem.get("index_heap_bytes"),
                    "peak_rss_bytes_os": mem.get("peak_rss_bytes"),
                }
            )
        return rows

    def build_accuracy_rows(
        self,
        accuracy_reports: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for report in accuracy_reports:
            exp_id = report.get("experiment_id")
            q_cat = report.get("query_data_category")
            is_synth = report.get("is_synthetic_evaluation")
            for alg, acc in (report.get("by_algorithm") or {}).items():
                tax = acc.get("error_taxonomy") or {}
                rows.append(
                    {
                        "experiment_id": exp_id,
                        "algorithm": alg,
                        "query_data_category": q_cat,
                        "is_synthetic_evaluation": is_synth,
                        "ground_truth_available": acc.get("ground_truth_available"),
                        "evaluated_queries": acc.get("evaluated_queries"),
                        "top_k": acc.get("top_k"),
                        "top_1_accuracy": acc.get("top_1_accuracy"),
                        "top_3_accuracy": acc.get("top_3_accuracy"),
                        "top_5_accuracy": acc.get("top_5_accuracy"),
                        "top_k_accuracy": acc.get("top_k_accuracy"),
                        "mrr": acc.get("mrr"),
                        "precision_at_k": acc.get("precision_at_k"),
                        "recall_at_k": acc.get("recall_at_k"),
                        "candidate_recall_at_max_edit_distance": acc.get(
                            "candidate_recall_at_max_edit_distance"
                        ),
                        "no_result_rate": acc.get("no_result_rate"),
                        "ranking_error_count": tax.get("ranking_error"),
                        "missing_target_error_count": tax.get("missing_target_error"),
                        "no_result_error_count": tax.get("no_result_error"),
                    }
                )
        return rows

    def build_statistical_test_rows(
        self,
        hypothesis_suites: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for suite in hypothesis_suites:
            if not suite.get("available"):
                continue
            exp_id = suite.get("experiment_id")
            alpha = suite.get("alpha")
            for comp in suite.get("comparisons") or []:
                w = comp.get("wilcoxon") or {}
                p = comp.get("permutation") or {}
                ci = comp.get("paired_difference_ci") or {}
                eff = comp.get("effect_sizes") or {}
                rows.append(
                    {
                        "experiment_id": exp_id,
                        "pair_id": comp.get("pair_id"),
                        "algorithm_a": comp.get("algorithm_a"),
                        "algorithm_b": comp.get("algorithm_b"),
                        "compatible": comp.get("compatible"),
                        "metric_compared": comp.get("metric_compared"),
                        "alpha": alpha,
                        "sample_size": w.get("sample_size") or p.get("sample_size"),
                        "effective_non_zero_n": w.get("effective_non_zero_n"),
                        "wilcoxon_statistic": w.get("statistic"),
                        "wilcoxon_raw_p_value": w.get("raw_p_value"),
                        "wilcoxon_adjusted_p_holm": w.get("adjusted_p_value_holm"),
                        "wilcoxon_significant": w.get("significant_at_alpha"),
                        "permutation_observed_mean_diff_ms": p.get("observed_mean_diff"),
                        "permutation_raw_p_value": p.get("raw_p_value"),
                        "permutation_adjusted_p_holm": p.get("adjusted_p_value_holm"),
                        "permutation_significant": p.get("significant_at_alpha"),
                        "median_diff_ci_lower_ms": ci.get("lower"),
                        "median_diff_ci_upper_ms": ci.get("upper"),
                        "rank_biserial_r": eff.get("rank_biserial_r"),
                        "rank_biserial_magnitude": eff.get("rank_biserial_magnitude"),
                        "cohens_dz": eff.get("cohens_dz"),
                        "median_difference_a_minus_b_ms": eff.get("median_difference_a_minus_b"),
                        "relative_median_difference_pct": eff.get(
                            "relative_median_difference_pct"
                        ),
                        "top_1_accuracy_diff_pp": eff.get("top_1_accuracy_diff_pp"),
                    }
                )
        return rows

    def build_scaling_rows(self, scaling_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        series_by_alg = scaling_result.get("series_by_algorithm") or {}
        fits = scaling_result.get("fits_by_algorithm") or {}
        for alg, points in series_by_alg.items():
            alg_fit = fits.get(alg) or {}
            lat_fit = alg_fit.get("query_median_latency") or {}
            bld_fit = alg_fit.get("index_build_time") or {}
            heap_fit = alg_fit.get("index_heap_memory") or {}
            for pt in points:
                rows.append(
                    {
                        "algorithm": alg,
                        "experiment_id": pt.get("experiment_id"),
                        "dictionary_size": pt.get("dictionary_size"),
                        "median_query_ms": pt.get("median_query_ms"),
                        "mean_query_ms": pt.get("mean_query_ms"),
                        "p95_query_ms": pt.get("p95_query_ms"),
                        "index_build_ms": pt.get("index_build_ms"),
                        "index_heap_bytes": pt.get("index_heap_bytes"),
                        "peak_rss_bytes": pt.get("peak_rss_bytes"),
                        "latency_loglog_beta": lat_fit.get("beta"),
                        "latency_loglog_r_squared": lat_fit.get("r_squared"),
                        "build_loglog_beta": bld_fit.get("beta"),
                        "heap_loglog_beta": heap_fit.get("beta"),
                    }
                )
        return rows

    def export_tables(
        self,
        *,
        analysis_dir: Path,
        analysis_id: str,
        performance_rows: List[Dict[str, Any]],
        accuracy_rows: List[Dict[str, Any]],
        statistical_rows: List[Dict[str, Any]],
        scaling_rows: List[Dict[str, Any]],
        ablation_rows: List[Dict[str, Any]],
    ) -> Dict[str, str]:
        clean_id = validate_analysis_id(analysis_id)
        analysis_dir.mkdir(parents=True, exist_ok=True)

        specs = [
            ("performance_summary", performance_rows, [
                "experiment_id", "algorithm", "metric", "prefix_length", "dictionary_size",
                "query_count", "query_data_category", "comparable_to_primary", "build_time_ms",
                "latency_mean_ms", "latency_median_ms", "latency_median_ci_lower_ms",
                "latency_median_ci_upper_ms", "latency_std_ms", "latency_q1_ms",
                "latency_q3_ms", "latency_iqr_ms", "latency_p90_ms", "latency_p95_ms",
                "latency_p99_ms", "latency_min_ms", "latency_max_ms", "throughput_qps",
                "index_heap_bytes_estimated", "peak_rss_bytes_os",
            ]),
            ("accuracy_summary", accuracy_rows, [
                "experiment_id", "algorithm", "query_data_category", "is_synthetic_evaluation",
                "ground_truth_available", "evaluated_queries", "top_k", "top_1_accuracy",
                "top_3_accuracy", "top_5_accuracy", "top_k_accuracy", "mrr",
                "precision_at_k", "recall_at_k", "candidate_recall_at_max_edit_distance",
                "no_result_rate", "ranking_error_count", "missing_target_error_count",
                "no_result_error_count",
            ]),
            ("statistical_tests", statistical_rows, [
                "experiment_id", "pair_id", "algorithm_a", "algorithm_b", "compatible",
                "metric_compared", "alpha", "sample_size", "effective_non_zero_n",
                "wilcoxon_statistic", "wilcoxon_raw_p_value", "wilcoxon_adjusted_p_holm",
                "wilcoxon_significant", "permutation_observed_mean_diff_ms",
                "permutation_raw_p_value", "permutation_adjusted_p_holm",
                "permutation_significant", "median_diff_ci_lower_ms", "median_diff_ci_upper_ms",
                "rank_biserial_r", "rank_biserial_magnitude", "cohens_dz",
                "median_difference_a_minus_b_ms", "relative_median_difference_pct",
                "top_1_accuracy_diff_pp",
            ]),
            ("scaling_summary", scaling_rows, [
                "algorithm", "experiment_id", "dictionary_size", "median_query_ms",
                "mean_query_ms", "p95_query_ms", "index_build_ms", "index_heap_bytes",
                "peak_rss_bytes", "latency_loglog_beta", "latency_loglog_r_squared",
                "build_loglog_beta", "heap_loglog_beta",
            ]),
            ("ablation_summary", ablation_rows, [
                "ablation_factor", "algorithm", "baseline_experiment_id",
                "variant_experiment_id", "baseline_value", "variant_value",
                "dataset_id", "dictionary_size", "baseline_median_ms",
                "variant_median_ms", "median_latency_delta_ms",
                "relative_median_change_pct", "build_time_delta_ms",
                "index_heap_delta_bytes", "top_1_accuracy_delta_pp", "mrr_delta_pp",
            ]),
        ]

        rel_paths: Dict[str, str] = {}
        for name, rows, cols in specs:
            csv_path = confine_path(analysis_dir, analysis_dir / f"{name}.csv")
            json_path = confine_path(analysis_dir, analysis_dir / f"{name}.json")
            _write_csv_table(csv_path, cols, rows)
            json_path.write_text(
                json.dumps(rows, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            rel_paths[f"{name}_csv"] = f"results/processed/analysis/{clean_id}/{name}.csv"
            rel_paths[f"{name}_json"] = f"results/processed/analysis/{clean_id}/{name}.json"

        return rel_paths
