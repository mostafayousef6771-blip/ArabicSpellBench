from __future__ import annotations

import os
import platform
import sys
from datetime import datetime, timezone
from typing import Any, Dict

from benchmarks.config import BenchmarkExperimentConfig
from benchmarks.dataset_loader import PreparedBenchmarkInputs


class ExperimentMetadataCollector:
    """Captures hardware, OS, Python/C++ toolchain, dataset provenance, and protocol settings."""

    def collect(
        self,
        *,
        config: BenchmarkExperimentConfig,
        inputs: PreparedBenchmarkInputs,
        cpp_health: Dict[str, Any],
    ) -> Dict[str, Any]:
        health_payload = cpp_health.get("health") if isinstance(cpp_health, dict) else {}
        if not isinstance(health_payload, dict):
            health_payload = {}

        return {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "experiment_id": config.experiment_id,
            "title": config.title,
            "description": config.description,
            "environment": {
                "os": platform.system(),
                "os_release": platform.release(),
                "machine": platform.machine(),
                "processor": platform.processor() or platform.machine(),
                "cpu_logical_cores": os.cpu_count(),
                "python_version": sys.version.split()[0],
            },
            "cpp_engine": {
                "engine": health_payload.get("engine", "arabic_spell_bench_cli"),
                "version": health_payload.get("version"),
                "phase": health_payload.get("phase"),
                "cpp_standard": health_payload.get("cpp_standard"),
                "compiler": health_payload.get("compiler"),
                "optimization_flags": health_payload.get("optimization_flags"),
            },
            "dataset_provenance": {
                "dataset_id": inputs.dataset_id,
                "dataset_name": inputs.dataset_name,
                "processed_sha256": inputs.dataset_sha256,
                "total_available_entries": inputs.total_available_entries,
                "selected_dictionary_count": inputs.selected_dictionary_count,
                "size_preset": config.size_preset.value,
                "dictionary_size_cap": config.resolved_dictionary_cap(),
            },
            "query_provenance": {
                "query_source": inputs.query_source_resolved,
                "query_data_category": inputs.query_data_category,
                "query_count": len(inputs.queries),
                "has_ground_truth": inputs.has_ground_truth,
                "random_seed": config.random_seed,
            },
            "protocol": {
                "distance_metric": config.distance_metric,
                "max_edit_distance": config.max_edit_distance,
                "top_k": config.top_k,
                "symspell_prefix_length": config.symspell_prefix_length,
                "warmup_runs": config.warmup_runs,
                "measured_trials": config.measured_trials,
                "normalize_query": config.normalize_query,
                "normalization_profile": config.normalization_profile.to_dict(),
                "run_bk_tree_damerau_ablation": config.run_bk_tree_damerau_ablation,
            },
        }
