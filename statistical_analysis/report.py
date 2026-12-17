from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.app.services.dataset_pipeline.ingestion import confine_path
from statistical_analysis.ablation import AblationAnalyzer
from statistical_analysis.accuracy_analysis import AccuracyErrorAnalyzer
from statistical_analysis.confidence_intervals import ConfidenceIntervalCalculator
from statistical_analysis.config import (
    AnalysisValidationError,
    AnalysisWorkspaceConfig,
    StatisticalAnalysisConfig,
    get_runtime_capabilities,
    validate_analysis_id,
)
from statistical_analysis.descriptive import DescriptiveStatisticsCalculator
from statistical_analysis.hypothesis_testing import HypothesisTester
from statistical_analysis.loader import ExperimentDataLoader
from statistical_analysis.scaling import ScalingAnalyzer
from statistical_analysis.tables import ResearchTableExporter
from statistical_analysis.validator import ExperimentValidator, ValidatedExperiment
from statistical_analysis.visualizations import VisualizationGenerator


class StatisticalAnalysisPipeline:
    """End-to-end research statistical analysis, visualization, and reporting pipeline."""

    def __init__(self, settings: Optional[Any] = None) -> None:
        self._settings = settings if settings is not None else AnalysisWorkspaceConfig()
        self._loader = ExperimentDataLoader(self._settings)
        self._validator = ExperimentValidator()
        self._descriptive = DescriptiveStatisticsCalculator()
        self._ci = ConfidenceIntervalCalculator()
        self._hypothesis = HypothesisTester()
        self._scaling = ScalingAnalyzer()
        self._ablation = AblationAnalyzer()
        self._accuracy = AccuracyErrorAnalyzer(self._loader)
        self._tables = ResearchTableExporter()
        self._visualizations = VisualizationGenerator()

    def get_experiment_inventory(self) -> Dict[str, Any]:
        artifacts = self._loader.load_all()
        inventory = self._validator.validate_all(artifacts)
        return {
            "capabilities": get_runtime_capabilities(),
            "valid_count": len(inventory.valid_experiments),
            "excluded_count": len(inventory.excluded_experiments),
            "query_category_counts": inventory.category_counts(),
            "valid_experiments": [exp.metadata_summary() for exp in inventory.valid_experiments],
            "excluded_experiments": [ex.to_dict() for ex in inventory.excluded_experiments],
        }

    def run_full_analysis(self, config: StatisticalAnalysisConfig) -> Dict[str, Any]:
        config.validate()
        artifacts = self._loader.load_all(config.experiment_ids or None)
        inventory = self._validator.validate_all(artifacts)

        selected_valid: List[ValidatedExperiment] = list(inventory.valid_experiments)
        if config.query_data_category_filter:
            selected_valid = [
                exp
                for exp in selected_valid
                if exp.query_data_category == config.query_data_category_filter
            ]

        warnings: List[str] = []
        if inventory.excluded_experiments:
            warnings.append(
                f"{len(inventory.excluded_experiments)} experiment(s) excluded from analysis due to invalid or incomplete data; inspected and preserved explicitly."
            )

        categories_present = sorted({exp.query_data_category for exp in selected_valid})
        if len(categories_present) > 1:
            warnings.append(
                "Selected cohort spans multiple query data categories "
                f"({', '.join(categories_present)}); synthetic evaluation results and real corpus queries are stratified separately."
            )

        opt_flags_present = sorted(
            {exp.cpp_optimization_flags for exp in selected_valid if exp.cpp_optimization_flags}
        )
        if len(opt_flags_present) > 1:
            warnings.append(
                "Selected cohort mixes multiple C++ optimization builds "
                f"({', '.join(opt_flags_present)}); analyze -O2 and -O3 runs separately before drawing timing conclusions."
            )

        descriptive_runs: List[Dict[str, Any]] = []
        ci_by_key: Dict[str, Dict[str, Any]] = {}
        accuracy_reports: List[Dict[str, Any]] = []
        dolan_more_profiles: List[Dict[str, Any]] = []
        hypothesis_suites: List[Dict[str, Any]] = []
        runs_by_algorithm: Dict[str, List[Dict[str, Any]]] = {}

        for exp in selected_valid:
            acc_report = self._accuracy.analyze_experiment(exp)
            accuracy_reports.append(acc_report)

            # Compute Dolan-Moré performance profiles across selected algorithms in this experiment
            dm = self._descriptive.compute_dolan_more_profiles(exp, config.algorithms)
            dolan_more_profiles.append({"experiment_id": exp.experiment_id, **dm})

            # Run descriptive + bootstrap CIs per algorithm (primary and isolated runs)
            for alg, run in exp.primary_runs.items():
                if alg not in config.algorithms:
                    continue
                acc_override = (acc_report.get("by_algorithm") or {}).get(alg)
                desc = self._descriptive.compute_run_descriptive(
                    experiment=exp,
                    algorithm=alg,
                    run_payload=run,
                    accuracy_override=acc_override,
                )
                descriptive_runs.append(desc)
                runs_by_algorithm.setdefault(alg, []).append(desc)

                pq = (run.get("timing") or {}).get("per_query_mean_ms") or []
                med_ci = self._ci.bootstrap_ci(
                    pq,
                    statistic="median",
                    confidence_level=config.confidence_level,
                    resamples=config.bootstrap_resamples,
                    seed=config.random_seed,
                )
                mean_ci = self._ci.bootstrap_ci(
                    pq,
                    statistic="mean",
                    confidence_level=config.confidence_level,
                    resamples=config.bootstrap_resamples,
                    seed=config.random_seed,
                )
                p95_ci = self._ci.bootstrap_ci(
                    pq,
                    statistic="p95",
                    confidence_level=config.confidence_level,
                    resamples=config.bootstrap_resamples,
                    seed=config.random_seed,
                )
                ci_by_key[f"{exp.experiment_id}::{alg}"] = {
                    "median_latency_ms": med_ci,
                    "mean_latency_ms": mean_ci,
                    "p95_latency_ms": p95_ci,
                }

            for iso in exp.isolated_runs:
                alg = str(iso.get("algorithm", ""))
                if alg not in config.algorithms:
                    continue
                desc_iso = self._descriptive.compute_run_descriptive(
                    experiment=exp,
                    algorithm=alg,
                    run_payload=iso,
                )
                descriptive_runs.append(desc_iso)

            # Pairwise hypothesis tests within each valid experiment
            suite = self._hypothesis.run_pairwise_suite(
                experiment=exp,
                algorithms=config.algorithms,
                alpha=config.alpha,
                confidence_level=config.confidence_level,
                bootstrap_resamples=config.bootstrap_resamples,
                permutation_resamples=config.permutation_resamples,
                seed=config.random_seed,
                test_mode=config.test_mode,
            )
            hypothesis_suites.append(suite)

        multi_run_aggregates = {
            alg: self._descriptive.aggregate_across_runs(
                algorithm=alg, per_run_summaries=runs
            )
            for alg, runs in runs_by_algorithm.items()
        }

        scaling_result = self._scaling.analyze(
            selected_valid,
            query_data_category=config.query_data_category_filter,
        )
        ablation_result = self._ablation.analyze(selected_valid)

        # Build & persist research tables
        analysis_dir = confine_path(
            self._settings.results_path,
            self._settings.results_path / "processed" / "analysis" / config.analysis_id,
        )
        figures_dir = confine_path(
            self._settings.results_path,
            self._settings.results_path / "figures" / config.analysis_id,
        )

        perf_rows = self._tables.build_performance_rows(descriptive_runs, ci_by_key)
        acc_rows = self._tables.build_accuracy_rows(accuracy_reports)
        stat_rows = self._tables.build_statistical_test_rows(hypothesis_suites)
        scale_rows = self._tables.build_scaling_rows(scaling_result)
        ablation_rows: List[Dict[str, Any]] = [
            {
                "ablation_factor": item.get("ablation_factor"),
                "algorithm": item.get("algorithm"),
                "baseline_experiment_id": item.get("baseline_experiment_id"),
                "variant_experiment_id": item.get("variant_experiment_id"),
                "baseline_value": item.get("baseline_value"),
                "variant_value": item.get("variant_value"),
                "dataset_id": item.get("dataset_id"),
                "dictionary_size": item.get("dictionary_size"),
                **(item.get("deltas") or {}),
            }
            for item in (ablation_result.get("ablations") or [])
        ]

        table_artifacts = self._tables.export_tables(
            analysis_dir=analysis_dir,
            analysis_id=config.analysis_id,
            performance_rows=perf_rows,
            accuracy_rows=acc_rows,
            statistical_rows=stat_rows,
            scaling_rows=scale_rows,
            ablation_rows=ablation_rows,
        )

        visualizations = self._visualizations.generate_all(
            figures_dir=figures_dir,
            analysis_id=config.analysis_id,
            descriptive_runs=descriptive_runs,
            confidence_intervals_by_key=ci_by_key,
            accuracy_reports=accuracy_reports,
            scaling_result=scaling_result,
            ablation_result=ablation_result,
            render_files=config.generate_figures,
        )

        stratified_by_category: Dict[str, List[str]] = {}
        for exp in selected_valid:
            stratified_by_category.setdefault(exp.query_data_category, []).append(exp.experiment_id)

        report_payload: Dict[str, Any] = {
            "analysis_id": config.analysis_id,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "config": config.to_dict(),
            "capabilities": get_runtime_capabilities(),
            "warnings": warnings,
            "data_stratification": {
                "query_categories_present": categories_present,
                "experiment_ids_by_category": stratified_by_category,
                "synthetic_vs_real_policy": (
                    "Synthetically perturbed error queries (synthetic_evaluation_data) are tracked and summarized "
                    "separately from real-world or held-out corpus queries."
                ),
            },
            "valid_experiments_count": len(selected_valid),
            "valid_experiments": [exp.metadata_summary() for exp in selected_valid],
            "excluded_experiments_count": len(inventory.excluded_experiments),
            "excluded_experiments": [ex.to_dict() for ex in inventory.excluded_experiments],
            "descriptive_statistics": descriptive_runs,
            "multi_run_aggregates": multi_run_aggregates,
            "confidence_intervals": ci_by_key,
            "dolan_more_profiles": dolan_more_profiles,
            "hypothesis_tests": hypothesis_suites,
            "accuracy_and_errors": accuracy_reports,
            "scaling_analysis": scaling_result,
            "ablation_analysis": ablation_result,
            "tables": {
                "performance_summary": perf_rows,
                "accuracy_summary": acc_rows,
                "statistical_tests": stat_rows,
                "scaling_summary": scale_rows,
                "ablation_summary": ablation_rows,
            },
            "table_artifacts": table_artifacts,
            "visualizations": visualizations,
        }

        report_path = confine_path(analysis_dir, analysis_dir / "report.json")
        report_path.write_text(
            json.dumps(report_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        report_payload["report_relative_path"] = (
            f"results/processed/analysis/{config.analysis_id}/report.json"
        )
        return report_payload

    def run_scaling_only(
        self,
        *,
        experiment_ids: Optional[List[str]] = None,
        dataset_id: Optional[str] = None,
        distance_metric: str = "levenshtein",
        max_edit_distance: Optional[int] = None,
        query_data_category: Optional[str] = None,
    ) -> Dict[str, Any]:
        artifacts = self._loader.load_all(experiment_ids or None)
        inventory = self._validator.validate_all(artifacts)
        scaling = self._scaling.analyze(
            inventory.valid_experiments,
            dataset_id=dataset_id,
            distance_metric=distance_metric,
            max_edit_distance=max_edit_distance,
            query_data_category=query_data_category,
        )
        return {
            "excluded_experiments": [ex.to_dict() for ex in inventory.excluded_experiments],
            "scaling": scaling,
        }

    def run_ablation_only(
        self,
        *,
        experiment_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        artifacts = self._loader.load_all(experiment_ids or None)
        inventory = self._validator.validate_all(artifacts)
        ablation = self._ablation.analyze(inventory.valid_experiments)
        return {
            "excluded_experiments": [ex.to_dict() for ex in inventory.excluded_experiments],
            "ablation": ablation,
        }

    def list_saved_analyses(self) -> List[Dict[str, Any]]:
        root = self._settings.results_path / "processed" / "analysis"
        if not root.is_dir():
            return []
        items: List[Dict[str, Any]] = []
        for sub in sorted(root.iterdir()):
            if not sub.is_dir():
                continue
            rep_path = sub / "report.json"
            if not rep_path.is_file():
                continue
            try:
                data = json.loads(rep_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "analysis_id" in data:
                    items.append(
                        {
                            "analysis_id": data.get("analysis_id"),
                            "generated_at_utc": data.get("generated_at_utc"),
                            "valid_experiments_count": data.get("valid_experiments_count", 0),
                            "excluded_experiments_count": data.get("excluded_experiments_count", 0),
                            "config": data.get("config"),
                        }
                    )
            except Exception:
                continue
        items.sort(key=lambda x: str(x.get("generated_at_utc", "")), reverse=True)
        return items

    def load_saved_analysis(self, analysis_id: str) -> Dict[str, Any]:
        clean_id = validate_analysis_id(analysis_id)
        base = self._settings.results_path / "processed" / "analysis"
        target = confine_path(base, base / clean_id / "report.json")
        if not target.is_file():
            raise FileNotFoundError(f"Saved statistical analysis '{clean_id}' not found.")
        return json.loads(target.read_text(encoding="utf-8"))

    def resolve_download_artifact(
        self,
        analysis_id: str,
        artifact_key: str,
    ) -> Tuple[Path, str]:
        clean_id = validate_analysis_id(analysis_id)
        analysis_base = self._settings.results_path / "processed" / "analysis"
        figures_base = self._settings.results_path / "figures"

        allowed_tables = {
            "report_json": (analysis_base, analysis_base / clean_id / "report.json", f"{clean_id}_report.json"),
            "performance_summary_csv": (analysis_base, analysis_base / clean_id / "performance_summary.csv", f"{clean_id}_performance_summary.csv"),
            "performance_summary_json": (analysis_base, analysis_base / clean_id / "performance_summary.json", f"{clean_id}_performance_summary.json"),
            "accuracy_summary_csv": (analysis_base, analysis_base / clean_id / "accuracy_summary.csv", f"{clean_id}_accuracy_summary.csv"),
            "accuracy_summary_json": (analysis_base, analysis_base / clean_id / "accuracy_summary.json", f"{clean_id}_accuracy_summary.json"),
            "statistical_tests_csv": (analysis_base, analysis_base / clean_id / "statistical_tests.csv", f"{clean_id}_statistical_tests.csv"),
            "statistical_tests_json": (analysis_base, analysis_base / clean_id / "statistical_tests.json", f"{clean_id}_statistical_tests.json"),
            "scaling_summary_csv": (analysis_base, analysis_base / clean_id / "scaling_summary.csv", f"{clean_id}_scaling_summary.csv"),
            "scaling_summary_json": (analysis_base, analysis_base / clean_id / "scaling_summary.json", f"{clean_id}_scaling_summary.json"),
            "ablation_summary_csv": (analysis_base, analysis_base / clean_id / "ablation_summary.csv", f"{clean_id}_ablation_summary.csv"),
            "ablation_summary_json": (analysis_base, analysis_base / clean_id / "ablation_summary.json", f"{clean_id}_ablation_summary.json"),
        }

        if artifact_key in allowed_tables:
            base, target, name = allowed_tables[artifact_key]
            confined = confine_path(base, target)
            if not confined.is_file():
                raise FileNotFoundError(f"Artifact '{artifact_key}' not found for '{clean_id}'.")
            return confined, name

        if artifact_key.startswith("figure:") and (
            artifact_key.endswith(".png") or artifact_key.endswith(".pdf")
        ):
            fig_filename = artifact_key[len("figure:") :]
            if "/" in fig_filename or "\\" in fig_filename or ".." in fig_filename:
                raise AnalysisValidationError("Invalid figure filename.", code="INVALID_ARTIFACT_NAME")
            target = confine_path(figures_base, figures_base / clean_id / fig_filename)
            if not target.is_file():
                raise FileNotFoundError(f"Figure '{fig_filename}' not found for '{clean_id}'.")
            return target, f"{clean_id}_{fig_filename}"

        raise ValueError(
            f"Unknown analysis artifact '{artifact_key}'."
        )
