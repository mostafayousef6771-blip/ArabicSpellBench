from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from statistical_analysis.config import SUPPORTED_ALGORITHMS, is_finite_number
from statistical_analysis.loader import LoadedExperimentArtifact


@dataclass
class ValidatedExperiment:
    experiment_id: str
    title: str
    created_at_utc: str
    status: str
    dataset_id: str
    dataset_name: str
    selected_dictionary_count: int
    total_available_entries: int
    size_preset: str
    query_source: str
    query_data_category: str
    query_count: int
    has_ground_truth: bool
    distance_metric: str
    max_edit_distance: int
    top_k: int
    symspell_prefix_length: Optional[int]
    warmup_runs: int
    measured_trials: int
    random_seed: int
    normalize_query: bool
    normalization_profile: Dict[str, Any]
    is_fair_primary_comparison: bool
    primary_runs: Dict[str, Dict[str, Any]]
    isolated_runs: List[Dict[str, Any]]
    cpp_compiler: Optional[str] = None
    cpp_optimization_flags: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def metadata_summary(self) -> Dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "title": self.title,
            "created_at_utc": self.created_at_utc,
            "status": self.status,
            "dataset_id": self.dataset_id,
            "dataset_name": self.dataset_name,
            "selected_dictionary_count": self.selected_dictionary_count,
            "total_available_entries": self.total_available_entries,
            "size_preset": self.size_preset,
            "query_source": self.query_source,
            "query_data_category": self.query_data_category,
            "query_count": self.query_count,
            "has_ground_truth": self.has_ground_truth,
            "distance_metric": self.distance_metric,
            "max_edit_distance": self.max_edit_distance,
            "top_k": self.top_k,
            "symspell_prefix_length": self.symspell_prefix_length,
            "warmup_runs": self.warmup_runs,
            "measured_trials": self.measured_trials,
            "random_seed": self.random_seed,
            "normalize_query": self.normalize_query,
            "normalization_profile": self.normalization_profile,
            "is_fair_primary_comparison": self.is_fair_primary_comparison,
            "algorithms": sorted(self.primary_runs.keys()),
            "has_isolated_ablation": len(self.isolated_runs) > 0,
            "cpp_compiler": self.cpp_compiler,
            "cpp_optimization_flags": self.cpp_optimization_flags,
            "warnings": list(self.warnings),
        }


@dataclass
class ExcludedExperiment:
    experiment_id: str
    status: str
    query_data_category: Optional[str]
    reasons: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "status": self.status,
            "query_data_category": self.query_data_category,
            "reasons": list(self.reasons),
        }


@dataclass
class ValidationInventory:
    valid_experiments: List[ValidatedExperiment]
    excluded_experiments: List[ExcludedExperiment]

    def category_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for exp in self.valid_experiments:
            counts[exp.query_data_category] = counts.get(exp.query_data_category, 0) + 1
        return counts


