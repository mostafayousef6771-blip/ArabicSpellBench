from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.app.services.dataset_pipeline.ingestion import (
    IngestionValidationError,
    confine_path,
    validate_dataset_id,
)
from benchmarks.config import (
    BenchmarkExperimentConfig,
    BenchmarkValidationError,
    QuerySourceMode,
)


@dataclass(frozen=True)
class LoadedQueryItem:
    incorrect_word: str
    correct_word: Optional[str]
    edit_count: Optional[int]
    operations_applied: List[str]
    data_category: str


@dataclass(frozen=True)
class PreparedBenchmarkInputs:
    dataset_id: str
    dataset_name: str
    dataset_sha256: str
    dictionary_source_path: Path
    dictionary_entries: List[Dict[str, Any]]
    total_available_entries: int
    selected_dictionary_count: int
    queries: List[LoadedQueryItem]
    query_source_resolved: str
    query_data_category: str
    has_ground_truth: bool


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()

    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)

            if not chunk:
                break

            h.update(chunk)

    return h.hexdigest()


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            s = line.strip()

            if not s:
                continue

            rows.append(json.loads(s))

    return rows


class BenchmarkDatasetLoader:
    """Loads real verified Arabic corpus records and query sets without fabrication."""

    def __init__(self, settings: Any) -> None:
        self._settings = settings

    def _resolve_processed_path(self, relative_path: str) -> Path:
        """Resolve a manifest corpus path safely inside the configured dataset directory."""

        candidate_rel = Path(relative_path)

        if candidate_rel.is_absolute():
            return confine_path(
                self._settings.dataset_processed_path,
                candidate_rel,
            )

        resolved_dataset = self._settings.dataset_path.resolve()
        resolved_root = self._settings.project_root.resolve()

        try:
            resolved_dataset.relative_to(resolved_root)
            dataset_inside_root = True
        except ValueError:
            dataset_inside_root = False

        if dataset_inside_root:
            candidate = resolved_root / candidate_rel

        else:
            parts = Path(relative_path.replace("\\", "/")).parts

            if (
                len(parts) >= 2
                and parts[0] == "dataset"
                and parts[1] == "processed"
            ):
                candidate = resolved_dataset / Path(*parts[1:])

            else:
                candidate = resolved_dataset / candidate_rel

        return confine_path(
            self._settings.dataset_processed_path,
            candidate,
        )

    def load_and_prepare(
        self,
        config: BenchmarkExperimentConfig,
        *,
        staging_dir: Path,
    ) -> PreparedBenchmarkInputs:

        try:
            clean_dataset_id = validate_dataset_id(config.dataset_id)

        except IngestionValidationError as exc:
            raise BenchmarkValidationError(
                exc.message,
                code=exc.code,
            ) from exc

        manifest_path = confine_path(
            self._settings.dataset_manifests_path,
            self._settings.dataset_manifests_path
            / f"{clean_dataset_id}.json",
        )

        if not manifest_path.is_file():
            raise BenchmarkValidationError(
                f"Dataset manifest '{clean_dataset_id}' not found. "
                "Upload and process a dataset first.",
                code="DATASET_NOT_FOUND",
            )

        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )

        processed_path = self._resolve_processed_path(
            manifest["processed_relative_path"]
        )

        if not processed_path.is_file():
            raise BenchmarkValidationError(
                f"Processed corpus file missing for dataset '{clean_dataset_id}'.",
                code="DATASET_FILE_MISSING",
            )

        all_entries = _read_jsonl(processed_path)

        if not all_entries:
            raise BenchmarkValidationError(
                f"Dataset '{clean_dataset_id}' contains 0 dictionary entries.",
                code="EMPTY_DATASET",
            )

        dataset_sha256 = _sha256_file(processed_path)

        # Deterministic subsetting when dictionary_size_cap is set
        # and smaller than the corpus.
        cap = config.resolved_dictionary_cap()
        rng = random.Random(config.random_seed)

        synth_path = confine_path(
            self._settings.dataset_synthetic_errors_path,
            self._settings.dataset_synthetic_errors_path
            / f"{clean_dataset_id}_errors.jsonl",
        )

        test_split_path = confine_path(
            self._settings.dataset_splits_path,
            self._settings.dataset_splits_path
            / clean_dataset_id
            / "test.jsonl",
        )

        query_mode = config.query_source

        if query_mode == QuerySourceMode.AUTO:

            if synth_path.is_file():
                query_mode = QuerySourceMode.SYNTHETIC_ERRORS

            elif test_split_path.is_file():
                query_mode = QuerySourceMode.TEST_SPLIT

            else:
                query_mode = QuerySourceMode.CORPUS_SAMPLE

        raw_synth_rows: List[Dict[str, Any]] = []

        if query_mode == QuerySourceMode.SYNTHETIC_ERRORS:

            if not synth_path.is_file():
                raise BenchmarkValidationError(
                    f"Synthetic evaluation error file not found for "
                    f"'{clean_dataset_id}'. "
                    "Generate synthetic errors in Dataset Management "
                    "or use query_source='corpus_sample'.",
                    code="SYNTHETIC_ERRORS_NOT_FOUND",
                )

            raw_synth_rows = _read_jsonl(synth_path)

            if not raw_synth_rows:
                raise BenchmarkValidationError(
                    f"Synthetic evaluation error file for "
                    f"'{clean_dataset_id}' is empty.",
                    code="SYNTHETIC_ERRORS_EMPTY",
                )

        # Build deterministic dictionary subset.
        if cap is not None and cap < len(all_entries):

            # Preserve deterministic sampling.
            indices = list(range(len(all_entries)))
            rng.shuffle(indices)

            selected_indices = sorted(indices[:cap])

            selected_entries = [
                all_entries[i] for i in selected_indices
            ]

        else:
            selected_entries = list(all_entries)

        selected_words = {
            str(item["word"])
            for item in selected_entries
            if "word" in item
        }

        # Write exact C++ dictionary snapshot into staging_dir
        # so every algorithm reads identical bytes.
        staging_dir.mkdir(parents=True, exist_ok=True)

        dict_out_path = confine_path(
            staging_dir,
            staging_dir / "dictionary.jsonl",
        )

        with dict_out_path.open("w", encoding="utf-8") as handle:

            for rec in selected_entries:
                handle.write(
                    json.dumps(
                        {
                            "word": rec["word"],
                            "normalized_word": rec.get(
                                "normalized_word",
                                rec["word"],
                            ),
                            "frequency": rec.get("frequency"),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

        # Prepare exact query set.
        queries: List[LoadedQueryItem] = []

        query_category = "real_corpus_queries"
        has_ground_truth = False

        if query_mode == QuerySourceMode.SYNTHETIC_ERRORS:

            # Prefer pairs whose ground-truth correct_word is inside
            # the selected dictionary subset.
            in_subset = [
                row
                for row in raw_synth_rows
                if str(row.get("correct_word", "")) in selected_words
                and str(row.get("incorrect_word", "")).strip()
            ]

            pool = in_subset if in_subset else [
                row
                for row in raw_synth_rows
                if str(row.get("incorrect_word", "")).strip()
            ]

            query_rng = random.Random(config.random_seed + 1)

            shuffled = list(pool)
            query_rng.shuffle(shuffled)

            chosen = shuffled[:config.query_limit]

            for row in chosen:
                queries.append(
                    LoadedQueryItem(
                        incorrect_word=str(
                            row["incorrect_word"]
                        ).strip(),

                        correct_word=(
                            str(row["correct_word"]).strip()
                            if row.get("correct_word") is not None
                            else None
                        ),

                        edit_count=(
                            int(row["edit_count"])
                            if row.get("edit_count") is not None
                            else None
                        ),

                        operations_applied=[
                            str(op)
                            for op in (
                                row.get("operations_applied") or []
                            )
                        ],

                        data_category=str(
                            row.get(
                                "data_category",
                                "synthetic_evaluation_data",
                            )
                        ),
                    )
                )

            query_category = "synthetic_evaluation_data"
            has_ground_truth = True

        elif query_mode == QuerySourceMode.TEST_SPLIT:

            if not test_split_path.is_file():
                raise BenchmarkValidationError(
                    f"Test split file not found for dataset "
                    f"'{clean_dataset_id}'. "
                    "Run dataset split first or choose "
                    "query_source='corpus_sample'.",
                    code="TEST_SPLIT_NOT_FOUND",
                )

            test_rows = _read_jsonl(test_split_path)

            if not test_rows:
                raise BenchmarkValidationError(
                    f"Test split for '{clean_dataset_id}' is empty.",
                    code="TEST_SPLIT_EMPTY",
                )

            query_rng = random.Random(config.random_seed + 1)

            shuffled = list(test_rows)
            query_rng.shuffle(shuffled)

            for row in shuffled[:config.query_limit]:

                word = str(row["word"]).strip()

                if word:
                    queries.append(
                        LoadedQueryItem(
                            incorrect_word=word,
                            correct_word=None,
                            edit_count=None,
                            operations_applied=[],
                            data_category="held_out_test_split_queries",
                        )
                    )

            query_category = "held_out_test_split_queries"
            has_ground_truth = False

        else:

            query_rng = random.Random(config.random_seed + 1)

            shuffled = list(selected_entries)
            query_rng.shuffle(shuffled)

            for row in shuffled[:config.query_limit]:

                word = str(row["word"]).strip()

                if word:
                    queries.append(
                        LoadedQueryItem(
                            incorrect_word=word,
                            correct_word=word,
                            edit_count=0,
                            operations_applied=[],
                            data_category="corpus_self_lookup_queries",
                        )
                    )

            query_category = "corpus_self_lookup_queries"
            has_ground_truth = True

        if not queries:
            raise BenchmarkValidationError(
                "Prepared query set is empty; cannot execute benchmark.",
                code="EMPTY_QUERY_SET",
            )

        queries_out_path = confine_path(
            staging_dir,
            staging_dir / "queries.jsonl",
        )

        with queries_out_path.open("w", encoding="utf-8") as handle:

            for q in queries:
                handle.write(
                    json.dumps(
                        {
                            "incorrect_word": q.incorrect_word,
                            "correct_word": q.correct_word,
                            "edit_count": q.edit_count,
                            "data_category": q.data_category,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

        return PreparedBenchmarkInputs(
            dataset_id=clean_dataset_id,
            dataset_name=str(
                manifest.get("dataset_name", clean_dataset_id)
            ),
            dataset_sha256=dataset_sha256,
            dictionary_source_path=dict_out_path,
            dictionary_entries=selected_entries,
            total_available_entries=len(all_entries),
            selected_dictionary_count=len(selected_entries),
            queries=queries,
            query_source_resolved=query_mode.value,
            query_data_category=query_category,
            has_ground_truth=has_ground_truth,
        )