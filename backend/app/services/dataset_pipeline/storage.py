from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from backend.app.core.config import Settings
from backend.app.core.errors import DatasetNotFoundError, DatasetValidationError
from backend.app.models.schemas import (
    ArabicNormalizationProfile,
    DatasetDetailResponse,
    DatasetManifest,
    DatasetProcessRequest,
    DatasetProcessingReport,
    DatasetRecord,
    DatasetSplitRequest,
    DatasetSplitSummary,
    DatasetStatistics,
    FrequencySummary,
    FrequencyWordEntry,
    InvalidRecordSample,
    ProcessingHistoryEntry,
    SyntheticErrorGenerationRequest,
    SyntheticErrorOperation,
    SyntheticErrorRecord,
    SyntheticErrorSummary,
)
from backend.app.services.dataset_pipeline.error_generator import (
    GeneratedSyntheticError,
    generate_synthetic_errors,
)
from backend.app.services.dataset_pipeline.ingestion import (
    IngestionValidationError,
    ParsedDatasetRecord,
    confine_path,
    ingest_and_clean_dataset,
    sanitize_filename,
    validate_dataset_id,
)
from backend.app.services.dataset_pipeline.normalizer import NormalizationOptions
from backend.app.services.dataset_pipeline.splitter import split_dataset_reproducibly
from backend.app.services.dataset_pipeline.statistics import (
    ComputedDatasetStatistics,
    compute_dataset_statistics,
)


def _to_norm_options(profile: ArabicNormalizationProfile) -> NormalizationOptions:
    return NormalizationOptions(
        unicode_normalization=profile.unicode_normalization,
        normalize_alif=profile.normalize_alif,
        normalize_alif_maqsura=profile.normalize_alif_maqsura,
        normalize_ta_marbuta=profile.normalize_ta_marbuta,
        strip_diacritics=profile.strip_diacritics,
        strip_tatweel=profile.strip_tatweel,
        normalize_whitespace=profile.normalize_whitespace,
    )


def _to_pydantic_stats(computed: ComputedDatasetStatistics) -> DatasetStatistics:
    freq_summary = (
        FrequencySummary(
            records_with_frequency=computed.frequency_summary.records_with_frequency,
            total_frequency_sum=computed.frequency_summary.total_frequency_sum,
            min_frequency=computed.frequency_summary.min_frequency,
            max_frequency=computed.frequency_summary.max_frequency,
            mean_frequency=computed.frequency_summary.mean_frequency,
            median_frequency=computed.frequency_summary.median_frequency,
        )
        if computed.frequency_summary is not None
        else None
    )
    return DatasetStatistics(
        dataset_id=computed.dataset_id,
        total_records=computed.total_records,
        unique_words=computed.unique_words,
        duplicate_records=computed.duplicate_records,
        arabic_word_count=computed.arabic_word_count,
        avg_word_length=computed.avg_word_length,
        min_word_length=computed.min_word_length,
        max_word_length=computed.max_word_length,
        invalid_records=computed.invalid_records,
        has_frequency_data=computed.has_frequency_data,
        frequency_summary=freq_summary,
        top_words_by_frequency=[
            FrequencyWordEntry(word=entry.word, frequency=entry.frequency)
            for entry in computed.top_words_by_frequency
        ],
        length_distribution=computed.length_distribution,
    )


def _to_pydantic_error_record(item: GeneratedSyntheticError) -> SyntheticErrorRecord:
    return SyntheticErrorRecord(
        data_category=item.data_category,
        correct_word=item.correct_word,
        incorrect_word=item.incorrect_word,
        operations_applied=[
            SyntheticErrorOperation(op) for op in item.operations_applied
        ],
        edit_count=item.edit_count,
        random_seed=item.random_seed,
    )