class ExperimentValidator:
    """Validates Phase 08 benchmark artifacts and explicitly preserves excluded records."""

    def validate_artifact(
        self,
        artifact: LoadedExperimentArtifact,
    ) -> Tuple[Optional[ValidatedExperiment], Optional[ExcludedExperiment]]:
        reasons: List[str] = list(artifact.load_errors)
        raw = artifact.raw_payload

        if raw is None:
            if not reasons:
                reasons.append("Raw benchmark payload missing.")
            summary = artifact.summary_payload or {}
            q_cat = summary.get("query_data_category")
            return None, ExcludedExperiment(
                experiment_id=artifact.experiment_id,
                status=str(summary.get("status", "missing_raw")),
                query_data_category=str(q_cat) if q_cat else None,
                reasons=reasons,
            )

        status = str(raw.get("status", "unknown"))
        meta = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
        q_prov = meta.get("query_provenance") if isinstance(meta.get("query_provenance"), dict) else {}
        ds_prov = meta.get("dataset_provenance") if isinstance(meta.get("dataset_provenance"), dict) else {}
        config = raw.get("config") if isinstance(raw.get("config"), dict) else {}
        fairness = raw.get("fairness") if isinstance(raw.get("fairness"), dict) else {}

        q_cat = str(q_prov.get("query_data_category") or "unknown")

        if status != "completed":
            reasons.append(f"Experiment status is '{status}' (must be 'completed').")

        dataset_id = str(ds_prov.get("dataset_id") or config.get("dataset_id") or "").strip()
        if not dataset_id:
            reasons.append("Missing dataset_id in metadata.dataset_provenance/config.")

        query_count_raw = q_prov.get("query_count")
        if not isinstance(query_count_raw, int) or query_count_raw <= 0:
            reasons.append("Missing or non-positive query_count in metadata.query_provenance.")
        query_count = int(query_count_raw) if isinstance(query_count_raw, int) else 0

        dict_count_raw = ds_prov.get("selected_dictionary_count")
        if not isinstance(dict_count_raw, int) or dict_count_raw <= 0:
            reasons.append("Missing or non-positive selected_dictionary_count.")
        dict_count = int(dict_count_raw) if isinstance(dict_count_raw, int) else 0

        alg_runs = raw.get("algorithm_runs")
        if not isinstance(alg_runs, list) or len(alg_runs) == 0:
            reasons.append("No algorithm_runs entries recorded.")
            alg_runs = []

        primary_runs: Dict[str, Dict[str, Any]] = {}
        isolated_runs: List[Dict[str, Any]] = []
        warnings: List[str] = list(fairness.get("warnings") or [])

        for idx, run in enumerate(alg_runs):
            if not isinstance(run, dict):
                reasons.append(f"algorithm_runs[{idx}] is not an object.")
                continue
            alg = str(run.get("algorithm", "")).strip()
            if alg not in SUPPORTED_ALGORITHMS:
                reasons.append(f"Unsupported algorithm '{alg}' in algorithm_runs[{idx}].")
                continue

            timing = run.get("timing")
            memory = run.get("memory")
            correctness = run.get("correctness")
            if not isinstance(timing, dict) or not isinstance(memory, dict) or not isinstance(correctness, dict):
                reasons.append(f"Missing timing/memory/correctness block for algorithm '{alg}'.")
                continue

            per_query = timing.get("per_query_mean_ms")
            trials = timing.get("trials")
            if not isinstance(per_query, list) or len(per_query) == 0:
                if not isinstance(trials, list) or len(trials) == 0:
                    reasons.append(f"Missing both per_query_mean_ms and trials for '{alg}'.")
                    continue
                warnings.append(
                    f"Algorithm '{alg}' lacks per_query_mean_ms vector; paired query-level inference unavailable."
                )
            else:
                if query_count > 0 and len(per_query) != query_count:
                    reasons.append(
                        f"Algorithm '{alg}' per_query_mean_ms length ({len(per_query)}) != query_count ({query_count})."
                    )
                if any((not is_finite_number(v)) or float(v) < 0.0 for v in per_query):
                    reasons.append(f"Algorithm '{alg}' contains non-finite or negative query latency.")

            if not is_finite_number(timing.get("index_build_ms")) or float(timing.get("index_build_ms", -1)) < 0.0:
                reasons.append(f"Algorithm '{alg}' has invalid index_build_ms.")

            if not is_finite_number(memory.get("index_heap_bytes")) or not is_finite_number(memory.get("peak_rss_bytes")):
                reasons.append(f"Algorithm '{alg}' has missing or non-numeric memory measurements.")

            comparable = bool(run.get("comparable_to_primary", True))
            isolated = bool(run.get("is_ablation_isolated", False))
            if isolated or not comparable:
                isolated_runs.append(run)
            else:
                if alg in primary_runs:
                    reasons.append(f"Duplicate primary algorithm run for '{alg}'.")
                else:
                    primary_runs[alg] = run

        damerau_ablation = raw.get("bk_tree_damerau_ablation")
        if isinstance(damerau_ablation, dict):
            isolated_runs.append(damerau_ablation)

        if not primary_runs and not isolated_runs:
            reasons.append("Experiment contains zero valid algorithm measurements.")

        if reasons:
            return None, ExcludedExperiment(
                experiment_id=str(raw.get("experiment_id") or artifact.experiment_id),
                status=status,
                query_data_category=q_cat,
                reasons=reasons,
            )

        norm_profile = (
            dict(config.get("normalization_profile"))
            if isinstance(config.get("normalization_profile"), dict)
            else {}
        )
        prefix_val = config.get("symspell_prefix_length")
        sym_prefix = int(prefix_val) if isinstance(prefix_val, int) else None

        cpp_meta = meta.get("cpp_engine") if isinstance(meta.get("cpp_engine"), dict) else {}
        cpp_compiler = cpp_meta.get("compiler")
        cpp_opt_flags = cpp_meta.get("optimization_flags")

        validated = ValidatedExperiment(
            experiment_id=str(raw.get("experiment_id") or artifact.experiment_id),
            title=str(raw.get("title") or artifact.experiment_id),
            created_at_utc=str(raw.get("created_at_utc") or ""),
            status=status,
            dataset_id=dataset_id,
            dataset_name=str(ds_prov.get("dataset_name") or dataset_id),
            selected_dictionary_count=dict_count,
            total_available_entries=int(ds_prov.get("total_available_entries") or dict_count),
            size_preset=str(config.get("size_preset") or "custom"),
            query_source=str(q_prov.get("query_source") or config.get("query_source") or "unknown"),
            query_data_category=q_cat,
            query_count=query_count,
            has_ground_truth=bool(q_prov.get("has_ground_truth", False)),
            distance_metric=str(fairness.get("primary_metric") or config.get("distance_metric") or "levenshtein"),
            max_edit_distance=int(config.get("max_edit_distance", 2)),
            top_k=int(config.get("top_k", 5)),
            symspell_prefix_length=sym_prefix,
            warmup_runs=int(config.get("warmup_runs", 0)),
            measured_trials=int(config.get("measured_trials", 1)),
            random_seed=int(config.get("random_seed", 42)),
            normalize_query=bool(config.get("normalize_query", True)),
            normalization_profile=norm_profile,
            is_fair_primary_comparison=bool(fairness.get("is_fair_primary_comparison", True)),
            primary_runs=primary_runs,
            isolated_runs=isolated_runs,
            cpp_compiler=str(cpp_compiler) if cpp_compiler is not None else None,
            cpp_optimization_flags=str(cpp_opt_flags) if cpp_opt_flags is not None else None,
            warnings=warnings,
            raw_payload=raw,
        )
        return validated, None

    def validate_all(self, artifacts: List[LoadedExperimentArtifact]) -> ValidationInventory:
        valid: List[ValidatedExperiment] = []
        excluded: List[ExcludedExperiment] = []
        for art in artifacts:
            v, ex = self.validate_artifact(art)
            if v is not None:
                valid.append(v)
            if ex is not None:
                excluded.append(ex)
        return ValidationInventory(valid_experiments=valid, excluded_experiments=excluded)

    @staticmethod
    def check_pairwise_compatibility(
        exp_a: ValidatedExperiment,
        alg_a: str,
        exp_b: ValidatedExperiment,
        alg_b: str,
    ) -> Tuple[bool, List[str]]:
        """Ensure paired tests only compare runs evaluated under identical conditions."""
        issues: List[str] = []
        if exp_a.experiment_id != exp_b.experiment_id:
            if exp_a.dataset_id != exp_b.dataset_id:
                issues.append(f"dataset_id mismatch ({exp_a.dataset_id} vs {exp_b.dataset_id})")
            if exp_a.selected_dictionary_count != exp_b.selected_dictionary_count:
                issues.append(
                    f"dictionary_size mismatch ({exp_a.selected_dictionary_count} vs {exp_b.selected_dictionary_count})"
                )
            if exp_a.query_source != exp_b.query_source:
                issues.append(f"query_source mismatch ({exp_a.query_source} vs {exp_b.query_source})")
            if exp_a.query_data_category != exp_b.query_data_category:
                issues.append(
                    f"query_data_category mismatch ({exp_a.query_data_category} vs {exp_b.query_data_category})"
                )
            if exp_a.random_seed != exp_b.random_seed:
                issues.append(f"random_seed mismatch ({exp_a.random_seed} vs {exp_b.random_seed})")
            if exp_a.max_edit_distance != exp_b.max_edit_distance:
                issues.append(
                    f"max_edit_distance mismatch ({exp_a.max_edit_distance} vs {exp_b.max_edit_distance})"
                )
            if exp_a.normalization_profile != exp_b.normalization_profile or exp_a.normalize_query != exp_b.normalize_query:
                issues.append("normalization configuration mismatch")

        run_a = exp_a.primary_runs.get(alg_a)
        run_b = exp_b.primary_runs.get(alg_b)
        if run_a is None or run_b is None:
            issues.append("One or both algorithms missing from comparable primary_runs.")
            return False, issues

        if run_a.get("metric") != run_b.get("metric"):
            issues.append(f"distance_metric mismatch ({run_a.get('metric')} vs {run_b.get('metric')})")

        pq_a = (run_a.get("timing") or {}).get("per_query_mean_ms") or []
        pq_b = (run_b.get("timing") or {}).get("per_query_mean_ms") or []
        if not pq_a or not pq_b:
            issues.append("Paired per_query_mean_ms vectors missing.")
        elif len(pq_a) != len(pq_b):
            issues.append(f"Paired query count mismatch ({len(pq_a)} vs {len(pq_b)}).")

        return len(issues) == 0, issues
