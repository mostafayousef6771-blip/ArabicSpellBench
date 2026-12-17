from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.app.services.dataset_pipeline.ingestion import confine_path, validate_dataset_id
from benchmarks.config import validate_experiment_id
from statistical_analysis.config import AnalysisValidationError, AnalysisWorkspaceConfig


@dataclass
class LoadedExperimentArtifact:
    experiment_id: str
    raw_path: Optional[Path]
    summary_path: Optional[Path]
    config_path: Optional[Path]
    raw_payload: Optional[Dict[str, Any]]
    summary_payload: Optional[Dict[str, Any]]
    config_payload: Optional[Dict[str, Any]]
    load_errors: List[str]


class ExperimentDataLoader:
    """Loads real Phase 08 benchmark outputs and linked query ground truth safely."""

    def __init__(self, settings: Optional[Any] = None) -> None:
        self._settings = settings if settings is not None else AnalysisWorkspaceConfig()

    def discover_experiment_ids(self) -> List[str]:
        raw_dir = self._settings.results_path / "raw"
        processed_dir = self._settings.results_path / "processed"
        found: set[str] = set()

        if raw_dir.is_dir():
            for path in sorted(raw_dir.glob("*.json")):
                if path.name.startswith("."):
                    continue
                found.add(path.stem)

        if processed_dir.is_dir():
            for path in sorted(processed_dir.glob("*_summary.json")):
                if path.name.endswith("_summary.json"):
                    found.add(path.name[: -len("_summary.json")])

        return sorted(found)

    def _safe_load_json(self, path: Path, label: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        if not path.is_file():
            return None, f"{label} artifact missing: {path.name}"
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                return None, f"{label} artifact is not a JSON object: {path.name}"
            return payload, None
        except Exception as exc:
            return None, f"{label} artifact JSON parse error ({path.name}): {exc}"

    def load_experiment(self, experiment_id: str) -> LoadedExperimentArtifact:
        try:
            clean_id = validate_experiment_id(experiment_id)
        except Exception as exc:
            raise AnalysisValidationError(
                f"Invalid experiment_id '{experiment_id}': {exc}",
                code="INVALID_EXPERIMENT_ID",
            ) from exc

        raw_dir = self._settings.results_path / "raw"
        processed_dir = self._settings.results_path / "processed"
        configs_dir = self._settings.experiments_path / "configs"

        raw_path = confine_path(raw_dir, raw_dir / f"{clean_id}.json")
        summary_path = confine_path(processed_dir, processed_dir / f"{clean_id}_summary.json")
        config_path = confine_path(configs_dir, configs_dir / f"{clean_id}.json")

        errors: List[str] = []
        raw_payload, raw_err = self._safe_load_json(raw_path, "raw")
        if raw_err:
            errors.append(raw_err)
        summary_payload, sum_err = self._safe_load_json(summary_path, "summary")
        if sum_err and summary_path.is_file():
            # Only record summary parse error if the file exists and is malformed;
            # raw_payload is sufficient on its own when summary file wasn't created.
            errors.append(sum_err)
        config_payload, cfg_err = self._safe_load_json(config_path, "config")
        if cfg_err and config_path.is_file():
            errors.append(cfg_err)

        return LoadedExperimentArtifact(
            experiment_id=clean_id,
            raw_path=raw_path if raw_path.is_file() else None,
            summary_path=summary_path if summary_path.is_file() else None,
            config_path=config_path if config_path.is_file() else None,
            raw_payload=raw_payload,
            summary_payload=summary_payload,
            config_payload=config_payload,
            load_errors=errors,
        )

    def load_all(self, experiment_ids: Optional[List[str]] = None) -> List[LoadedExperimentArtifact]:
        target_ids = list(experiment_ids) if experiment_ids else self.discover_experiment_ids()
        artifacts: List[LoadedExperimentArtifact] = []
        for exp_id in target_ids:
            artifacts.append(self.load_experiment(exp_id))
        # Sort newest first if timestamps are present
        def _sort_key(art: LoadedExperimentArtifact) -> str:
            payload = art.raw_payload or art.summary_payload or {}
            return str(payload.get("created_at_utc", ""))

        artifacts.sort(key=_sort_key, reverse=True)
        return artifacts

    def load_ground_truth_for_experiment(
        self,
        raw_payload: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Reconstruct deterministic per-query ground-truth metadata when stored in dataset files.

        Matches Phase 08's BenchmarkDatasetLoader deterministic selection order without
        ever fabricating missing labels. Returns an empty list if ground truth is unavailable.
        """
        embedded = raw_payload.get("query_ground_truth")
        if isinstance(embedded, list) and embedded:
            return [dict(item) for item in embedded if isinstance(item, dict)]

        metadata = raw_payload.get("metadata") or {}
        ds_prov = metadata.get("dataset_provenance") or {}
        q_prov = metadata.get("query_provenance") or {}
        config = raw_payload.get("config") or {}

        dataset_id = str(ds_prov.get("dataset_id") or config.get("dataset_id") or "").strip()
        if not dataset_id:
            return []
        try:
            clean_dataset_id = validate_dataset_id(dataset_id)
        except Exception:
            return []

        query_source = str(q_prov.get("query_source") or config.get("query_source") or "")
        query_category = str(q_prov.get("query_data_category") or "")
        random_seed = int(config.get("random_seed", 42))
        query_limit = int(q_prov.get("query_count") or config.get("query_limit") or 250)
        selected_dict_count = ds_prov.get("selected_dictionary_count")

        # Load dictionary entries to reconstruct exact subset when cap was used
        processed_path = confine_path(
            self._settings.dataset_processed_path,
            self._settings.dataset_processed_path / f"{clean_dataset_id}.jsonl",
        )
        selected_words: set[str] = set()
        selected_entries: List[Dict[str, Any]] = []
        if processed_path.is_file():
            all_entries: List[Dict[str, Any]] = []
            with processed_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    s = line.strip()
                    if s:
                        all_entries.append(json.loads(s))
            if (
                isinstance(selected_dict_count, int)
                and 0 < selected_dict_count < len(all_entries)
            ):
                rng = random.Random(random_seed)
                indices = list(range(len(all_entries)))
                rng.shuffle(indices)
                selected_entries = [all_entries[i] for i in sorted(indices[:selected_dict_count])]
            else:
                selected_entries = all_entries
            selected_words = {str(item["word"]) for item in selected_entries if "word" in item}

        if query_source == "synthetic_errors" or query_category == "synthetic_evaluation_data":
            synth_path = confine_path(
                self._settings.dataset_synthetic_errors_path,
                self._settings.dataset_synthetic_errors_path / f"{clean_dataset_id}_errors.jsonl",
            )
            if not synth_path.is_file():
                return []
            raw_rows: List[Dict[str, Any]] = []
            with synth_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    s = line.strip()
                    if s:
                        raw_rows.append(json.loads(s))
            if selected_words:
                in_subset = [
                    r
                    for r in raw_rows
                    if str(r.get("correct_word", "")) in selected_words
                    and str(r.get("incorrect_word", "")).strip()
                ]
                pool = in_subset if in_subset else [
                    r for r in raw_rows if str(r.get("incorrect_word", "")).strip()
                ]
            else:
                pool = [r for r in raw_rows if str(r.get("incorrect_word", "")).strip()]

            query_rng = random.Random(random_seed + 1)
            shuffled = list(pool)
            query_rng.shuffle(shuffled)
            return shuffled[:query_limit]

        if query_source == "corpus_sample" or query_category == "corpus_self_lookup_queries":
            if not selected_entries:
                return []
            query_rng = random.Random(random_seed + 1)
            shuffled = list(selected_entries)
            query_rng.shuffle(shuffled)
            out: List[Dict[str, Any]] = []
            for row in shuffled[:query_limit]:
                w = str(row.get("word", "")).strip()
                if w:
                    out.append(
                        {
                            "incorrect_word": w,
                            "correct_word": w,
                            "edit_count": 0,
                            "operations_applied": [],
                            "data_category": "corpus_self_lookup_queries",
                        }
                    )
            return out

        return []
