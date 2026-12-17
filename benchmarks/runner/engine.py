from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from benchmarks.adapter import CppEngineAlgorithmAdapter
from benchmarks.config import (
    BenchmarkEngineNotBuiltError,
    BenchmarkExperimentConfig,
    BenchmarkWorkspaceConfig,
    validate_benchmark_config,
)
from benchmarks.dataset_loader import BenchmarkDatasetLoader, PreparedBenchmarkInputs
from benchmarks.evaluator import CorrectnessEvaluator
from benchmarks.memory import MemoryCollector
from benchmarks.metadata import ExperimentMetadataCollector
from benchmarks.serializer import BenchmarkResultSerializer
from benchmarks.timing import TimingCollector
from benchmarks.warmup import WarmupManager


class BenchmarkRunner:
    """Orchestrates reproducible end-to-end C++17 benchmarks across all algorithms."""

    def __init__(self, settings: Optional[Any] = None) -> None:
        self._settings = settings if settings is not None else BenchmarkWorkspaceConfig()
        self._loader = BenchmarkDatasetLoader(self._settings)
        self._adapter = CppEngineAlgorithmAdapter(self._settings)
        self._warmup = WarmupManager()
        self._timing = TimingCollector()
        self._memory = MemoryCollector()
        self._evaluator = CorrectnessEvaluator()
        self._metadata = ExperimentMetadataCollector()
        self._serializer = BenchmarkResultSerializer(self._settings)

    def _run_single_algorithm(
        self,
        *,
        algorithm: str,
        metric: str,
        config: BenchmarkExperimentConfig,
        inputs: PreparedBenchmarkInputs,
        queries_file: Path,
        isolated_ablation: bool = False,
    ) -> tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]]]:
        raw_cpp = self._adapter.run_benchmark(
            algorithm=algorithm,
            dictionary_path=inputs.dictionary_source_path,
            queries_file=queries_file,
            max_edit_distance=config.max_edit_distance,
            distance_metric=metric,
            top_k=config.top_k,
            warmup_runs=config.warmup_runs,
            measured_trials=config.measured_trials,
            normalize_query=config.normalize_query,
            normalization=config.normalization_profile,
            symspell_prefix_length=config.symspell_prefix_length,
            include_predictions=True,
            timeout_seconds=config.timeout_seconds,
        )

        timing_summary = self._timing.collect(raw_cpp)
        memory_summary = self._memory.collect(raw_cpp)
        predictions = list(raw_cpp.get("predictions") or [])
        correctness_summary = self._evaluator.evaluate(
            queries=inputs.queries,
            predictions=predictions,
            normalization=config.normalization_profile,
            max_edit_distance=config.max_edit_distance,
        )

        prefix_len: Optional[int] = (
            config.symspell_prefix_length if algorithm == "symspell" else None
        )

        raw_alg_entry = {
            "algorithm": algorithm,
            "metric": metric,
            "is_ablation_isolated": isolated_ablation,
            "comparable_to_primary": not isolated_ablation,
            "prefix_length": prefix_len,
            "timing": timing_summary.to_dict(),
            "memory": memory_summary.to_dict(),
            "correctness": correctness_summary.to_dict(),
            "index_statistics": raw_cpp.get("index_statistics") or {},
            "predictions": predictions,
        }

        processed_alg_entry = {
            "algorithm": algorithm,
            "metric": metric,
            "is_ablation_isolated": isolated_ablation,
            "comparable_to_primary": not isolated_ablation,
            "prefix_length": prefix_len,
            "latency_ms": {
                "index_build_ms": timing_summary.index_build_ms,
                "min_query_ms": timing_summary.min_query_ms,
                "p25_query_ms": timing_summary.p25_query_ms,
                "median_query_ms": timing_summary.median_query_ms,
                "mean_query_ms": timing_summary.mean_query_ms,
                "p75_query_ms": timing_summary.p75_query_ms,
                "iqr_query_ms": timing_summary.iqr_query_ms,
                "p95_query_ms": timing_summary.p95_query_ms,
                "p99_query_ms": timing_summary.p99_query_ms,
                "max_query_ms": timing_summary.max_query_ms,
                "std_query_ms": timing_summary.std_query_ms,
                "mean_batch_ms": timing_summary.mean_batch_ms,
                "throughput_qps": timing_summary.throughput_qps,
            },
            "memory": memory_summary.to_dict(),
            "accuracy": correctness_summary.to_dict(),
            "trials": timing_summary.trials,
        }

        return raw_alg_entry, processed_alg_entry, predictions

    def run_experiment(self, config: BenchmarkExperimentConfig) -> Dict[str, Any]:
        fairness = validate_benchmark_config(config)
        cpp_health = self._adapter.probe_version_and_health()
        if not cpp_health.get("available"):
            raise BenchmarkEngineNotBuiltError(self._settings.cpp_engine_binary)

        with tempfile.TemporaryDirectory(prefix=f"asb_bench_{config.experiment_id}_") as tmp:
            staging_dir = Path(tmp)
            inputs = self._loader.load_and_prepare(config, staging_dir=staging_dir)
            queries_file = staging_dir / "queries.jsonl"
            warmup_plan = self._warmup.create_plan(
                warmup_runs=config.warmup_runs,
                query_count=len(inputs.queries),
            )
            metadata = self._metadata.collect(
                config=config,
                inputs=inputs,
                cpp_health=cpp_health,
            )

            raw_runs: List[Dict[str, Any]] = []
            processed_runs: List[Dict[str, Any]] = []
            predictions_by_alg: Dict[str, List[Dict[str, Any]]] = {}

            for alg in fairness.primary_algorithms:
                raw_entry, proc_entry, preds = self._run_single_algorithm(
                    algorithm=alg,
                    metric=fairness.primary_metric,
                    config=config,
                    inputs=inputs,
                    queries_file=queries_file,
                    isolated_ablation=(not fairness.is_fair_primary_comparison),
                )
                raw_runs.append(raw_entry)
                processed_runs.append(proc_entry)
                if fairness.is_fair_primary_comparison:
                    predictions_by_alg[alg] = preds

            parity_report = self._evaluator.check_cross_algorithm_parity(predictions_by_alg)

            raw_ablation: Optional[Dict[str, Any]] = None
            proc_ablation: Optional[Dict[str, Any]] = None
            if fairness.separate_damerau_ablation:
                raw_ablation, proc_ablation, _ = self._run_single_algorithm(
                    algorithm="bk_tree",
                    metric="damerau_levenshtein",
                    config=config,
                    inputs=inputs,
                    queries_file=queries_file,
                    isolated_ablation=True,
                )

        fairness_dict = {
            "is_fair_primary_comparison": fairness.is_fair_primary_comparison,
            "primary_metric": fairness.primary_metric,
            "primary_algorithms": fairness.primary_algorithms,
            "separate_damerau_ablation": fairness.separate_damerau_ablation,
            "warnings": fairness.warnings,
            "notes": fairness.notes,
        }

        raw_payload: Dict[str, Any] = {
            "experiment_id": config.experiment_id,
            "title": config.title,
            "status": "completed",
            "created_at_utc": metadata["timestamp_utc"],
            "config": config.to_dict(),
            "metadata": metadata,
            "warmup_plan": warmup_plan.to_dict(),
            "fairness": fairness_dict,
            "cross_algorithm_parity": parity_report.to_dict() if parity_report else None,
            "algorithm_runs": raw_runs,
            "bk_tree_damerau_ablation": raw_ablation,
        }

        processed_summary: Dict[str, Any] = {
            "experiment_id": config.experiment_id,
            "title": config.title,
            "description": config.description,
            "status": "completed",
            "created_at_utc": metadata["timestamp_utc"],
            "dataset_id": inputs.dataset_id,
            "dataset_name": inputs.dataset_name,
            "total_available_entries": inputs.total_available_entries,
            "selected_dictionary_count": inputs.selected_dictionary_count,
            "size_preset": config.size_preset.value,
            "query_source": inputs.query_source_resolved,
            "query_data_category": inputs.query_data_category,
            "query_count": len(inputs.queries),
            "has_ground_truth": inputs.has_ground_truth,
            "distance_metric": fairness.primary_metric,
            "max_edit_distance": config.max_edit_distance,
            "top_k": config.top_k,
            "symspell_prefix_length": config.symspell_prefix_length
            if "symspell" in fairness.primary_algorithms
            else None,
            "warmup_runs": config.warmup_runs,
            "measured_trials": config.measured_trials,
            "random_seed": config.random_seed,
            "normalization_profile": config.normalization_profile.to_dict(),
            "fairness": fairness_dict,
            "cross_algorithm_parity": parity_report.to_dict() if parity_report else None,
            "metadata": metadata,
            "algorithm_results": processed_runs,
            "bk_tree_damerau_ablation": proc_ablation,
        }

        artifacts = self._serializer.save_bundle(
            experiment_id=config.experiment_id,
            config_dict=config.to_dict(),
            raw_payload=raw_payload,
            processed_summary=processed_summary,
        )
        processed_summary["artifacts"] = artifacts
        # Re-save summary JSON with final artifact paths attached
        self._serializer.save_bundle(
            experiment_id=config.experiment_id,
            config_dict=config.to_dict(),
            raw_payload={**raw_payload, "artifacts": artifacts},
            processed_summary=processed_summary,
        )
        return processed_summary