class DatasetStorageService:
    """Persistent filesystem storage & orchestration for Arabic datasets."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._settings.ensure_dataset_directories()

    def _manifest_path(self, dataset_id: str) -> Path:
        try:
            clean_id = validate_dataset_id(dataset_id)
        except IngestionValidationError as exc:
            raise DatasetValidationError(
                exc.message, code=exc.code, status_code=exc.status_code
            ) from exc
        return confine_path(
            self._settings.dataset_manifests_path,
            self._settings.dataset_manifests_path / f"{clean_id}.json",
        )

    def _load_manifest(self, dataset_id: str) -> DatasetManifest:
        path = self._manifest_path(dataset_id)
        if not path.is_file():
            raise DatasetNotFoundError(dataset_id)
        raw = json.loads(path.read_text(encoding="utf-8"))
        return DatasetManifest.model_validate(raw)

    def _save_manifest(self, manifest: DatasetManifest) -> None:
        path = self._manifest_path(manifest.dataset_id)
        path.write_text(
            manifest.model_dump_json(indent=2),
            encoding="utf-8",
        )

    def _write_records_jsonl(
        self, path: Path, records: List[ParsedDatasetRecord]
    ) -> None:
        with path.open("w", encoding="utf-8") as handle:
            for rec in records:
                row = {
                    "word": rec.word,
                    "normalized_word": rec.normalized_word,
                    "frequency": rec.frequency,
                    "source": rec.source,
                    "metadata": rec.metadata,
                }
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _read_records_jsonl(self, path: Path) -> List[ParsedDatasetRecord]:
        if not path.is_file():
            return []
        records: List[ParsedDatasetRecord] = []
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                obj = json.loads(stripped)
                records.append(
                    ParsedDatasetRecord(
                        word=obj["word"],
                        normalized_word=obj["normalized_word"],
                        frequency=obj.get("frequency"),
                        source=obj.get("source"),
                        metadata=obj.get("metadata") or {},
                    )
                )
        return records

    def _to_relative_path(self, target_path: Path) -> str:
        resolved_target = target_path.resolve()
        try:
            return resolved_target.relative_to(
                self._settings.project_root.resolve()
            ).as_posix()
        except ValueError:
            return resolved_target.relative_to(
                self._settings.dataset_path.resolve()
            ).as_posix()

    def _resolve_dataset_artifact(self, base_dir: Path, relative_path: str) -> Path:
        candidate_rel = Path(relative_path)
        if candidate_rel.is_absolute():
            return confine_path(base_dir, candidate_rel)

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
                and parts[1] in {"raw", "processed", "synthetic_errors", "splits"}
            ):
                candidate = resolved_dataset / Path(*parts[1:])
            else:
                candidate = resolved_dataset / candidate_rel

        return confine_path(base_dir, candidate)

    def _generate_unique_dataset_id(self, dataset_name: str) -> str:
        slug_chars = [
            c.lower() if c.isalnum() else "_"
            for c in dataset_name.strip()[:24]
        ]
        slug = "".join(slug_chars).strip("_") or "arabic_corpus"
        if not slug[0].isalnum():
            slug = f"ds_{slug}"
        suffix = uuid.uuid4().hex[:8]
        candidate = f"{slug}_{suffix}"
        while (self._settings.dataset_manifests_path / f"{candidate}.json").exists():
            suffix = uuid.uuid4().hex[:8]
            candidate = f"{slug}_{suffix}"
        return candidate

    def upload_dataset(
        self,
        *,
        raw_bytes: bytes,
        original_filename: str,
        dataset_name: str,
        source_name: Optional[str] = None,
        source_url: Optional[str] = None,
        license_info: Optional[str] = None,
        normalization_profile: Optional[ArabicNormalizationProfile] = None,
    ) -> DatasetDetailResponse:
        profile = normalization_profile or ArabicNormalizationProfile()
        safe_name = sanitize_filename(original_filename)
        clean_dataset_name = dataset_name.strip() or Path(safe_name).stem

        try:
            ingestion = ingest_and_clean_dataset(
                raw_bytes=raw_bytes,
                filename=safe_name,
                normalization=_to_norm_options(profile),
            )
        except IngestionValidationError as exc:
            raise DatasetValidationError(
                exc.message, code=exc.code, status_code=exc.status_code
            ) from exc

        dataset_id = self._generate_unique_dataset_id(clean_dataset_name)
        raw_filename = f"{dataset_id}__{safe_name}"
        raw_path = confine_path(
            self._settings.dataset_raw_path,
            self._settings.dataset_raw_path / raw_filename,
        )
        processed_path = confine_path(
            self._settings.dataset_processed_path,
            self._settings.dataset_processed_path / f"{dataset_id}.jsonl",
        )

        # Persist immutable original file bytes + cleaned processed JSONL
        raw_path.write_bytes(raw_bytes)
        self._write_records_jsonl(processed_path, ingestion.records)

        now_utc = datetime.now(timezone.utc)
        report = DatasetProcessingReport(
            total_records=ingestion.report.total_records,
            valid_records=ingestion.report.valid_records,
            invalid_records=ingestion.report.invalid_records,
            duplicate_records=ingestion.report.duplicate_records,
            empty_records=ingestion.report.empty_records,
            non_arabic_records=ingestion.report.non_arabic_records,
            invalid_frequency_records=ingestion.report.invalid_frequency_records,
            bom_detected=ingestion.report.bom_detected,
            integrity_passed=ingestion.report.integrity_passed,
            warnings=ingestion.report.warnings,
            invalid_samples=[
                InvalidRecordSample(
                    line_number=s.line_number,
                    raw_preview=s.raw_preview,
                    reason=s.reason,
                )
                for s in ingestion.report.invalid_samples
            ],
        )

        manifest = DatasetManifest(
            dataset_id=dataset_id,
            dataset_name=clean_dataset_name,
            original_filename=safe_name,
            source_name=source_name.strip() if source_name and source_name.strip() else None,
            source_url=source_url.strip() if source_url and source_url.strip() else None,
            license_info=license_info.strip() if license_info and license_info.strip() else None,
            upload_timestamp=now_utc,
            original_file_hash=ingestion.original_file_hash,
            original_size_bytes=ingestion.original_size_bytes,
            total_records=report.total_records,
            valid_records=report.valid_records,
            invalid_records=report.invalid_records,
            unique_words=ingestion.unique_words,
            language="ar",
            encoding="utf-8",
            processing_config=profile,
            raw_relative_path=self._to_relative_path(raw_path),
            processed_relative_path=self._to_relative_path(processed_path),
            processing_report=report,
            processing_history=[
                ProcessingHistoryEntry(
                    timestamp_utc=now_utc,
                    operation="ingest_and_clean",
                    summary=(
                        f"Ingested {report.valid_records}/{report.total_records} valid Arabic records "
                        f"({ingestion.unique_words} unique words, {report.invalid_records} invalid)."
                    ),
                    parameters=profile.model_dump(),
                )
            ],
        )
        self._save_manifest(manifest)

        stats = _to_pydantic_stats(
            compute_dataset_statistics(
                dataset_id=dataset_id,
                records=ingestion.records,
                total_records=report.total_records,
                duplicate_records=report.duplicate_records,
                invalid_records=report.invalid_records,
            )
        )
        samples = [
            DatasetRecord(
                word=r.word,
                normalized_word=r.normalized_word,
                frequency=r.frequency,
                source=r.source,
                metadata=r.metadata,
            )
            for r in ingestion.records[:25]
        ]
        return DatasetDetailResponse(
            manifest=manifest,
            statistics=stats,
            sample_records=samples,
        )

    def list_datasets(self) -> List[DatasetManifest]:
        manifests: List[DatasetManifest] = []
        for item in sorted(self._settings.dataset_manifests_path.glob("*.json")):
            try:
                data = json.loads(item.read_text(encoding="utf-8"))
                manifests.append(DatasetManifest.model_validate(data))
            except Exception:
                continue
        manifests.sort(key=lambda m: m.upload_timestamp, reverse=True)
        return manifests

    def get_manifest(self, dataset_id: str) -> DatasetManifest:
        return self._load_manifest(dataset_id)

    def get_dataset_detail(self, dataset_id: str) -> DatasetDetailResponse:
        manifest = self._load_manifest(dataset_id)
        processed_path = self._resolve_dataset_artifact(
            self._settings.dataset_processed_path,
            manifest.processed_relative_path,
        )
        records = self._read_records_jsonl(processed_path)
        stats = _to_pydantic_stats(
            compute_dataset_statistics(
                dataset_id=dataset_id,
                records=records,
                total_records=manifest.total_records,
                duplicate_records=manifest.processing_report.duplicate_records,
                invalid_records=manifest.invalid_records,
            )
        )
        samples = [
            DatasetRecord(
                word=r.word,
                normalized_word=r.normalized_word,
                frequency=r.frequency,
                source=r.source,
                metadata=r.metadata,
            )
            for r in records[:25]
        ]
        return DatasetDetailResponse(
            manifest=manifest,
            statistics=stats,
            sample_records=samples,
        )

    def get_statistics(self, dataset_id: str) -> DatasetStatistics:
        manifest = self._load_manifest(dataset_id)
        processed_path = self._resolve_dataset_artifact(
            self._settings.dataset_processed_path,
            manifest.processed_relative_path,
        )
        records = self._read_records_jsonl(processed_path)
        return _to_pydantic_stats(
            compute_dataset_statistics(
                dataset_id=dataset_id,
                records=records,
                total_records=manifest.total_records,
                duplicate_records=manifest.processing_report.duplicate_records,
                invalid_records=manifest.invalid_records,
            )
        )

    def process_dataset(
        self, dataset_id: str, request: DatasetProcessRequest
    ) -> DatasetDetailResponse:
        manifest = self._load_manifest(dataset_id)
        raw_path = self._resolve_dataset_artifact(
            self._settings.dataset_raw_path,
            manifest.raw_relative_path,
        )
        if not raw_path.is_file():
            raise DatasetNotFoundError(dataset_id)

        raw_bytes = raw_path.read_bytes()
        try:
            ingestion = ingest_and_clean_dataset(
                raw_bytes=raw_bytes,
                filename=manifest.original_filename,
                normalization=_to_norm_options(request.normalization_profile),
                deduplicate_by_normalized=request.deduplicate_by_normalized,
            )
        except IngestionValidationError as exc:
            raise DatasetValidationError(
                exc.message, code=exc.code, status_code=exc.status_code
            ) from exc

        processed_path = self._resolve_dataset_artifact(
            self._settings.dataset_processed_path,
            manifest.processed_relative_path,
        )
        self._write_records_jsonl(processed_path, ingestion.records)

        now_utc = datetime.now(timezone.utc)
        report = DatasetProcessingReport(
            total_records=ingestion.report.total_records,
            valid_records=ingestion.report.valid_records,
            invalid_records=ingestion.report.invalid_records,
            duplicate_records=ingestion.report.duplicate_records,
            empty_records=ingestion.report.empty_records,
            non_arabic_records=ingestion.report.non_arabic_records,
            invalid_frequency_records=ingestion.report.invalid_frequency_records,
            bom_detected=ingestion.report.bom_detected,
            integrity_passed=ingestion.report.integrity_passed,
            warnings=ingestion.report.warnings,
            invalid_samples=[
                InvalidRecordSample(
                    line_number=s.line_number,
                    raw_preview=s.raw_preview,
                    reason=s.reason,
                )
                for s in ingestion.report.invalid_samples
            ],
        )

        manifest.processing_config = request.normalization_profile
        manifest.total_records = report.total_records
        manifest.valid_records = report.valid_records
        manifest.invalid_records = report.invalid_records
        manifest.unique_words = ingestion.unique_words
        manifest.processing_report = report
        manifest.processing_history.append(
            ProcessingHistoryEntry(
                timestamp_utc=now_utc,
                operation="reprocess_normalization",
                summary=(
                    f"Reprocessed from immutable raw source ({report.valid_records} valid, "
                    f"{ingestion.unique_words} unique words, deduplicate_normalized={request.deduplicate_by_normalized})."
                ),
                parameters={
                    **request.normalization_profile.model_dump(),
                    "deduplicate_by_normalized": request.deduplicate_by_normalized,
                },
            )
        )
        self._save_manifest(manifest)

        return self.get_dataset_detail(dataset_id)

    def generate_errors_for_dataset(
        self, dataset_id: str, request: SyntheticErrorGenerationRequest
    ) -> SyntheticErrorSummary:
        manifest = self._load_manifest(dataset_id)
        processed_path = self._resolve_dataset_artifact(
            self._settings.dataset_processed_path,
            manifest.processed_relative_path,
        )
        records = self._read_records_jsonl(processed_path)
        evaluated_count, raw_errors = generate_synthetic_errors(
            records=records,
            error_rate=request.error_rate,
            max_errors_per_word=request.max_errors_per_word,
            operations=[op.value for op in request.operations],
            random_seed=request.random_seed,
            sample_limit=request.sample_limit,
        )
        error_records = [_to_pydantic_error_record(item) for item in raw_errors]

        err_path = confine_path(
            self._settings.dataset_synthetic_errors_path,
            self._settings.dataset_synthetic_errors_path / f"{dataset_id}_errors.jsonl",
        )
        with err_path.open("w", encoding="utf-8") as handle:
            for item in error_records:
                handle.write(item.model_dump_json() + "\n")

        now_utc = datetime.now(timezone.utc)
        summary = SyntheticErrorSummary(
            dataset_id=dataset_id,
            generated_at_utc=now_utc,
            random_seed=request.random_seed,
            error_rate=request.error_rate,
            max_errors_per_word=request.max_errors_per_word,
            operations=request.operations,
            source_unique_words_evaluated=evaluated_count,
            total_pairs_generated=len(error_records),
            artifact_relative_path=self._to_relative_path(err_path),
            preview_samples=error_records[:25],
        )

        manifest.synthetic_errors_summary = summary
        manifest.processing_history.append(
            ProcessingHistoryEntry(
                timestamp_utc=now_utc,
                operation="generate_synthetic_errors",
                summary=(
                    f"Generated {len(error_records)} synthetic evaluation pairs "
                    f"(seed={request.random_seed}, error_rate={request.error_rate})."
                ),
                parameters=request.model_dump(mode="json"),
            )
        )
        self._save_manifest(manifest)
        return summary

    def split_dataset(
        self, dataset_id: str, request: DatasetSplitRequest
    ) -> DatasetSplitSummary:
        manifest = self._load_manifest(dataset_id)
        processed_path = self._resolve_dataset_artifact(
            self._settings.dataset_processed_path,
            manifest.processed_relative_path,
        )
        records = self._read_records_jsonl(processed_path)

        try:
            split_out = split_dataset_reproducibly(
                records=records,
                train_ratio=request.train_ratio,
                validation_ratio=request.validation_ratio,
                test_ratio=request.test_ratio,
                random_seed=request.random_seed,
            )
        except IngestionValidationError as exc:
            raise DatasetValidationError(
                exc.message, code=exc.code, status_code=exc.status_code
            ) from exc

        split_dir = confine_path(
            self._settings.dataset_splits_path,
            self._settings.dataset_splits_path / dataset_id,
        )
        split_dir.mkdir(parents=True, exist_ok=True)

        train_path = confine_path(split_dir, split_dir / "train.jsonl")
        val_path = confine_path(split_dir, split_dir / "validation.jsonl")
        test_path = confine_path(split_dir, split_dir / "test.jsonl")

        self._write_records_jsonl(train_path, split_out.train)
        self._write_records_jsonl(val_path, split_out.validation)
        self._write_records_jsonl(test_path, split_out.test)

        now_utc = datetime.now(timezone.utc)
        summary = DatasetSplitSummary(
            dataset_id=dataset_id,
            created_at_utc=now_utc,
            random_seed=request.random_seed,
            train_ratio=request.train_ratio,
            validation_ratio=request.validation_ratio,
            test_ratio=request.test_ratio,
            total_unique_records=split_out.total_unique_records,
            train_count=len(split_out.train),
            validation_count=len(split_out.validation),
            test_count=len(split_out.test),
            duplicate_leakage_verified_zero=split_out.duplicate_leakage_verified_zero,
            train_relative_path=self._to_relative_path(train_path),
            validation_relative_path=self._to_relative_path(val_path),
            test_relative_path=self._to_relative_path(test_path),
        )

        manifest.split_summary = summary
        manifest.processing_history.append(
            ProcessingHistoryEntry(
                timestamp_utc=now_utc,
                operation="split_dataset",
                summary=(
                    f"Split {split_out.total_unique_records} unique words into "
                    f"train={len(split_out.train)}, val={len(split_out.validation)}, test={len(split_out.test)} "
                    f"(zero_leakage={split_out.duplicate_leakage_verified_zero})."
                ),
                parameters=request.model_dump(),
            )
        )
        self._save_manifest(manifest)
        return summary

    def resolve_download_artifact(
        self, dataset_id: str, artifact: str
    ) -> Tuple[Path, str]:
        manifest = self._load_manifest(dataset_id)
        artifact_map = {
            "raw": (
                self._settings.dataset_raw_path,
                self._resolve_dataset_artifact(
                    self._settings.dataset_raw_path,
                    manifest.raw_relative_path,
                ),
                manifest.original_filename,
            ),
            "processed": (
                self._settings.dataset_processed_path,
                self._resolve_dataset_artifact(
                    self._settings.dataset_processed_path,
                    manifest.processed_relative_path,
                ),
                f"{dataset_id}_processed.jsonl",
            ),
            "manifest": (
                self._settings.dataset_manifests_path,
                self._manifest_path(dataset_id),
                f"{dataset_id}_manifest.json",
            ),
            "synthetic_errors": (
                self._settings.dataset_synthetic_errors_path,
                self._settings.dataset_synthetic_errors_path / f"{dataset_id}_errors.jsonl",
                f"{dataset_id}_synthetic_errors.jsonl",
            ),
            "split_train": (
                self._settings.dataset_splits_path,
                self._settings.dataset_splits_path / dataset_id / "train.jsonl",
                f"{dataset_id}_train.jsonl",
            ),
            "split_validation": (
                self._settings.dataset_splits_path,
                self._settings.dataset_splits_path / dataset_id / "validation.jsonl",
                f"{dataset_id}_validation.jsonl",
            ),
            "split_test": (
                self._settings.dataset_splits_path,
                self._settings.dataset_splits_path / dataset_id / "test.jsonl",
                f"{dataset_id}_test.jsonl",
            ),
        }

        if artifact not in artifact_map:
            raise DatasetValidationError(
                f"Unknown artifact '{artifact}'. Choose from: {', '.join(sorted(artifact_map.keys()))}.",
                code="INVALID_ARTIFACT_TYPE",
                status_code=400,
            )

        base_dir, target_path, download_name = artifact_map[artifact]
        confined = confine_path(base_dir, target_path)
        if not confined.is_file():
            raise DatasetValidationError(
                f"Artifact '{artifact}' has not been generated for dataset '{dataset_id}'.",
                code="ARTIFACT_NOT_AVAILABLE",
                status_code=404,
            )
        return confined, download_name
