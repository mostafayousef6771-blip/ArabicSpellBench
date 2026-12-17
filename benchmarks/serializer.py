from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

from backend.app.services.dataset_pipeline.ingestion import confine_path
from benchmarks.config import validate_experiment_id


class BenchmarkResultSerializer:
    """Persists reproducible benchmark configs and raw/processed JSON + CSV outputs safely."""

    def __init__(self, settings: Any) -> None:
        self._settings = settings
        self.ensure_directories()

    def ensure_directories(self) -> None:
        (self._settings.experiments_path / "configs").mkdir(parents=True, exist_ok=True)
        (self._settings.results_path / "raw").mkdir(parents=True, exist_ok=True)
        (self._settings.results_path / "processed").mkdir(parents=True, exist_ok=True)

    def save_bundle(
        self,
        *,
        experiment_id: str,
        config_dict: Dict[str, Any],
        raw_payload: Dict[str, Any],
        processed_summary: Dict[str, Any],
    ) -> Dict[str, str]:
        clean_id = validate_experiment_id(experiment_id)
        self.ensure_directories()

        configs_dir = self._settings.experiments_path / "configs"
        raw_dir = self._settings.results_path / "raw"
        processed_dir = self._settings.results_path / "processed"

        config_path = confine_path(configs_dir, configs_dir / f"{clean_id}.json")
        raw_path = confine_path(raw_dir, raw_dir / f"{clean_id}.json")
        summary_path = confine_path(processed_dir, processed_dir / f"{clean_id}_summary.json")
        comparison_csv_path = confine_path(
            processed_dir, processed_dir / f"{clean_id}_comparison.csv"
        )
        trials_csv_path = confine_path(processed_dir, processed_dir / f"{clean_id}_trials.csv")

        config_path.write_text(
            json.dumps(config_dict, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        raw_path.write_text(
            json.dumps(raw_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        summary_path.write_text(
            json.dumps(processed_summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        self._write_comparison_csv(comparison_csv_path, processed_summary)
        self._write_trials_csv(trials_csv_path, raw_payload)

        return {
            "config_relative_path": f"experiments/configs/{clean_id}.json",
            "raw_relative_path": f"results/raw/{clean_id}.json",
            "summary_relative_path": f"results/processed/{clean_id}_summary.json",
            "comparison_csv_relative_path": f"results/processed/{clean_id}_comparison.csv",
            "trials_csv_relative_path": f"results/processed/{clean_id}_trials.csv",
        }

    def _write_comparison_csv(self, path: Path, summary: Dict[str, Any]) -> None:
        fieldnames = [
            "experiment_id",
            "algorithm",
            "metric",
            "is_ablation_isolated",
            "comparable_to_primary",
            "dataset_id",
            "dictionary_size",
            "query_count",
            "max_edit_distance",
            "top_k",
            "prefix_length",
            "warmup_runs",
            "measured_trials",
            "index_build_ms",
            "mean_query_ms",
            "median_query_ms",
            "iqr_query_ms",
            "p95_query_ms",
            "p99_query_ms",
            "min_query_ms",
            "max_query_ms",
            "throughput_qps",
            "index_heap_bytes",
            "peak_rss_bytes",
            "top_1_accuracy",
            "top_k_accuracy",
            "mrr",
            "recall_at_max_edit_distance",
        ]
        rows: List[Dict[str, Any]] = []
        for alg_row in summary.get("algorithm_results") or []:
            rows.append(self._flatten_alg_row(summary, alg_row, isolated=False, comparable=True))
        ablation = summary.get("bk_tree_damerau_ablation")
        if isinstance(ablation, dict):
            rows.append(self._flatten_alg_row(summary, ablation, isolated=True, comparable=False))

        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for r in rows:
                writer.writerow(r)

    def _flatten_alg_row(
        self,
        summary: Dict[str, Any],
        alg_row: Dict[str, Any],
        *,
        isolated: bool,
        comparable: bool,
    ) -> Dict[str, Any]:
        lat = alg_row.get("latency_ms") or {}
        mem = alg_row.get("memory") or {}
        acc = alg_row.get("accuracy") or {}
        return {
            "experiment_id": summary.get("experiment_id"),
            "algorithm": alg_row.get("algorithm"),
            "metric": alg_row.get("metric"),
            "is_ablation_isolated": isolated,
            "comparable_to_primary": comparable,
            "dataset_id": summary.get("dataset_id"),
            "dictionary_size": summary.get("selected_dictionary_count"),
            "query_count": summary.get("query_count"),
            "max_edit_distance": summary.get("max_edit_distance"),
            "top_k": summary.get("top_k"),
            "prefix_length": alg_row.get("prefix_length"),
            "warmup_runs": summary.get("warmup_runs"),
            "measured_trials": summary.get("measured_trials"),
            "index_build_ms": lat.get("index_build_ms"),
            "mean_query_ms": lat.get("mean_query_ms"),
            "median_query_ms": lat.get("median_query_ms"),
            "iqr_query_ms": lat.get("iqr_query_ms"),
            "p95_query_ms": lat.get("p95_query_ms"),
            "p99_query_ms": lat.get("p99_query_ms"),
            "min_query_ms": lat.get("min_query_ms"),
            "max_query_ms": lat.get("max_query_ms"),
            "throughput_qps": lat.get("throughput_qps"),
            "index_heap_bytes": mem.get("index_heap_bytes"),
            "peak_rss_bytes": mem.get("peak_rss_bytes"),
            "top_1_accuracy": acc.get("top_1_accuracy"),
            "top_k_accuracy": acc.get("top_k_accuracy"),
            "mrr": acc.get("mrr"),
            "recall_at_max_edit_distance": acc.get("recall_at_max_edit_distance"),
        }

    def _write_trials_csv(self, path: Path, raw_payload: Dict[str, Any]) -> None:
        fieldnames = [
            "experiment_id",
            "algorithm",
            "metric",
            "is_ablation_isolated",
            "trial_index",
            "total_batch_ms",
            "min_query_ms",
            "median_query_ms",
            "mean_query_ms",
            "p95_query_ms",
            "p99_query_ms",
            "max_query_ms",
            "throughput_qps",
            "states_visited",
            "transitions_evaluated",
            "branches_pruned",
        ]
        exp_id = raw_payload.get("experiment_id")
        all_entries: List[tuple[Dict[str, Any], bool]] = [
            (item, False) for item in (raw_payload.get("algorithm_runs") or [])
        ]
        ablation = raw_payload.get("bk_tree_damerau_ablation")
        if isinstance(ablation, dict):
            all_entries.append((ablation, True))

        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for entry, isolated in all_entries:
                alg = entry.get("algorithm")
                metric = entry.get("metric")
                for tm in (entry.get("timing") or {}).get("trials") or []:
                    writer.writerow(
                        {
                            "experiment_id": exp_id,
                            "algorithm": alg,
                            "metric": metric,
                            "is_ablation_isolated": isolated,
                            "trial_index": tm.get("trial_index"),
                            "total_batch_ms": tm.get("total_batch_ms"),
                            "min_query_ms": tm.get("min_query_ms"),
                            "median_query_ms": tm.get("median_query_ms"),
                            "mean_query_ms": tm.get("mean_query_ms"),
                            "p95_query_ms": tm.get("p95_query_ms"),
                            "p99_query_ms": tm.get("p99_query_ms"),
                            "max_query_ms": tm.get("max_query_ms"),
                            "throughput_qps": tm.get("throughput_qps"),
                            "states_visited": tm.get("states_visited"),
                            "transitions_evaluated": tm.get("transitions_evaluated"),
                            "branches_pruned": tm.get("branches_pruned"),
                        }
                    )

    def list_summaries(self) -> List[Dict[str, Any]]:
        processed_dir = self._settings.results_path / "processed"
        if not processed_dir.is_dir():
            return []
        summaries: List[Dict[str, Any]] = []
        for path in sorted(processed_dir.glob("*_summary.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "experiment_id" in data:
                    summaries.append(data)
            except Exception:
                continue
        summaries.sort(key=lambda item: str(item.get("created_at_utc", "")), reverse=True)
        return summaries

    def load_summary(self, experiment_id: str) -> Dict[str, Any]:
        clean_id = validate_experiment_id(experiment_id)
        processed_dir = self._settings.results_path / "processed"
        path = confine_path(processed_dir, processed_dir / f"{clean_id}_summary.json")
        if not path.is_file():
            raise FileNotFoundError(f"Benchmark summary not found for '{clean_id}'.")
        return json.loads(path.read_text(encoding="utf-8"))

    def load_raw(self, experiment_id: str) -> Dict[str, Any]:
        clean_id = validate_experiment_id(experiment_id)
        raw_dir = self._settings.results_path / "raw"
        path = confine_path(raw_dir, raw_dir / f"{clean_id}.json")
        if not path.is_file():
            raise FileNotFoundError(f"Raw benchmark report not found for '{clean_id}'.")
        return json.loads(path.read_text(encoding="utf-8"))

    def resolve_download_artifact(self, experiment_id: str, fmt: str) -> tuple[Path, str]:
        clean_id = validate_experiment_id(experiment_id)
        processed_dir = self._settings.results_path / "processed"
        raw_dir = self._settings.results_path / "raw"
        configs_dir = self._settings.experiments_path / "configs"

        mapping = {
            "raw_json": (raw_dir, raw_dir / f"{clean_id}.json", f"{clean_id}_raw.json"),
            "json": (processed_dir, processed_dir / f"{clean_id}_summary.json", f"{clean_id}_summary.json"),
            "summary_json": (processed_dir, processed_dir / f"{clean_id}_summary.json", f"{clean_id}_summary.json"),
            "csv": (processed_dir, processed_dir / f"{clean_id}_comparison.csv", f"{clean_id}_comparison.csv"),
            "comparison_csv": (processed_dir, processed_dir / f"{clean_id}_comparison.csv", f"{clean_id}_comparison.csv"),
            "trials_csv": (processed_dir, processed_dir / f"{clean_id}_trials.csv", f"{clean_id}_trials.csv"),
            "config_json": (configs_dir, configs_dir / f"{clean_id}.json", f"{clean_id}_config.json"),
        }
        if fmt not in mapping:
            raise ValueError(
                f"Unknown export format '{fmt}'. Choose from: {', '.join(sorted(mapping.keys()))}."
            )
        base_dir, target, filename = mapping[fmt]
        confined = confine_path(base_dir, target)
        if not confined.is_file():
            raise FileNotFoundError(f"Artifact '{fmt}' missing for '{clean_id}'.")
        return confined, filename
